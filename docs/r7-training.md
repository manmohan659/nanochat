# r7: train thinking and tool use together

Phase A of [TRAINING_ROADMAP.md](../TRAINING_ROADMAP.md). It continues from `d24-sft-r6` and teaches one
pattern: think, call a tool if one is needed, then answer from the result. It also trains at 16,384 tokens, to win
back the context the base model had: r6 was trained and saved at 4,096.

## Run it

On a rented Linux box with one H100 (about 60 GB of free disk):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh && source ~/.bashrc
git clone https://github.com/manmohan659/nanochat.git && cd nanochat
uv sync --frozen --extra gpu && source .venv/bin/activate   # locked versions; unpinned installs break

bash runs/sft_r7.sh data     # CPU, no API key: generate, download, mix
bash runs/sft_r7.sh train
bash runs/sft_r7.sh eval     # probes and held-out tasks for r6, then r7
```

Do the `data` step first and read its counts before paying for training: each file prints how many rows it
kept and why it dropped the rest. Downloads need `HF_TOKEN` in the environment only if the model repo is private.
Set `TAVILY_API_KEY` for real search results during `eval`; without it, searches return nothing, which still
tests whether the model calls the tool. `NPROC=8` runs training on eight GPUs.

Upload the result (`~/.cache/nanochat/chatsft_checkpoints/d24-sft-r7`) before you shut the box down.

## Cost (estimate, not measured)

| | |
|---|---|
| Training data | about 21M tokens (3M of them multi-step rows), about 160 updates of 131,072 tokens |
| Training on 1 H100 | about 5 to 10 minutes, scaled from the base model's 16K extension: 1,200 updates of 131,072 tokens in 4.82 minutes on 8 H100s, 33.8 GB per GPU |
| Setup, downloads and evals | 1.5 to 3 hours; evals are most of it |
| **Total** | **2 to 3.5 GPU-hours, about $8 to $22** at $3.83 (H100 median, week of 28 Dec 2026) to $6.16 per GPU-hour |
| Data generation | $0 |

The roadmap's plan of 2 hours on 8 H100s would cost about $61 to $99 at those prices. This run does not need it.
The token count assumes about 10,000 unique rows in `r6_train.jsonl`; the `data` step prints the real number.

## Pass or fail

r7 passes only if all of these hold:

1. `eval_suite_v2` fully passes 10/10 for r7. Its engine has no query classifier, so every tool call is the model's own.
2. ARC, MMLU and GSM8K in `heldout_d24-sft-r7.log` are no worse than in `heldout_d24-sft-r6.log`. With 400
   questions per task, a gap under about 5 points is noise.
3. The 33-probe suite on Hugging Face stays at 32/33 or better. That suite is not in this repository.
4. Recall: `recall_d24-sft-r7.json` is at least as good as r6 at 2,000 tokens, and clearly better at 8,000 and 14,000.
   It asks for 10 facts per length, so a difference of one or two means little.
5. Validation bpb ends below its step 0 value, which is r6 on the same data. r6 never saw the special-token
   format, so an improvement here is necessary but proves little by itself. It is not comparable to r6's published 0.2635.

**Risk of the longer context.** The context length also sets how far each attention layer looks back: 1,024 and 4,096
tokens in r6, 4,096 and 16,384 at 16K. The base model was trained with the longer windows, but r4 to r6 were not
trained on anything past 4,096 tokens. If r7 gets worse on the probes or held-out scores, rerun with
`SEQ_LEN=4096 bash runs/sft_r7.sh train`; that repeats only the minutes of training. That run skips the long
conversations over 4,096 tokens. Never raise `sequence_len` in r6's own metadata instead: it was not trained that way.

If the probes fail but held-out scores hold, raise `--init-lr-frac` to 0.4 or the joint weight in `runs/sft_r7.sh`.
If held-out scores drop, lower them. Settings here are reasoned, not tuned: no r7 run has happened yet.

## Multi-step tool use

`scripts/eval_agent.py` runs 100 tasks with wordings, cities and companies that training never sees, against a
simulated search, and checks the exact answer. `sft_r7.sh eval` runs it for r6 and r7. No checkpoint has a score yet.
The tasks come from the same templates as the training rows, so a good score shows the skill was learned, not that
it works on every real question.

The server (`modal/_generate.py`) lets a checkpoint with special-token markers make up to four tool calls in one reply.
It refuses a repeated call, and ends the reply if the model keeps calling after a refusal. Checkpoints with text
markers (r6) stay at one call of their own. For those, `modal/_planner.py` runs a tool for each part of a question first.

## Deploying r7

r6 learned tool markers as plain text and r7 learns real special tokens. `modal/serve.py` handles both: training
records `tool_markers` in the checkpoint's `meta_*.json`, and the server reads it. r6 has no entry, so it keeps the
text format. To switch, point `MODEL_TAG`, `MODEL_PT` and `META_JSON` at r7 and run `modal deploy modal/serve.py`.
The start-up log must say `Tool markers: special`.

Send `"tool_classifier": false` in a request to check that r7 calls tools without the classifier. The classifier
stays on by default, and its forced searches skip the thinking step, so turn it off for r7 only once r7 passes.

## What the data is

- **Multi-step rows** (`scripts/gen_agent_steps.py`): 2,000 unique questions that need two or three tool calls:
  look up then calculate, compare two searches, search again after an empty result, weigh two offers. A third of
  them have no think block, like the normal chat mode. Search results are invented here too.
- **Joint rows** (`scripts/gen_joint_think_tool.py`): 3,000 unique questions, 1,000 each for web search,
  calculator and no tool. Calculator values come from the real tool. **Search results are invented**, so the model
  learns to copy the result, not to remember it. Never reuse them as facts.
- **Long conversations**: 300 chats of about 2,500 to 16,000 tokens, stitched from the joint rows, with facts at the start and a
  question about one at the end. Half use the normal-mode prompt and no thinking. They share no facts or questions
  with the recall test in `modal/_recall.py`.
- **Existing rows** (`scripts/mix_r7_data.py`): reasoning, tool use, creator, persona, desserts and the unique rows
  of r6's training file. Marker text becomes real tokens, tool results leave the loss, and rows with an unclosed
  think block or no answer are dropped.
- Validation and probe questions are removed from training.
- The joint rows are template-built, so their wording is narrow. If r7 handles these phrasings but not real ones,
  the next step is more varied questions.
