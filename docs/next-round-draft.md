# Next round: ready, not run

## Run it (costs money: ask Manmohan first)

```bash
modal run --detach modal/next_round.py --start march  --approve-dollars 8.06   # from the March chat model
modal run --detach modal/next_round.py --start cpt16k --approve-dollars 8.06   # from the 16K base model
modal volume get samosachaat-next /<start>-<commit12>/status.json -            # progress
modal run modal/next_round.py --start march --fetch                            # scores and gate, no GPU
```

One job does everything inside Modal, so a sleeping laptop cannot strand a stage: data on CPU
(overlap removal first), training on one H100 with a snapshot every 100 updates, then three L4 calls
that score the new model and r6 on the same questions, then the gate (`scripts/next_round_gate.py`).
Caps: data 40 min, training 60 min, each scoring call 45 min, everything 3 hours after launch, at most
$8.06 at list prices. It shares r7 and r8's launch lock, so it refuses to overlap them. Nothing is
uploaded or deployed. Expected cost about $5. GSM8K may not finish all 400 questions on an L4; the gate
then compares the questions both models answered and says how many.


Why: r7 learned the tool format (agent 48/100, probes 8/10) but left ARC, MMLU and GSM8K at chance and
recall unchanged. 65% of its rows were three template generators, repeated 2 to 6 times, and the built-in
SmolTalk, MMLU and GSM8K rows were off. The March chat model, trained with MMLU x3 and GSM8K x4, scored
ARC-Easy 64.5% and MMLU 36.3% (report/chat-evaluation-sft.md on Hugging Face). Nothing below has run.

## Step 1: decide the starting checkpoint (modal/diagnose.py, about $1)

| Diagnosis result | Start from |
|---|---|
| March chat model clearly above r6 on `cloze` and `chat` | March chat model (`chatsft_checkpoints/d24`, step 484) |
| Base or CPT-16K above r6 on `cloze`, March model not | That base checkpoint, with the full mix below |
| Everything at chance on `cloze` | Do not run more SFT. The knowledge is missing, so the money belongs in pretraining |

"Clearly above" means a paired gain beyond the 95% margin on the same 400 questions, not a raw gap.

## Step 2: check overlap before any spend (CPU only)

`python -m scripts.check_overlap --out overlap.json --jsonl "$WORK/next_train.jsonl"` checks MMLU
auxiliary_train, GSM8K train and SmolTalk train (always included) plus our own rows against the MMLU, ARC,
GSM8K and HumanEval test questions. The r6 baseline found MMLU 26 of 13,937, ARC-Easy 18 of 2,376,
ARC-Challenge 8 of 1,172 and GSM8K 1 of 1,319. Those rows must be removed from training, or the overlapping
questions left out of every score (serving_baseline already reports `score_without_overlap`). MMLU
auxiliary_train is partly built from ARC train, so ARC counts must be checked, not assumed. Only training
splits are used: MMLU auxiliary_train, GSM8K train, SmolTalk train, ARC train.

## Step 3: the mix

Shares are by tokens. They are reasoned, not tuned.

| Part | Source | Share | Repeats |
|---|---|---|---|
| Broad chat | SmolTalk train, `--smoltalk-rows=100000` | about 50% | 1 |
| Multiple choice | MMLU auxiliary_train `--mmlu-epochs=1`, with the correct letter balanced across A to D | about 20% | 1 |
| Maths with the calculator | GSM8K train `--gsm8k-epochs=2` | about 5% | 2 |
| Our skills | r7 mix with the template generators cut to joint x2, agent x2, long x1, creator x5, plus r8's format rows x1 | about 20% | at most 2 |
| Identity | `--identity-epochs=1` | small | 1 |

Letter balance needs a small change to tasks/mmlu.py: shuffle each row's choices with a fixed seed, so the
answer is not always where the source put it. Report the letters each model picks next to its accuracy.

```bash
# from the chosen checkpoint, copied to base_checkpoints/<INIT_TAG>
python -m scripts.chat_sft --run=dummy --model-tag="$INIT_TAG" --model-step="$INIT_STEP" \
    --output-tag=d24-sft-r9 --tool-markers=special --load-optimizer=0 \
    --max-seq-len=16384 --device-batch-size=1 --total-batch-size=131072 \
    --init-lr-frac=0.2 --warmdown-ratio=0.5 --eval-every=50 --chatcore-every=-1 \
    --smoltalk-rows=100000 --mmlu-epochs=1 --gsm8k-epochs=2 --spelling-epochs=0 --identity-epochs=1 \
    --builtin-val=1 --extra-train-jsonl="$WORK/next_train.jsonl" --extra-val-jsonl="$WORK/next_val.jsonl"
```

Test one change at a time first: the same recipe with and without the multiple-choice share.

## Step 4: gate, fixed before training

- MMLU and ARC: a paired gain over the start checkpoint beyond the 95% margin, on the same 400 questions
  (scripts/diagnose_mc.py saves every answer), scored with and without overlapping questions.
- GSM8K no worse than the start checkpoint.
- Probes, agent test and recall no worse than r7.
- Val bpb is not a gate: the validation file changes every round.

## Cost (estimate)

About 100M tokens is about 760 updates of 131,072 tokens. At r7's measured 1.8 s per update on one H100,
that is about 25 minutes of training, about $2. Scoring should run on an L4 at about a fifth of the price.
With setup, about 1 GPU hour, roughly $4 to $6. r8 waits for this result; its format rows join this mix.
