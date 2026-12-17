# Running the same harness on a second model family

Criterion 3 (15 points) wants the same harness measured on at least two models,
ideally across families, with a table in the Writeup saying which changes helped
every model and which helped only one.

Nothing here has been run yet: this needs a model endpoint for each family. The
harness itself needs no change. It reads `MODEL_NAME`, `MODEL_BASE_URL` and
`MODEL_API_KEY` from the environment, and all eleven sponsored models speak
OpenAI Chat Completions, so switching is a `submission.yaml` edit.

## Procedure, one model at a time

```bash
# 1. pick the model in the entry (this is the field that also goes to Stage 2)
$EDITOR submission.yaml        # model_api: google-cloud/<id>

# 2. run the dev set into its own folder, so runs never overwrite each other
uv run python eval/run.py ../pel-harness \
  --env-file local.env --out runs/<short-model-name>

# 3. read the mean and the per-task scores
jq '.tasks[] | {id, score}' runs/<short-model-name>/results.json
jq '.. | .mean? // empty' runs/<short-model-name>/results.json
```

`results.json` records one row per task with a `score` in `[0, 1]` and a mean
across the run. Keep the run folders: they are the evidence for every number in
the Writeup, and re-running a single task later should not overwrite them.

## Which models to compare

Pick two families, not two sizes of one family:

- a frontier Claude or Gemini id (the default `google-cloud/claude-opus-5-5` is
  the model the leaderboard's judge uses);
- one open-weight id from the list, `google-cloud/gpt-oss-120b` or
  `google-cloud/llama-4-maverick`, which also shows what a cheaper model does to
  the cost axis.

A third run on `google-cloud/gemini-3.8-flash` is worth it if time allows: fast
and cheap, and a useful lower bound on the score-vs-cost plot.

## Table to fill

| Model | Dev score | Tasks ≥ 0.5 | Input tokens / task | Output tokens / task | Wall-clock / task | Cost / task |
| --- | --- | --- | --- | --- | --- | --- |
| google-cloud/ | | | | | | |
| google-cloud/ | | | | | | |

Token counts come from the harness's own `usage` messages, which the run records
per task; check the run's per-task rows for the field names before filling the
columns.

## The ablations, per model

Run the same set of changes on both models, so the writeup can separate changes
that generalize from changes that only suit one model:

1. baseline (what is committed now);
2. wrap-up phase disabled;
3. context shortening disabled;
4. a verification pass that re-reads the deliverable before finishing.

For each, record the dev score and which tasks flipped. A change that helps only
one model is a finding, provided the writeup says so plainly.

## Cost

`eval/run.py` needs Docker, Harbor, a model endpoint per family and a judge. The
same machine that produces `artifacts/` produces this table; the two should be
done in the same session so the numbers come from one environment.
