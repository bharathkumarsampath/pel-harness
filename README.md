# pel-harness

An entry for [Physical-Engineering's Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam):
a tool-calling agent harness that runs inside the task container over the
competition's serve protocol.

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
tests/model_stub.py       a stand-in OpenAI-compatible endpoint
tests/evaluator_stub.py   a stand-in evaluator that speaks the serve protocol
artifacts/                dev-set exports (empty until eval/run.py has run)
```

## The loop

The model gets the task instruction and three tools that act in the task
container: `bash`, `read_file`, `write_file`. Each tool call runs there and its
result goes back to the model, until the model answers without a tool call. That
answer is the final message.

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

Two stand-in tests, no Docker and no model key needed:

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
```

Both print the final message the grader would receive and leave their files in
`/tmp/stub-work/`.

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
