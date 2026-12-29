#!/bin/bash
# r8: the r7 mix plus answer-format rows (docs/answer-formats.md), started from d24-sft-r6 like r7.
# Run runs/sft_r7.sh data, train and eval first, on the same box: r8 reuses its files, and r7 is the comparison.
#
#   bash runs/sft_r8.sh data    # CPU, free
#   bash runs/sft_r8.sh train   # GPU
#   bash runs/sft_r8.sh eval    # GPU: intent test for r6, r7 and r8, then r7's probes and held-out tasks for r8
#
# FORMAT_WEIGHT repeats the format rows. SEQ_LEN, NPROC and EXTRA work as in sft_r7.sh; use the same SEQ_LEN as r7.
set -euo pipefail
cd "$(dirname "$0")/.."

export NANOCHAT_BASE_DIR="${NANOCHAT_BASE_DIR:-$HOME/.cache/nanochat}"
NPROC="${NPROC:-1}"
PY="${PY:-python3}"
R7="${WORK:-$NANOCHAT_BASE_DIR/r7}"
WORK="$NANOCHAT_BASE_DIR/r8"
CHECKPOINTS="$NANOCHAT_BASE_DIR/chatsft_checkpoints"
R6_STEP=754
SEQ_LEN="${SEQ_LEN:-16384}"
mkdir -p "$WORK"

run() { # run <module> <args...> on NPROC processes
    if [ "$NPROC" -gt 1 ]; then
        torchrun --standalone --nproc_per_node="$NPROC" -m "$1" -- "${@:2}"
    else
        $PY -m "$1" "${@:2}"
    fi
}

last_step() { # last_step <tag>
    find "$CHECKPOINTS/$1" -name 'model_*.pt' | sort | tail -1 | sed -E 's/.*model_0*([0-9]+)\.pt/\1/'
}

data() {
    [ -s "$R7/r7_joint_train.jsonl" ] || { echo "Run 'bash runs/sft_r7.sh data' first" >&2; exit 1; }
    $PY -m scripts.gen_answer_formats --train-out "$WORK/formats_train.jsonl" --val-out "$WORK/formats_val.jsonl"
    $PY -m scripts.mix_r7_data --source "$WORK/formats_train.jsonl:${FORMAT_WEIGHT:-2}" --val-source "$WORK/formats_val.jsonl" \
        --train-out "$WORK/formats_mixed.jsonl" --val-out "$WORK/formats_mixed_val.jsonl"
}

train() {
    # Same settings as r7. The r7 rows are passed unchanged, so the only difference is the format rows.
    # shellcheck disable=SC2086
    run scripts.chat_sft \
        --run=dummy --model-tag=d24-sft-r7-init --model-step=$R6_STEP --output-tag=d24-sft-r8 --tool-markers=special \
        --load-optimizer=0 --max-seq-len="$SEQ_LEN" --device-batch-size=$((16384 / SEQ_LEN)) --total-batch-size=131072 \
        --init-lr-frac=0.2 --warmdown-ratio=0.5 \
        --eval-every=25 --eval-tokens=2097152 --chatcore-every=-1 \
        --smoltalk-rows=0 --spelling-epochs=0 --identity-epochs=0 --mmlu-epochs=0 --gsm8k-epochs=0 --builtin-val=0 \
        --extra-train-jsonl="$R7/r7_joint_train.jsonl,$WORK/formats_mixed.jsonl" \
        --extra-val-jsonl="$R7/r7_joint_val.jsonl,$WORK/formats_mixed_val.jsonl" \
        ${EXTRA:-} 2>&1 | tee "$WORK/train.log"
}

evaluate() {
    local r7 r8
    r7=$(last_step d24-sft-r7) r8=$(last_step d24-sft-r8)
    for spec in "d24-sft-r6 $R6_STEP" "d24-sft-r7 $r7" "d24-sft-r8 $r8"; do
        read -r tag s <<<"$spec"
        TAG=$tag STEP=$s OUT="$WORK/intent_$tag.json" $PY -m scripts.eval_answer_formats | tee "$WORK/intent_$tag.log"
    done
    # Did the format rows cost any tool use, knowledge or recall? Compare with r7's logs from runs/sft_r7.sh eval
    TAG=d24-sft-r8 STEP=$r8 SOURCE=sft WITH_TOOLS=1 $PY -m scripts.eval_suite_v2 | tee "$WORK/probes_d24-sft-r8.log"
    $PY -m scripts.eval_agent --tag d24-sft-r8 --step "$r8" --tasks "$R7/agent_eval.jsonl" | tee "$WORK/agent_d24-sft-r8.log"
    $PY -m scripts.context_recall_eval --tag d24-sft-r8 --step "$r8" --lengths 2000 4000 8000 14000 --out "$WORK/recall_d24-sft-r8.json"
    run scripts.chat_eval -i sft -g d24-sft-r8 -s "$r8" -a "ARC-Easy|ARC-Challenge|MMLU|GSM8K" -x "${MAX_PROBLEMS:-400}" | tee "$WORK/heldout_d24-sft-r8.log"
}

case "${1:-}" in
    data) data ;;
    train) train ;;
    eval) evaluate ;;
    *) echo "usage: $0 data|train|eval" >&2; exit 2 ;;
esac
