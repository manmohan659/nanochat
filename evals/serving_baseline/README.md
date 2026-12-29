# Serving baseline

One command scores the deployed checkpoint through the production serving code
(`Inference.generate` in `modal/serve.py`), so the numbers describe what users get.

## Status

**The r6 results are not in this folder yet.** The full run finished on Modal on 2026-12-29 at commit
a3cea37. Reading its replies showed scoring mistakes, mainly in HumanEval and the tool probes. The rules
are fixed here (schema version 2), and the saved replies still have to be rescored before the results are added.

## Run it

You need the Modal account that serves the app (`pip install modal`, then `modal token new`),
and a clean checkout, because every result is tied to a commit.

```bash
modal run modal/baseline.py --trial   # 5 items per benchmark, shows real speed first
modal run modal/baseline.py           # full baseline, stops itself after 10 hours of GPU work
```

It uses the production GPU type, packages, and weights volume, in a separate app. The live app
is not changed. If the run stops early, the same command continues where it stopped. Add
`--pretrain` to also scan the 18 GB of pretraining shards for overlap.

On your own GPU, put `model.pt`, `meta.json` and `tokenizer.pkl` in `<folder>/d24-sft-r6/`,
install the packages listed in `modal/serve.py` plus `datasets`, then:

```bash
python -m scripts.check_overlap --out overlap.json --jsonl 'sft_data/*.jsonl'
python -m scripts.serving_baseline --weights-root <folder> --overlap overlap.json \
    --out evals/serving_baseline/results/my-run.json
```

HumanEval executes code written by the model. Run it in a container or a throwaway machine.

## Files written to `results/`

| File | Contents |
|---|---|
| `<tag>-<commit>.json` | Scores, checkpoint hashes, settings, seed, commit, dataset revisions, hardware |
| `<tag>-<commit>.jsonl` | Every reply, so any score can be checked by hand |
| `<tag>-<commit>.overlap.json` | Test questions found in training data, and what was not checked |

A benchmark that did not finish has `"score": null`. Scores are never estimated.

## What is measured

| Benchmark | Items | Correct when |
|---|---|---|
| GSM8K test | 200 | `#### N`, or else the last number in the reply, equals the answer |
| MMLU test | 300 | The reply gives the right letter. A reply with no readable letter is wrong |
| ARC-Easy, ARC-Challenge test | 150 each | Same as MMLU |
| HumanEval | 164 | The generated function passes the tests |
| Tool probes | 30 | The right tool, or no tool, was used and the model wrote the right answer in words. Tool data copied into the reply does not count. 5 probes have no fixed answer, so they only count towards tool choice |
| Chat probes | 12 | The model remembers a detail from earlier in the chat, or follows a format instruction |

- **Settings** are what the website sends: temperature 0.8, top-k 50, 512 new tokens, and the
  chat-api system prompt. Each item has a fixed seed. Items are picked by hash, so they never change.
  If the site's settings change, keep these for comparisons, or rerun every model with the new ones.
- **Two arms.** `classifier_on` is production. `classifier_off` disables
  `modal/_query_classifier.py`, so every tool call is the model's own choice.
- **Credit** goes only to text the model wrote. `serve.py` pastes search snippets and calculator
  results into the reply. Answers that appear only there are reported as `answer_visible_to_user`.
- **`score_without_overlap`** leaves out questions found in the training data.

## Limits to state when publishing

- With 200 items, the 95% interval is up to about 7 points either side. A smaller gain is not proven.
- The intervals cover which questions were drawn, not sampling luck. Repeat with other `--seed` values.
- The seed fixes a reply only on the same GPU type and torch version.
- Scores are not comparable with `scripts/chat_eval.py`, which picks the likeliest letter instead
  of reading a reply.
- Search uses fixed results, and returns nothing for the benchmarks. Live search changes daily and
  could return the test answers.
- Both probe sets are small. The tool probes were written with the classifier rules in view, and deliberately include
  prompts it misses and prompts it should ignore. They are not a sample of real traffic. The names in
  the search probes are invented, so a right answer has to come from the search result.
- The chat probes were written after hand tests of the live site showed r6 forgetting details and ignoring format
  instructions, so they lean towards its known weak spots. The long earlier replies in them are fixed text.
- `chat_sft.py` uses part of the GSM8K and MMLU test sets as validation data. That is not training,
  but checkpoints chosen by that loss are not fully independent of those tests.
