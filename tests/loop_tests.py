"""Unit tests for the parts of the loop the stand-in tests do not reach.

The stand-in evaluator exercises the happy path. These cover the two branches
that only run under pressure, so a real dev run does not discover them:

  * the wrap-up phase, entered when the task is nearly out of time;
  * context shortening, when a tool result floods the window.

Run: python tests/loop_tests.py
"""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import harness  # noqa: E402


class FakeSession:
    """A session with no container behind it."""

    def __init__(self, seconds_left):
        self.workdir = "/tmp"
        self.instruction = "do the thing"
        self.final_message = ""
        self.logs = []
        self.usage_calls = []
        self.mcp_servers = []
        self._left = seconds_left

    def time_left(self):
        """Seconds left before the deadline."""
        return self._left

    async def log(self, text):
        """Records a log line."""
        self.logs.append(text)

    async def usage(self, *args):
        """Records a usage report."""
        self.usage_calls.append(args)

    async def exec(self, command, timeout_sec=120):
        """Pretends to run a command."""
        return {"exit_code": 0, "output": "", "truncated": False, "timed_out": False}

    async def read_file(self, path):
        """Pretends to read a file."""
        return b""

    async def write_file(self, path, data, append=False):
        """Pretends to write a file."""
        return len(data)


class FakeCompletions:
    """Canned chat-completions replies, in order."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    async def create(self, **kwargs):
        """Returns the next canned reply and records the request."""
        self.requests.append(kwargs)
        return self.replies.pop(0)


class FakeClient:
    """Minimal stand-in for openai.AsyncOpenAI."""

    def __init__(self, replies):
        self.chat = type("Chat", (), {"completions": FakeCompletions(replies)})()


class Msg:
    """A message object shaped like the SDK's."""

    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls

    def model_dump(self, exclude_none=True):
        """Mirrors the SDK's serialisation."""
        out = {"role": "assistant"}
        if self.content is not None:
            out["content"] = self.content
        if self.tool_calls is not None:
            out["tool_calls"] = self.tool_calls
        return out


class Choice:
    """One completion choice."""

    def __init__(self, message, finish="stop"):
        self.message = message
        self.finish_reason = finish


class Reply:
    """A completion reply."""

    def __init__(self, message, finish="stop", usage=None):
        self.choices = [Choice(message, finish)]
        self.usage = usage


class Usage:
    """Token usage, as the SDK reports it."""

    prompt_tokens = 10
    completion_tokens = 5
    prompt_tokens_details = None


def test_wrap_up():
    """Near the deadline the loop asks for a summary and returns it."""
    session = FakeSession(seconds_left=harness.WRAP_UP_SEC - 10)
    reply = Reply(Msg(content="Summary: wrote nothing, ran out of time."), usage=Usage())
    fake = FakeClient([reply])
    original, original_model = harness.client, harness.MODEL
    harness.client, harness.MODEL = fake, "stub"
    os.environ.setdefault("MODEL_BASE_URL", "http://127.0.0.1:1/v1")
    try:
        answer = asyncio.run(harness.solve(session))
    finally:
        harness.client, harness.MODEL = original, original_model
    request = fake.chat.completions.requests[0]
    assert request["tool_choice"] == "none", request["tool_choice"]
    assert "Summary" in answer, answer
    assert session.usage_calls, "usage was not reported"
    return True


def test_shorten():
    """A flooded context cuts the older half of the long tool results."""
    session = FakeSession(seconds_left=10_000)
    messages = [
        {"role": "system", "content": "s"},
        {"role": "tool", "tool_call_id": "1", "content": "x" * 9000},
        {"role": "tool", "tool_call_id": "2", "content": "y" * 9000},
        {"role": "tool", "tool_call_id": "3", "content": "short"},
    ]
    changed = asyncio.run(harness.shorten(session, messages))
    assert changed, "shorten() reported nothing to do"
    cut = [m for m in messages if m.get("role") == "tool" and "cut to save context" in m["content"]]
    assert cut, "no tool result was truncated"
    assert all(len(m["content"]) < 9000 for m in cut), "a cut result is still long"
    assert messages[-1]["content"] == "short", "the newest result was touched"
    return True


def test_clip():
    """clip() keeps both ends of an oversized result."""
    text = "A" * 30_000 + "B" * 30_000
    clipped = harness.clip(text)
    assert len(clipped) <= harness.RESULT_CHARS + 200, len(clipped)
    assert clipped.startswith("A") and clipped.endswith("B"), "clip lost an end"
    return True


def main():
    """Runs every test and prints a line per test."""
    # The model is faked, but solve() still checks that one is configured.
    os.environ.setdefault("MODEL_NAME", "stub")
    os.environ.setdefault("MODEL_BASE_URL", "http://127.0.0.1:1/v1")
    for test in (test_wrap_up, test_shorten, test_clip):
        test()
        print(f"ok  {test.__name__}", flush=True)


if __name__ == "__main__":
    main()
