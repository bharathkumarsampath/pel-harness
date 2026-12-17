# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""PLE harness (skeleton): one model, three tools, one loop.

The model gets the task and three tools that act in the task container: bash,
read_file and write_file, plus the task's own MCP tools when it serves any
(project apps such as documents, spreadsheets, email and CAD). Each tool call runs there and its result goes back to
the model, until the model answers without calling a tool. That answer is the
final message.

The model comes from the evaluator's proxy: MODEL_NAME, MODEL_BASE_URL and
MODEL_API_KEY (OPENAI_BASE_URL / OPENAI_API_KEY are set to the same values).
With no MODEL_NAME set the harness still serves the protocol: it runs a
deterministic pass that writes a placeholder and finishes with `done`, so the
entry can be checked end to end before a model is wired in.

Derived from `sample_submissions/minimal/serve.py` in google-research/ple
(Apache-2.0); see docs/SUBMISSION_CONTRACT.md for what it does and does not yet
cover.
"""

import asyncio
import json
import os
import re

import openai
import taskbridge

MODEL = os.environ.get("MODEL_NAME", "")
# The model's highest reasoning level: max for Claude, GLM, GPT-6 and
# DeepSeek-V4, high for the others (Gemini refuses max). REASONING_EFFORT
# overrides it.
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high"
)
WRAP_UP_SEC = 240  # ask for the summary this long before the time limit
WRAP_UP = {
    "role": "user",
    "content": "Time is almost up. Stop and reply with your summary.",
}
RESULT_CHARS = 20_000  # a longer tool result loses its middle
# Seconds between retries once the SDK's own quick retries are exhausted.
RETRY_WAITS = (5, 15, 30, 60, 120)
# How endpoints word a 400 saying the conversation no longer fits the context
# window: Claude, OpenAI and vLLM, Gemini, xAI.
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
CUT_KEEP = 1000  # characters a tool result keeps once the context is full
# times in a row an empty or cut-off reply gets a "continue" before the run
# stops
MAX_NUDGES = 3
# MCP tools are offered directly as functions while their schemas fit in this
# many characters of JSON; past that the model gets mcp_list and mcp_call.
MCP_DIRECT_CHARS = 40_000
MCP_RESULT_CHARS = 20_000
# lower it for a small context window
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
# Claude caches a prompt prefix only when marked with cache_control. Each call
# marks the system prompt and the latest message (using 2 of Claude's 4 cache
# breakpoints) so each turn reads the prior conversation from cache. Other
# providers cache automatically without markers.
CACHE_MARK = "claude" in MODEL.lower()

# The evaluator sets OPENAI_BASE_URL and OPENAI_API_KEY for every model.
# The SDK handles quick retries; recover() handles longer backoffs. Because
# calls are non-streaming, a max-effort response can take over 15 minutes
# before any bytes arrive, so the timeout matches the egress proxy's 30-minute
# idle limit.
# A missing key is fine for the no-model path, which never calls the SDK.
client = openai.AsyncOpenAI(
    api_key=os.environ.get("OPENAI_API_KEY")
    or os.environ.get("MODEL_API_KEY")
    or "no-model-configured",
    # The evaluator sets both; MODEL_* alone is enough for a local run.
    base_url=os.environ.get("OPENAI_BASE_URL")
    or os.environ.get("MODEL_BASE_URL")
    or None,
    max_retries=5,
    timeout=1800,
)

SYSTEM = """You are an expert engineer working on a task in a Linux container with no internet access. Your tools \
act inside it, and bash starts in {workdir}. Read the task and the files it points to before you start. Compute with \
code, not by hand. Write each deliverable exactly where and in the format the task asks, then open it again to check \
it. When you are done, reply without calling a tool: a short summary of each deliverable, where it is, and the key \
results.{mcp}"""


def tool(name, description, **params):
  """Builds an OpenAI function-tool definition dictionary.

  Args:
    name: Tool function name.
    description: Human-readable tool description.
    **params: Parameter names mapped to their JSON Schema type strings.

  Returns:
    An OpenAI function-tool specification dictionary.
  """
  return {
      "type": "function",
      "function": {
          "name": name,
          "description": description,
          "parameters": {
              "type": "object",
              "properties": {k: {"type": v} for k, v in params.items()},
              "required": list(params),
          },
      },
  }


TOOLS = [
    tool(
        "bash",
        "Run a bash command (120 s limit) and return its exit code and output.",
        command="string",
    ),
    tool("read_file", "Read a text file.", path="string"),
    tool(
        "write_file",
        "Create or overwrite a file; parent folders are created.",
        path="string",
        content="string",
    ),
]


def clip(text):
  """Truncates `text` in the middle if it exceeds `RESULT_CHARS` characters.

  Args:
    text: Tool output string to clip.

  Returns:
    The original string if within `RESULT_CHARS`, or a middle-truncated string.
  """
  if len(text) <= RESULT_CHARS:
    return text
  half = RESULT_CHARS // 2
  return (
      f"{text[:half]}\n[... {len(text) - RESULT_CHARS} characters cut"
      f" ...]\n{text[-half:]}"
  )


def marked(messages):
  """Returns the messages a model call sends.

  For Claude, this is a copy whose system prompt and newest message carry
  `cache_control`. The stored conversation stays as it is, so each turn marks
  its own newest message.

  Args:
    messages: The conversation so far, in OpenAI chat format.

  Returns:
    `messages` itself for other models, or the marked copy for Claude.
  """
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {
          **m,
          "content": [{
              "type": "text",
              "text": content,
              "cache_control": {"type": "ephemeral"},
          }],
      }
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


class MCPServer(taskbridge.MCPClient):
  """One of the task's MCP servers, with its tool list."""

  def __init__(self, session, spec):
    super().__init__(session, spec["url"], client="pel-harness")
    self.name = str(spec.get("name") or "mcp")
    self.tools = []

  async def start(self):
    """Runs the MCP handshake and fetches this server's tools."""
    await self.initialize()
    self.tools = await self.list_tools()

  async def call(self, name, arguments):
    """Calls one tool on this server and formats its result as text."""
    result = await self.call_tool(name, arguments)
    parts = []
    content = result.get("content") if isinstance(result.get("content"), list) else []
    for item in content:
      kind = item.get("type") if isinstance(item, dict) else None
      if kind == "text":
        parts.append(str(item.get("text", "")))
      elif kind in ("resource", "resource_link"):
        parts.append(json.dumps(item)[:MCP_RESULT_CHARS])
      else:
        parts.append(f"[{kind or 'unknown'} content not shown]")
    if not parts and result.get("structuredContent") is not None:
      parts.append(json.dumps(result["structuredContent"]))
    text = "\n".join(parts) or "(no content)"
    return f"error: {text}" if result.get("isError") else text


async def connect_mcp(session):
  """Connects every MCP server the task offers.

  Args:
    session: Active `taskbridge.Session` for the task.

  Returns:
    A dict of server name to `MCPServer`. A server that fails to start is
    logged and left out, so a broken app never takes the task down with it.
  """
  servers = {}
  for spec in session.mcp_servers:
    if not isinstance(spec, dict) or not isinstance(spec.get("url"), str):
      continue
    server = MCPServer(session, spec)
    try:
      await server.start()
    except (taskbridge.TaskError, taskbridge.MCPError, ValueError) as exc:
      await session.log(
          f"MCP server {server.name} unavailable: {type(exc).__name__}: {exc}"
      )
      continue
    servers[server.name] = server
    await session.log(f"MCP server {server.name}: {len(server.tools)} tools")
  return servers


def mcp_tools(servers):
  """Builds the tool definitions for the task's MCP tools.

  Small catalogs are offered directly, one function per tool. A large catalog
  would cost more context than it is worth, so past `MCP_DIRECT_CHARS` the model
  gets `mcp_list` and `mcp_call` instead.

  Args:
    servers: Dict of server name to `MCPServer`.

  Returns:
    A list of OpenAI function-tool definitions.
  """
  direct, listed = [], []
  for name, server in servers.items():
    for tool in server.tools:
      qualified = f"{name}__{tool['name']}"
      listed.append(f"{qualified}: {tool['description'][:160]}")
      direct.append({
          "type": "function",
          "function": {
              "name": qualified,
              "description": tool["description"][:1000] or qualified,
              "parameters": tool["inputSchema"]
              or {"type": "object", "properties": {}},
          },
      })
  if direct and len(json.dumps(direct)) <= MCP_DIRECT_CHARS:
    return direct
  if not listed:
    return []
  return [
      tool("mcp_list", "List the task's MCP tools with their names.", query="string"),
      tool(
          "mcp_call",
          "Call one MCP tool by its qualified name, e.g. codes__lookup_code.",
          tool="string",
          arguments="object",
      ),
  ]


def mcp_prompt(servers):
  """Returns the system-prompt section describing the MCP tools, if any."""
  if not servers:
    return ""
  names = ", ".join(sorted(servers))
  return (
      " The task also serves project applications as MCP tools (servers: "
      f"{names}). Use them for the documents, spreadsheets, email and CAD the "
      "task refers to, not a shell approximation of them."
  )


async def call_mcp(servers, name, arguments):
  """Calls an MCP tool by qualified name and returns its text result."""
  if name == "mcp_list":
    rows = [
        f"{server_name}__{t['name']}: {t['description'][:200]}"
        for server_name, server in servers.items()
        for t in server.tools
    ]
    return "\n".join(rows) or "error: the task serves no MCP tools"
  server_name, _, tool_name = name.partition("__")
  server = servers.get(server_name)
  if server is None or not tool_name:
    return f"error: there is no MCP tool named {name}"
  if not isinstance(arguments, dict):
    arguments = {}
  try:
    return clip(await server.call(tool_name, arguments))
  except (taskbridge.TaskError, taskbridge.MCPError, ValueError) as exc:
    return f"error: {type(exc).__name__}: {exc}"


async def run_tool(session, fn, servers=None):
  """Executes a single tool call in the task container and returns its output.

  Rewrites `fn["arguments"]` as canonical JSON (or `"{}"` if invalid) so the
  conversation history remains valid for strict endpoints. Any tool failure is
  returned as an error string for the model.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    fn: Function-call dictionary containing `name` and `arguments`.
    servers: Dict of MCP server name to `MCPServer`, when the task serves any.

  Returns:
    The clipped tool output or error string to send back to the model.
  """
  name = fn["name"]
  try:
    args = json.loads(fn["arguments"] or "{}")
    if not isinstance(args, dict):
      raise TypeError("not a JSON object")
    fn["arguments"] = json.dumps(args, allow_nan=False)
  except (TypeError, ValueError) as exc:
    fn["arguments"] = "{}"
    return (
        f"error: the arguments are not a JSON object ({exc}); send the call"
        " again"
    )
  try:
    if name == "bash":
      result = await session.exec(args["command"])
      return clip(f"exit code {result['exit_code']}\n{result['output']}")
    if name == "read_file":
      return clip(
          (await session.read_file(args["path"])).decode("utf-8", "replace")
      )
    if name == "write_file":
      return (
          f"wrote {await session.write_file(args['path'], args['content'])}"
          f" bytes to {args['path']}"
      )
    if servers and (name == "mcp_list" or "__" in name or name == "mcp_call"):
      arguments = args.get("arguments") if name == "mcp_call" else args
      target = args.get("tool") if name == "mcp_call" else name
      return await call_mcp(servers, str(target), arguments)
    return f"error: there is no tool named {name}"
  # ValueError: content with an unpaired surrogate
  except (taskbridge.TaskError, KeyError, ValueError) as exc:
    return f"error: {type(exc).__name__}: {exc}"


async def recover(session, messages, exc, waits, until):
  """Handles a failed model call and returns whether to retry.

  On a 400 context-overflow error, shortens the oldest tool results. On a rate
  limit, server error, or connection drop, sleeps for the next interval in
  `RETRY_WAITS` (capped at the wrap-up deadline). Errors are logged rather than
  added to the conversation.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: The conversation, shortened in place when the context is full.
    exc: The `openai.APIError` the call raised.
    waits: Iterator over the remaining intervals in `RETRY_WAITS`.
    until: Seconds before the time limit at which the wrap-up starts.

  Returns:
    `True` to retry the call, `False` to re-raise.
  """
  status = getattr(exc, "status_code", None)  # None: no HTTP answer
  if status == 400 and CONTEXT_FULL.search(str(exc)):
    return await shorten(session, messages)
  wait = next(waits, None)
  if wait is None or not (
      status is None or status in (408, 409, 429) or status >= 500
  ):
    return False
  left = session.time_left()
  if left is not None and left > until:
    wait = min(wait, left - until)
  await session.log(
      f"model call failed ({str(exc)[:200]}); again in {wait:.0f} s"
  )
  await asyncio.sleep(wait)
  return True


async def shorten(session, messages):
  """Truncates the older half of long tool results to `CUT_KEEP` characters.

  Repeated calls truncate progressively newer results. Claude's thinking blocks
  are kept intact because each block's signature is self-contained and Claude
  rejects tool loops if the latest assistant turn loses its thinking block.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: The conversation, modified in place.

  Returns:
    Whether any tool result was truncated.
  """
  long = [
      n
      for n, m in enumerate(messages)
      if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP
  ]
  if not long:
    return False
  cut = long[: max(1, len(long) // 2)]
  for n in cut:
    messages[n]["content"] = (
        messages[n]["content"][:CUT_KEEP]
        + "\n[... cut to save context; run the tool again if needed]"
    )
  await session.log(f"context full: cut {len(cut)} old tool results")
  return True


async def skeleton_pass(session):
  """Runs the no-model path: explore the container, write a placeholder.

  Args:
    session: Active `taskbridge.Session` for the task.

  Returns:
    The final summary message.
  """
  listing = await session.exec(f"cd {session.workdir} && ls -la")
  await session.log("no MODEL_NAME set: skeleton pass, nothing solved")
  found = re.search(r"(/[/\w.-]+\.(?:md|json|csv|txt|py|ya?ml))", session.instruction)
  path = found.group(1) if found else "/tmp/placeholder-deliverable.md"
  note = (
      "# Placeholder deliverable\n\n"
      "No model was configured for this run, so nothing was solved. The harness\n"
      "contract, the container wiring and the tool bridge are in place.\n\n"
      "## Instruction\n\n" + session.instruction + "\n\n"
      "## Initial listing\n\n```\n" + listing["output"] + "\n```\n"
  )
  try:
    await session.write_file(path, note)
    wrote = path
  except (taskbridge.TaskError, ValueError) as exc:
    await session.log(f"placeholder write failed: {exc}")
    wrote = "(not written)"
  return (
      "Skeleton run: no model configured, so nothing was solved. Wrote a "
      f"placeholder to {wrote} and left the container otherwise unchanged."
  )


async def solve(session):
  """Runs the tool-calling loop on `session` until completion.

  Args:
    session: Active `taskbridge.Session` for the task.

  Returns:
    The final summary message from the model.
  """
  if not MODEL or not (os.environ.get("OPENAI_BASE_URL")
                       or os.environ.get("MODEL_BASE_URL")):
    return await skeleton_pass(session)
  servers = await connect_mcp(session)
  tools = TOOLS + mcp_tools(servers)
  messages = [
      {
          "role": "system",
          "content": SYSTEM.format(
              workdir=session.workdir, mcp=mcp_prompt(servers)
          ),
      },
      {"role": "user", "content": session.instruction},
  ]
  # head: the start of an answer cut off at the output limit
  nudges, head, waits = 0, "", iter(RETRY_WAITS)
  while True:
    left = session.time_left()  # None when the task has no time limit
    wrap_up = left is not None and left < WRAP_UP_SEC
    if wrap_up and messages[-1:] != [WRAP_UP]:  # asked once, also on a retry
      messages.append(dict(WRAP_UP))
    try:  # a call still running when the wrap-up starts is stopped
      reply = await asyncio.wait_for(
          client.chat.completions.create(
              model=MODEL,
              messages=marked(messages),
              tools=tools,
              tool_choice="none" if wrap_up else "auto",
              reasoning_effort=EFFORT,
              max_completion_tokens=MAX_OUTPUT_TOKENS,
          ),
          None if left is None or wrap_up else left - WRAP_UP_SEC,
      )
    except asyncio.TimeoutError:
      continue
    except openai.APIError as exc:
      if await recover(session, messages, exc, waits, WRAP_UP_SEC):
        continue
      raise
    waits = iter(RETRY_WAITS)
    if reply.usage:
      details = getattr(reply.usage, "prompt_tokens_details", None)
      await session.usage(
          MODEL,
          reply.usage.prompt_tokens,
          reply.usage.completion_tokens,
          getattr(details, "cached_tokens", 0) or 0,
      )
    message, cut = (
        reply.choices[0].message,
        reply.choices[0].finish_reason == "length",
    )
    text = head + (message.content or "")
    if text:
      # what taskbridge sends if the time runs out first
      session.final_message = text
    # Send the message back as the endpoint returned it: Gemini refuses a tool
    # call that comes back without its thought signature, which is one of the
    # endpoint's own fields.
    turn = message.model_dump(exclude_none=True)
    if wrap_up or not message.tool_calls:
      if wrap_up or (message.content and not cut) or nudges == MAX_NUDGES:
        return session.final_message
      nudges, head = nudges + 1, text
      if message.content:  # cut off at the output limit
        messages.append(turn)
      messages.append({
          "role": "user",
          "content": (
              "Your reply was cut off; continue where it stopped."
              if cut
              else "Continue the task, and finish with your summary."
          ),
      })
      continue
    nudges, head = 0, ""
    messages.append(turn)
    for call in turn["tool_calls"]:
      await session.log(
          f"{call['function']['name']} {call['function']['arguments'][:200]}"
      )
      content = await run_tool(session, call["function"], servers)
      messages.append(
          {"role": "tool", "tool_call_id": call["id"], "content": content}
      )
    if left is not None:
      messages[-1][
          "content"
      ] += f"\n[{int(session.time_left() // 60)} minutes left]"


