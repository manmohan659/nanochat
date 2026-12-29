# RL on tasks that can be checked automatically

`scripts/chat_tool_rl.py` trains on generated reasoning and tool tasks mixed with the GSM8K training set.
`scripts/rl_eval.py` measures a checkpoint before and after.

"Model weight programming" could mean several things. This is one reading of it: RL changes the weights by
rewarding replies that a program has checked. Nothing here edits or merges weights directly, or uses LoRA.

## Why the first attempt had no signal

`TRAINING_REPORT.md` on Hugging Face says all 8 samples of a prompt scored the same, so the gradient was zero.
It puts that down to SFT already being strong enough. The old reward explains it at least as well. For
"What is 12% of 250?", once the calculator has been called and has returned 30:

| Reply after the tool result | Old reward | New reward |
|---|---|---|
| `12% of 250 is 30.` | 1.0 | 1.0 |
| `12% of 250 is 31.` | 1.0 | 0.2 |
| (nothing) | 1.0 | 0 |

The old check looked for the answer anywhere in the reply, and the tool result is part of the reply. Any
model that reliably calls the tool gets the same score every time, right or wrong. The logs and training rows of
that run are not in git, so this is what the code does, not proof of what happened in that run.

Text markers may have played a part too: r3, the checkpoint used, is older than r6, and the old check also accepted markers written
as plain text, with a made-up tool result behind them.

Two more faults: the seed file expected 45 for 12% of 250 (it is 30), and with its 3 rows and the default 8
examples per step the script computed 0 steps and exited without training or an error.

## Reward

| Reply | Reward |
|---|---|
| Malformed, cut off, forged tool result, no final answer | 0 |
| Wrong, no useful tool call | 0 |
| Wrong, with useful tool calls on a task that needs them | up to 0.2 |
| Right | 0.8, plus up to 0.2 for tool use |

A calculator call is useful if it computed the answer or a listed step (typing in a bare number is not a computation).
A search is useful if it returned the needed document. Grading uses the engine's token mask, so a tool result that
the model wrote itself is recognised as forged. `tests/test_verifiable_rl.py` holds the attempts to cheat.

Search runs offline over invented places, so the answers cannot be remembered and rollouts cost no API credit.

## Data separation

- Training and held-out tasks have different wordings, numbers and places. Three kinds of task exist only in held-out.
- GSM8K: trains on the training set minus its last 500 problems, which are used to follow progress. The test set is only
  read by `rl_eval.py`.

## Running it

**Start from r7, not r6.** According to the r7 work (PR 107), r6 was trained with tool markers stored as plain text and not as
special tokens. The engine only runs a tool on the special tokens, so from r6 the tool calls would never run and would all score 0. The script
stops with an explanation if it sees this. As of 2026-12-29, r7 has not been trained and r6 is the newest SFT checkpoint on Hugging Face.
No GSM8K result is published for either, so the baseline has to be measured first.

The commands assume an 8x H100 machine set up as in `TRAINING_ROADMAP.md` section 2, with `d24-sft-r7` and the tokenizer in place.

```bash
R="torchrun --standalone --nproc_per_node=8 -m"

# 1. Baseline
$R scripts.rl_eval -- --source=sft --model-tag=d24-sft-r7 --out=before.json
TAG=d24-sft-r7 STEP=<last step> SOURCE=sft python -m scripts.eval_suite_v2 | tee probes_before.txt

# 2. Pilot. Go on only if `varied` is well above 0.05 and the logged replies look sane
$R scripts.chat_tool_rl -- --model-tag=d24-sft-r7 --output-tag=d24-rl-pilot \
  --num-steps=60 --log-rollouts=pilot_rollouts.jsonl

# 3. Full run (623 steps)
$R scripts.chat_tool_rl -- --model-tag=d24-sft-r7 --output-tag=d24-rl-r1 --run=d24-rl-r1

# 4. After, on the last checkpoint
$R scripts.rl_eval -- --source=rl --model-tag=d24-rl-r1 --out=after.json
TAG=d24-rl-r1 STEP=622 SOURCE=rl python -m scripts.eval_suite_v2 | tee probes_after.txt
python -m scripts.rl_eval --compare before.json after.json
```

**Success** means GSM8K test `correct` rises with p < 0.05, held-out tool tasks do not fall, and no tool probe that passed before
fails after. If only `strict` rises, the model learned the `#### 45` format and did not get better at reasoning.
Anything else is a null result and should be reported as one. The probe suite in git has 4 probes; the 33-probe
version is on Hugging Face and is the better check.

## Cost (estimate, nothing has been run on a GPU)

| | 8x H100 time | At $2.69 to $4.50 per GPU hour |
|---|---|---|
| Setup, baseline and pilot | 1.5 to 2 h | $32 to $72 |
| Full run and final evaluation | 4 to 6 h | $86 to $216 |

Upstream reports about 1.5 h for its GSM8K RL stage (467 steps, up to 256 new tokens, d20). This scales that by the
number of steps (623), the longer replies (up to 512) and the deeper model. The pilot gives the real time per step.
Prices are list prices seen in December 2026: Runpod community $2.69, Nebius $4.50.

## Dry run

The real checkpoint was not reachable from the machine this was written on, so the dry run used a throwaway 4-layer model
trained for a few minutes on CPU on four of the task kinds. It shows that the pipeline works and that rewards vary. It says
nothing about how d24 will do.

| Sampling | Prompts whose 8 samples scored differently | Rewards seen |
|---|---|---|
| Temperature 1.0, 200 tokens | 17 of 80 | 0, 0.2, 1.0 |
| Temperature 1.3, 320 tokens | 38 of 64 | 0, 0.2, 1.0 |

Grading the same replies with the old kind of check, 33 of 64 prompts varied in the second run, so on this small model the old
reward was not flat either. It did give full marks to 17 of 400 tool-task replies that were wrong or malformed (171 of 488 in the
first run, mostly replies that were cut off).

Two CPU processes ran the multi-GPU code paths of the script, with the distributed optimizer swapped for the
single-process one because the CPU backend does not support it. No run on several GPUs has been done.
