#!/bin/bash
# r8: the r7 mix plus answer-format rows (docs/answer-formats.md), started from d24-sft-r6 like r7.
# Run runs/sft_r7.sh data first, on the same box: r8 reuses its files. Train r7 too, because it is the comparison.
#
#   bash runs/sft_r8.sh data    # CPU, free
#   bash runs/sft_r8.sh train   # GPU
#   bash runs/sft_r8.sh eval    # GPU: intent test for r6, r7 and r8, then r7's checks on r8. A rerun retries only what failed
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

last_step() { # last_step <tag>: newest finished checkpoint, or nothing. A meta file marked "finished": false is a mid-run save
    local meta
    meta=$({ find -L "$CHECKPOINTS/$1" -name 'meta_*.json' -exec grep -LE '"finished": *false' {} + 2>/dev/null || true; } | sort | tail -1)
    if [ -n "$meta" ]; then sed -E 's/.*meta_0*([0-9]+)\.json/\1/' <<<"$meta"; fi
}

FAILED=()
check() { # check <name> <command...>: skip it if it finished before, and carry on if it fails
    local name="$1" log="$WORK/$1.log"
    shift
    if [ -e "$log.done" ]; then
        echo "== $name: already done"
    elif "$@" 2>&1 | tee "$log"; then
        touch "$log.done"
    else
        echo "== $name: FAILED, see $log" >&2
        FAILED+=("$name")
    fi
}

data() {
    [ -s "$R7/r7_joint_train.jsonl" ] || { echo "Run 'bash runs/sft_r7.sh data' first" >&2; exit 1; }
    $PY -m scripts.gen_answer_formats --train-out "$WORK/formats_train.jsonl" --val-out "$WORK/formats_val.jsonl"
    $PY -m scripts.mix_r7_data --source "$WORK/formats_train.jsonl:${FORMAT_WEIGHT:-2}" --val-source "$WORK/formats_val.jsonl" \
        --train-out "$WORK/formats_mixed.jsonl" --val-out "$WORK/formats_mixed_val.jsonl"
}

train() {
    if [ -n "$(last_step d24-sft-r8)" ]; then
        echo "r8 is already trained. Delete $CHECKPOINTS/d24-sft-r8 and $WORK/*.done to train it again."
        return
    fi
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
    [ -n "$r8" ] || { echo "Run 'bash runs/sft_r8.sh train' first" >&2; exit 1; }
    for spec in "d24-sft-r8 $r8" "d24-sft-r7 $r7" "d24-sft-r6 $R6_STEP"; do
        read -r tag s <<<"$spec"
        [ -n "$s" ] || { echo "== intent_$tag: no checkpoint, skipped" >&2; FAILED+=("intent_$tag"); continue; }
        check "intent_$tag" env TAG="$tag" STEP="$s" OUT="$WORK/intent_$tag.json" "$PY" -m scripts.eval_answer_formats
    done
    # Did the format rows cost any tool use, knowledge or recall? Compare with r7's scores
    R7_METRICS="$WORK/probes_d24-sft-r8.json" TAG=d24-sft-r8 STEP="$r8" SOURCE=sft WITH_TOOLS=1 check probes_d24-sft-r8 "$PY" -m scripts.eval_suite_v2
    R7_METRICS="$WORK/agent_d24-sft-r8.json" check agent_d24-sft-r8 "$PY" -m scripts.eval_agent --tag d24-sft-r8 --step "$r8" --tasks "$R7/agent_eval.jsonl"
    check recall_d24-sft-r8 "$PY" -m scripts.context_recall_eval --tag d24-sft-r8 --step "$r8" --lengths 2000 4000 8000 14000 --out "$WORK/recall_d24-sft-r8.json"
    # GSM8K is the slowest, so it goes last and can pick up where it stopped
    for task in ARC-Easy ARC-Challenge MMLU GSM8K; do
        R7_METRICS="$WORK/${task}_d24-sft-r8.json" R7_PROGRESS="$WORK/${task}_progress.json" \
            check "${task}_d24-sft-r8" run scripts.chat_eval -i sft -g d24-sft-r8 -s "$r8" -a "$task" -x "${MAX_PROBLEMS:-400}"
    done
    if [ "${#FAILED[@]}" -gt 0 ]; then
        echo "Not finished: ${FAILED[*]}. Run eval again to retry only these." >&2
        exit 1
    fi
    echo "All r8 checks finished. Results are in $WORK"
}

case "${1:-}" in
    data) data ;;
    train) train ;;
    eval) evaluate ;;
    *) echo "usage: $0 data|train|eval" >&2; exit 2 ;;
esac
