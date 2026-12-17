# artifacts/ is empty on purpose

This folder holds the dev-set exports that get graded: one folder per dev task
with `final_message.md` and the files the harness produced. The competition
requires them to be exported by `eval/run.py` from this harness on the declared
`model_api`, so they cannot be written by hand or copied from another entry.

Generate them with:

```bash
uv run python eval/run.py ../pel-harness
```

The run needs Docker, Harbor, a model proxy (or a model of your own) and a judge;
see `eval/README.md` in `google-research/ple`. Then commit everything together:
`git add -A && git commit -m "dev artifacts"`.
