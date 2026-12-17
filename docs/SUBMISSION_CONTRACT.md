# What a submission is

Everything here is read off the competition's own material: the overview and
rules pages on Kaggle, and `docs/` plus `kit/` in `google-research/ple`. Where
the two disagree, the disagreement is noted rather than resolved.

## The two halves

A submission is one commit of one repository holding:

1. **The harness**: `submission.yaml`, `serve.py`, and everything they need.
2. **`artifacts/`**: what that harness produced on the 29 public dev tasks, exported
   by `uv run python eval/run.py`.

On Kaggle you submit a **Writeup** (a Kaggle page, not a file upload) with the
repo URL under Project Links and the 40-character commit SHA at the top. Each
team may make one submission. Writeups can be un-submitted, edited and
re-submitted until the deadline; un-submitted drafts are not judged.

- Start: 9 November 2026
- Final submission: **5 January 2027** (writeup + committed repo with artifacts)
- Stage 1 judging complete, top 100 advance: 19 January 2027
- Stage 2 complete, winners: 26 January 2027

## Repository root

| File | Role |
| --- | --- |
| `submission.yaml` | name, `model_api`, `install`, `serve` |
| `serve.py` | starts the WebSocket server on `$PORT` |
| `harness.py` | the agent loop `serve.py` hands to the protocol |
| `taskbridge.py` | the reference protocol client (vendored, Apache-2.0) |
| `LICENSE` | Apache-2.0 or MIT, required |
| `artifacts/` | exported dev-set outputs, at most 512 MiB and 10,000 files, no Git LFS, no symlinks |

A private repo is allowed during the competition if the `ple-submission` GitHub
App is installed; it must be public at close.

## submission.yaml

```yaml
name: pel-harness
model_api: google-cloud/claude-opus-5-5
install: >-
  uv venv --python 3.12 /opt/harness/venv
  && uv pip install --python /opt/harness/venv/bin/python -r {src}/requirements.txt
serve: /opt/harness/venv/bin/python {src}/serve.py
```

`{src}` is the repository root inside the build container.

- `model_api` must be one of the sponsored models. The overview says "11
  Google-sponsored models" and lists eleven in `docs/models.md`; one line of the
  submission requirements says "8 official `google-cloud/<id>` models". Use an
  id from `docs/models.md` (eleven listed there) and run `uv run python -m kit
  models` to confirm against the installed kit.
- The same `model_api` must be the model the harness actually calls, and it must
  match what the Writeup reports. The proxy's key only works for that model;
  anything else gets `403`.

## install and serve

- `install` runs once in a `debian:bookworm` build container with a 30-minute
  timeout. `/opt/harness` may hold at most 2 GiB compressed.
- `serve` runs in the task's serve container. It must accept a WebSocket on
  `0.0.0.0:$PORT` within **120 seconds** of starting. The smoke test connects,
  asks for a test file write, and expects `done`.

## The protocol (`docs/protocol.md`, version 1)

One WebSocket, one task per connection, UTF-8 JSON frames of at most 16 MiB.
The evaluator opens the connection and sends:

```json
{"type": "task", "protocol": 1, "session": "3f2c...", "instruction": "...",
 "workdir": "/app",
 "limits": {"agent_timeout_sec": 21600, "exec_timeout_sec": 600,
            "max_output_bytes": 100000, "max_write_bytes": 10000000},
 "mcp_servers": []}
```

Requests the harness may send (up to 8 in flight), each with its own `id`:

| Request | Result |
| --- | --- |
| `exec` (`command`, `timeout_sec`) | `exit_code`, `output`, `truncated`, `timed_out` |
| `read_file` (`path`) | `ok`, `content_b64`, `size`, `truncated` |
| `write_file` (`path`, `content_b64`, `append`) | `ok`, `size` |
| `http` (`method`, `url`, `headers`, `body_b64`) | `ok`, `status`, `headers`, `body_b64` |

One-way messages: `log`, `usage` (model, input/output/cache-read tokens),
`done` (`final_message`), `error`. `done` ends the task normally; the grader
reads `final_message` alongside the deliverable files.

- `exec` runs `bash -c` in `workdir` in a fresh subshell. `cd` and exports do
  not carry over. Output past 100 KB keeps its head and tail.
- `read_file` / `write_file` move raw bytes as Base64, at most 10 MB per call;
  `append: true` extends a file. Parent directories are created.
- `http` only reaches the task's own `mcp_servers`. Task MCP servers are
  Streamable HTTP JSON-RPC (`initialize`, `tools/list`, `tools/call`) and their
  catalog can hold hundreds of tools.
- 20 malformed frames end the task as the harness's outcome.

## Limits and fault attribution

- Per task: 2 CPUs, 4 GB RAM, read-only `/opt/harness`, 1 GB writable `/tmp` and
  `$HOME`, no internet except the egress proxy, **6 hours**.
- `agent_timeout_sec` is the time left when the task message is sent. When it
  runs out the evaluator sends `cancel`, stops in-flight requests, and keeps the
  socket open for 10 seconds for a final `done`. A harness that has already set a
  final message still gets it graded.
- The egress proxy drops a connection that moves no bytes for 30 minutes: stream
  long model calls or keep them under that.
- Crashes, timeouts, protocol violations and container exhaustion count against
  the harness. Evaluator-side faults (Docker, proxy outages, rate limits) are
  re-run without penalty.
- Model calls go through the proxy as `MODEL_BASE_URL` / `MODEL_API_KEY` /
  `MODEL_NAME` (also `OPENAI_BASE_URL` / `OPENAI_API_KEY`; Claude and Gemini get
  their native base URLs too).

## Stage 1: the Writeup

At most 2,000 words, scored out of 100:

| Criterion | Points |
| --- | --- |
| Insight & failure analysis | 25 |
| Engineering reasoning | 25 |
| Cross-model generalizability | 15 |
| Efficiency & scaling | 20 |
| Clarity & visuals | 15 |

Required: coverage of all five criteria, a Media Gallery cover image, and three
figures — an architecture diagram, a score-vs-cost plot, and a failure breakdown
on the 29 dev tasks. Top 100 advance. See `STAGE1_WRITEUP_OUTLINE.md`.

## Stage 2: hidden tasks

- 56 hidden tasks (6 structural, 9 civil, 18 electrical, 23 mechanical), three
  runs each: 168 task runs, each scored 0 to 1.
- Final ranking is mean score on the Stage 2 performance-cost Pareto frontier.
  A finalist needs a mean score of at least **0.138** to qualify.
- Prizes: 250k / 100k / 50k (400k total). Ties break on Stage 1 score, then
  earlier submission timestamp.
- Entries are checked for reproducibility: committed `artifacts/` are re-scored
  and a random dev sample is re-run live. Hard-coded outputs are disqualified.

## Fair play

- No hard-coding answers, no branching on task identity, no reading the dev-set
  graders or your own `artifacts/` at run time.
- `artifacts/` must be exported by `eval/run.py` from the submitted harness on
  the declared `model_api`; do not edit them by hand or produce them with another
  harness or model.
- No web search or external APIs; only the declared model's endpoint.

## What this repository has, and what it does not

Present:

- the entry layout above, with `submission.yaml`, `serve.py`, `harness.py`, the
  vendored `taskbridge.py`, and the Apache-2.0 `LICENSE`;
- a working tool-calling loop (bash, read_file, write_file) over the protocol,
  with retries, context-overflow shortening, a wrap-up phase before the
  deadline, usage reporting and a no-model fallback path;
- two stand-in tests that drive the real protocol locally: `tests/model_stub.py`
  and `tests/evaluator_stub.py`. Both pass.

Missing, in the order it blocks work:

1. **`artifacts/`.** Nothing is exported yet. It needs Docker, Harbor, a model
   proxy (or a model of your own) and a judge; see `eval/README.md`. Until it
   exists this entry cannot be submitted.
2. **MCP tools.** Tasks that serve project applications (email, documents,
   spreadsheets, CAD) need the MCP path: `taskbridge.MCPClient` plus
   `Session.http`. The loop does not expose them yet, so those tasks would run
   blind.
3. **A second and third model.** Criterion 3 needs the same harness on at least
   two model families with a comparison table.
4. **Ablations and the score-vs-cost sweep.** Criteria 1 and 4 are built from
   controlled changes on the dev set; nothing has been measured.
5. **Domain tooling.** Drawing reading, code-table lookup and solver runs are the
   places the dev set is won; the harness currently gives the model only a shell.
