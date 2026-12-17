# Stage 1 Writeup: outline and evidence plan

Constraints from the competition: at most 2,000 words, all five rubric criteria
covered, a Media Gallery cover image, three figures, the repo URL under Project
Links and the 40-character commit SHA at the top of the Writeup. Judged out of
100; the top 100 advance. Everything below is a skeleton to fill with measured
results, not a draft.

## Rules of the form

- Headline finding in the first 150 words. Judges read for one sentence they can
  repeat.
- Every number comes from a dev-set run that is committed in `artifacts/` or
  recorded in a run log. No estimate without the run that produced it.
- Write for an ML researcher who has never read a drawing or a code table. Every
  engineering term gets its meaning in the same sentence it first appears.
- Three figures, each doing work the text cannot: architecture, score vs cost,
  failure breakdown.
- 2,000 words is a ceiling, not a target. 1,700 with three good figures beats
  2,000 with thin ones.

## Word budget

| Section | Words | Criterion served |
| --- | --- | --- |
| Headline + what the agent is | 250 | 5 (clarity) |
| How it fails, and what that taught us | 450 | 1 (insight & failure analysis) |
| One task, step by step, against an engineer | 500 | 2 (engineering reasoning) |
| Two model families, one harness | 300 | 3 (cross-model) |
| Where accuracy stops paying | 350 | 4 (efficiency) |
| What we would build next | 100 | 1 |
| Figure captions and table | 50 | 5 |

## 1. Headline and architecture (criterion 5, 15 points)

- One-sentence finding, stated as a comparison: which change moved the dev score
  most, by how much, on how many tasks.
- What the agent is: a tool-calling loop over `bash`, `read_file`, `write_file`
  and the task's MCP servers, with a wrap-up phase before the 6-hour limit and a
  context-shortening step when a tool result floods the window.
- **Figure 1, architecture diagram**: task container on the left, harness
  process and model proxy on the right, the four protocol requests, the MCP
  servers, and where the egress proxy sits. Show the per-task boundary and the
  6-hour clock. One picture that makes the whole system legible.

## 2. How it fails, and what that taught us (criterion 1, 25 points)

This is the highest-value section and the easiest to fake, so it must be real.

- A failure taxonomy over the 29 dev tasks, with counts: misread drawing callout,
  wrong code clause, unit error, stopped early, wrong file written, format not
  accepted, ran out of time, tool misuse. **Figure 3 is this breakdown.**
- Two or three failures narrated in detail: what the task asked, what the agent
  did, the exact point it went wrong, what a licensed engineer would have done
  differently.
- Ablations, each as "we added X and the dev score went from A to B (n tasks
  changed)": the wrap-up phase, the context-shortening step, giving the model a
  checklist prompt per task, a verification pass that re-reads its own
  deliverable.
- At least one idea that failed, with the measurement that killed it. A negative
  result reported honestly is worth more than a fourth small win.

## 3. One task, step by step, against an engineer (criterion 2, 25 points)

- Pick one dev task with a real trajectory and a real answer: a takeoff, a code
  check, a load or sizing calculation. Say why this one.
- Three columns in prose or a small table: what the task required, what the agent
  did, what the engineer's workflow is. Include the artifacts it read (drawing
  sheet, spec section, table row) and the tools it used.
- Name the domain skill that separated pass from fail on that task, and whether
  the harness gave the model any help with it.
- Be concrete about shortcuts: did it guess a nominal size, skip the code
  edition, round a unit, trust a label over the drawing?

## 4. Two model families, one harness (criterion 3, 15 points)

- Same harness, same dev tasks, at least two models including an open-weight or
  personal-API one. A table: model, dev score, tasks passed, mean input/output
  tokens per task, wall-clock per task, cost per task.
- Which changes helped every model, which helped only one. A change that only
  helps the model you tuned on is a finding, not a failure, if you say so.
- Close with the single `google-cloud/<id>` committed in `submission.yaml` for
  Stage 2 and one sentence of why.
- If a local or personal judge was used for dev scores, name it here; the
  organisers re-score `artifacts/` with the official judge.

## 5. Where accuracy stops paying (criterion 4, 20 points)

- **Figure 2, score vs cost**: dev score on the y-axis against a compute measure
  on the x-axis — model calls, tokens, wall-clock, or parallel verification
  attempts. Pick one and say why. Plot each configuration you actually ran.
- Mark the plateau and the knee. State the headroom left and what it would cost
  to reach it.
- Where the budget went: per task, the split between exploration (reading files),
  computation (solvers, scripts) and verification (re-reading its own output).
- The cheap wins and the expensive ones, separated.

## Figures and cover

1. Architecture diagram: system, boundaries, clock.
2. Score vs cost: measured points, plateau marked.
3. Failure breakdown on the 29 dev tasks: taxonomy counts, ideally stacked by
   task family (structural, civil, electrical, mechanical).
4. Cover image for the Media Gallery: the architecture diagram or a before/after
   of one deliverable, not a logo.

All three figures are required; a missing one costs more than a weak caption.

## Evidence this needs before it can be written

| Needed | Why | Blocked on |
| --- | --- | --- |
| `artifacts/` from a full dev run | every number in the writeup | Docker, Harbor, a model proxy or own model, a judge |
| Ablation runs (4–6 configurations) | criteria 1 and 4 | the same, one run each |
| Second and third model on the same dev set | criterion 3 | a second endpoint, or a local open-weight model |
| Failure taxonomy | criteria 1 and 2 | reading the 29 trajectories, not just the scores |
| Token and wall-clock accounting per task | criterion 4 | `usage` messages, which the harness already sends |

Rough sequencing: first a single dev run to prove the pipeline and produce
`artifacts/`, then the ablation sweep, then the second model, then write. The
figures come from the run logs; do not plan them before the runs exist.
