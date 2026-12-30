# Progress page

Shows whether the model is improving, from the result files, as one HTML file that opens in any browser.

```bash
python -m scripts.progress_page <folder with results>   # writes progress.html
```

It needs Python and nothing else. Point it at any folder that holds the summaries from
`modal run modal/baseline.py`, and the `comparison.json` that
`scripts/r7_run.py` saves after training, and the `gate.json` and `new_mc.json` of the next round. It searches subfolders. Run it again
whenever new results arrive. With no results it still builds, and shows "No score".

- Scores are copied from the files, never estimated.
- A run that did not finish, was a trial, or used different questions or settings than round 6 is left out, and the page says which.
- A `"note"` in `gate.json` is shown beside its result, for example when a run was cut short.
- Round 6 has to be scored first. Without it, later rounds have nothing to be compared with.
- Rounds 1 to 6 on the small test come from `evals/eval_results.jsonl` and `eval_results_v2.jsonl` in the
  Hugging Face model repo. They are typed into `scripts/progress_page.py`.

The font is Rozha One (SIL Open Font License, `assets/rozha-OFL.txt`).
