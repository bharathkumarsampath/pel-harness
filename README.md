# pel-harness

An entry for [Physical-Engineering's Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam):
a tool-calling agent harness that runs inside the task container over the
competition's serve protocol.

Repository: https://github.com/bharathkumarsampath/pel-harness

**State: skeleton.** The protocol, the container wiring and the tool loop work
and are tested locally. No dev-set run has been made, so `artifacts/` is empty
and the entry cannot be submitted yet. `docs/SUBMISSION_CONTRACT.md` lists what
is missing and in what order it blocks.

## Layout

```
submission.yaml           name, model_api, install, serve
serve.py                  starts the WebSocket server on $PORT
harness.py                the agent loop
taskbridge.py             the reference protocol client (vendored, Apache-2.0)
docs/SUBMISSION_CONTRACT.md   what a submission is, read off the competition's docs
docs/STAGE1_WRITEUP_OUTLINE.md  the writeup outline and the evidence it needs
docs/WRITEUP.md           the writeup skeleton, with every gap marked
docs/CROSS_MODEL.md       running the same harness on a second model family
tests/model_stub.py       a stand-in OpenAI-compatible endpoint
tests/evaluator_stub.py   a stand-in evaluator that speaks the serve protocol
tests/mcp_stub.py         a stand-in MCP server for a task's project app
tests/loop_tests.py       unit tests for the wrap-up and context-shortening paths
artifacts/                dev-set exports (empty until eval/run.py has run)
```

## The loop

The model gets the task instruction and three tools that act in the task
container: `bash`, `read_file`, `write_file`. Each tool call runs there and its
result goes back to the model, until the model answers without a tool call. That
answer is the final message.

When the task serves its project apps over MCP (12 of the 29 dev tasks do:
documents, spreadsheets, email, CAD), those tools are offered too: one function
per tool while the whole catalog fits in 40,000 characters of schema JSON, and
`mcp_list` plus `mcp_call` past that. A server that fails to start is logged and
left out rather than taking the task down.

Around that loop:

- retries with backoff on rate limits, server errors and dropped connections;
- context shortening when a tool result floods the window;
- a wrap-up phase in the last 240 seconds of the task, where the model is asked
  to stop and summarise;
- `usage` reported for every model call, which is what the cost axis of the
  writeup is built from;
- a no-model path: with no `MODEL_NAME` set, the harness explores the container,
  writes a placeholder and finishes with `done`, so the protocol can be checked
  end to end before a model is wired in.

The model comes from the evaluator's proxy as `MODEL_NAME`, `MODEL_BASE_URL` and
`MODEL_API_KEY` (also `OPENAI_BASE_URL` / `OPENAI_API_KEY`). No key lives in this
repository.

## Run it locally

Three stand-in tests, no Docker and no model key needed. Each prints the final
message the grader would receive.

```bash
uv venv && uv pip install -r requirements.txt

# 1. protocol only: no model configured, the skeleton path runs
PORT=8799 python serve.py &
python tests/evaluator_stub.py --port 8799

# 2. the full loop against a canned endpoint: task -> tool call -> tool result
#    -> final message, with the tool actually running in the "container"
python tests/model_stub.py --port 8899 &
MODEL_NAME=stub MODEL_BASE_URL=http://127.0.0.1:8899/v1 MODEL_API_KEY=stub \
  PORT=8800 python serve.py &
python tests/evaluator_stub.py --port 8800

# 3. the MCP path: the model calls a tool the task serves, not the shell
python tests/mcp_stub.py --port 8901 &
python tests/model_stub.py --port 8899 --tool codes__lookup_code \
  --arguments '{"clause":"310.16"}' &
MODEL_NAME=stub MODEL_BASE_URL=http://127.0.0.1:8899/v1 MODEL_API_KEY=stub \
  PORT=8800 python serve.py &
python tests/evaluator_stub.py --port 8800 --mcp http://127.0.0.1:8901/mcp/
```

The two branches the stand-in evaluator never reaches have unit tests:

```bash
python tests/loop_tests.py     # wrap-up phase, context shortening, clipping
```

In test 2 the tool writes `/tmp/stub-work/model.txt`; in test 3 the MCP stub
prints the `tools/call` it received, which is the proof the call went through
the protocol and not around it.

## Against the real kit

```bash
git clone --depth 1 https://github.com/google-research/ple.git
cd ple
uv run python -m kit check ../pel-harness        # needs Docker and a model proxy
uv run python eval/run.py ../pel-harness         # writes ../pel-harness/artifacts/
uv run python -m kit artifacts ../pel-harness
```

`kit check` currently stops at the model stage, because no model proxy is
configured here. That is the next step, not a harness fault.

## Licence

Apache-2.0. `taskbridge.py` and the loop's shape come from
`google-research/ple` (Apache-2.0); `harness.py` says what was changed.
