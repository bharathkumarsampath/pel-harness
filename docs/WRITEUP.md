# Stage 1 Writeup: skeleton

A working skeleton for the Kaggle Writeup, with every number and figure left as a
visible placeholder. Fill it in only from runs that exist. Budget: 2,000 words
maximum; the markers below are not part of that count.

Header, before anything else:

- Repository: https://github.com/bharathkumarsampath/pel-harness
- Commit: `<40-character sha of the submitted commit>`
- Model: `<the google-cloud/<id> committed in submission.yaml>`
- Dev-set judge: `<judge model, if it was not the leaderboard's Claude Opus 5.5>`

---

## The finding

[ONE SENTENCE: which change moved the dev score most, by how much, over how many
tasks. If nothing moved it much, say what did not work and why that is
interesting.]

Our agent is a tool-calling loop that reads a task, works inside the task
container with a shell, files and the project's own MCP tools, and writes its
deliverables where the task asks. On the 29 public dev tasks it scores
[DEV SCORE] with [MODEL].

**[FIGURE 1: architecture diagram — NOT PRODUCED. Needs the final component
list: harness process, model endpoint, task container, MCP servers, the four
protocol requests, the 6-hour clock.]**

## What it gets wrong, and what that taught us

[TAXONOMY TABLE: failure kind, count, example task. Kinds to fill from reading
the 29 trajectories: misread drawing callout, wrong code clause, unit error,
stopped early, wrong output path, format rejected, out of time, tool misuse.]

[FIGURE 3: failure breakdown across the 29 dev tasks — NOT PRODUCED. Needs the
taxonomy counts above, ideally stacked by task family.]

Two failures in detail:

- [TASK]: the task asked for [X]; the agent did [Y]; it went wrong at [the exact
  step]; an engineer would have [Z].
- [TASK]: [same shape].

Ablations, each measured on the dev set:

| Change | Dev score before | after | Tasks that moved |
| --- | --- | --- | --- |
| [wrap-up phase before the deadline] | [ ] | [ ] | [ ] |
| [context shortening on long tool results] | [ ] | [ ] | [ ] |
| [verification pass: re-read the deliverable] | [ ] | [ ] | [ ] |
| [one idea that failed] | [ ] | [ ] | [ ] |

## One task, step by step

[PICK ONE dev task with a real trajectory. Then, in prose: what the task
required, what the agent did (with the artifacts it read and the tools it
called), and what a licensed engineer's workflow is for the same task. Name the
domain skill that decided pass or fail — reading a drawing callout, checking a
code table row, running a solver, catching a unit.]

## Two models, one harness

[TABLE: model, dev score, tasks at or above 0.5, mean input and output tokens per
task, wall-clock per task, cost per task. At least two model families.]

Which changes helped every model: [ ]. Which helped only one: [ ]. What that
suggests about tuning to a single model: [ ].

Committed for Stage 2: `google-cloud/[MODEL]`, because [one sentence].

## Where accuracy stops paying

**[FIGURE 2: dev score against compute — NOT PRODUCED. Needs one axis (model
calls, tokens, wall-clock or parallel verification attempts) and one point per
configuration actually run.]**

The plateau sits at [ ]. Headroom left: [ ]. The budget split per task:
exploration [ ]%, computation [ ]%, verification [ ]%.

## What we would build next

[ONE PARAGRAPH: the two changes that would most likely move the dev score, and
the measurement that would show it.]

---

## Placeholders to resolve, in order

| Placeholder | Comes from | Blocked on |
| --- | --- | --- |
| dev score, per-task scores | `runs/<name>/results.json` | Docker, Harbor, a model, a judge |
| failure taxonomy | reading 29 trajectories | the same run |
| ablations | 4–6 configurations | the same run, repeated |
| second model | same harness, other `model_api` | model access |
| all three figures | the run logs | the runs |
| commit sha | `git rev-parse HEAD` at submission | the final commit |
