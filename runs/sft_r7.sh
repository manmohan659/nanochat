#!/bin/bash
# r7: joint thinking + tool-use SFT on top of d24-sft-r6. See docs/r7-training.md.
#
#   bash runs/sft_r7.sh data    # generate, download and mix the data (CPU, free)
#   bash runs/sft_r7.sh train   # GPU
#   bash runs/sft_r7.sh eval    # GPU: probes and held-out tasks for r6 and r7
#
# SEQ_LEN=4096 trains at r6's context length instead of 16K. NPROC=8 uses eight GPUs. EXTRA="--flag=value" is appended to the training command.
set -euo pipefail
cd "$(dirname "$0")/.."

export NANOCHAT_BASE_DIR="${NANOCHAT_BASE_DIR:-$HOME/.cache/nanochat}"
NPROC="${NPROC:-1}"
PY="${PY:-python3}"
HF_REPO="${HF_REPO:-ManmohanSharma/nanochat-d24}"
export HF_REVISION="${HF_REVISION:-33279b77a6b3582ef206287d1e91101118d66b58}"
WORK="${WORK:-$NANOCHAT_BASE_DIR/r7}"
DATASETS="$WORK/hf/datasets"
R6_STEP=754
SEQ_LEN="${SEQ_LEN:-16384}" # 16384 wins back the base model's context; r6 itself was trained at 4096
mkdir -p "$WORK"

run() { # run <module> <args...> on NPROC processes
    if [ "$NPROC" -gt 1 ]; then
        torchrun --standalone --nproc_per_node="$NPROC" -m "$1" -- "${@:2}"
    else
        $PY -m "$1" "${@:2}"
    fi
}

data() {
    $PY -m scripts.gen_joint_think_tool --train-out "$WORK/joint_train.jsonl" --val-out "$WORK/joint_val.jsonl" --long-out "$WORK/long_train.jsonl"
    $PY -m scripts.gen_agent_steps --train-out "$WORK/agent_train.jsonl" --val-out "$WORK/agent_val.jsonl" --eval-out "$WORK/agent_eval.jsonl"
    $PY - "$HF_REPO" "$WORK/hf" "$NANOCHAT_BASE_DIR" <<'PYEOF'
import os, shutil, sys
from huggingface_hub import hf_hub_download
repo, dest, base = sys.argv[1:]
for f in ["datasets/distilled/reasoning_v2.jsonl", "datasets/distilled/persona.jsonl", "datasets/tool_use/sft_train.jsonl",
          "datasets/desserts/sft_train.jsonl", "datasets/generated/creator_convs.jsonl",
          "datasets/generated/r6_train.jsonl", "datasets/generated/r6_val.jsonl"]:
    hf_hub_download(repo, f, revision=os.environ["HF_REVISION"], local_dir=dest)
# chat_sft starts from base_checkpoints, eval reads chatsft_checkpoints: same r6 files, two places
r6 = "chatsft_checkpoints/d24-sft-r6"
for f in [f"{r6}/model_000754.pt", f"{r6}/meta_000754.json", "tokenizer/tokenizer.pkl", "tokenizer/token_bytes.pt"]:
    if f.endswith(".pt") and f.startswith(r6) and os.getenv("SKIP_WEIGHTS") == "1":
        continue
    target = os.path.join(base, f)
    if not os.path.exists(target):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(hf_hub_download(repo, f, revision=os.environ["HF_REVISION"]), target)
if os.getenv("SKIP_WEIGHTS") == "1":
    sys.exit(0)
init = os.path.join(base, "base_checkpoints/d24-sft-r7-init")
os.makedirs(init, exist_ok=True)
for name in ("model_000754.pt", "meta_000754.json"):
    if not os.path.exists(os.path.join(init, name)):
        os.link(os.path.join(base, r6, name), os.path.join(init, name))
PYEOF
    # r6_train is collapsed to unique rows: it brings the identity set and the ~5k broad-chat sample
    $PY -m scripts.mix_r7_data \
        --source "$WORK/joint_train.jsonl:6" \
        --source "$WORK/agent_train.jsonl:4" \
        --source "$WORK/long_train.jsonl:2" \
        --source "$DATASETS/distilled/reasoning_v2.jsonl:2" \
        --source "$DATASETS/tool_use/sft_train.jsonl:2" \
        --source "$DATASETS/generated/creator_convs.jsonl:20" \
        --source "$DATASETS/distilled/persona.jsonl:3" \
        --source "$DATASETS/desserts/sft_train.jsonl:2" \
        --source "$DATASETS/generated/r6_train.jsonl:1" \
        --val-source "$WORK/joint_val.jsonl" \
        --val-source "$WORK/agent_val.jsonl" \
        --val-source "$DATASETS/generated/r6_val.jsonl" \
        --train-out "$WORK/r7_joint_train.jsonl" --val-out "$WORK/r7_joint_val.jsonl"
}

train() {
    # The built-in SmolTalk, spelling, MMLU and GSM8K rows (~740K) are off: they would bury the r7 rows.
    # Step 0 prints r6's score on the same validation set, already with the new attention windows.
    # shellcheck disable=SC2086
    run scripts.chat_sft \
        --run=dummy --model-tag=d24-sft-r7-init --model-step=$R6_STEP --output-tag=d24-sft-r7 --tool-markers=special \
        --load-optimizer=0 --max-seq-len="$SEQ_LEN" --device-batch-size=$((16384 / SEQ_LEN)) --total-batch-size=131072 \
        --init-lr-frac=0.2 --warmdown-ratio=0.5 \
        --eval-every=25 --eval-tokens=2097152 --chatcore-every=-1 \
        --smoltalk-rows=0 --spelling-epochs=0 --identity-epochs=0 --mmlu-epochs=0 --gsm8k-epochs=0 --builtin-val=0 \
        --extra-train-jsonl="$WORK/r7_joint_train.jsonl" --extra-val-jsonl="$WORK/r7_joint_val.jsonl" \
        ${EXTRA:-} 2>&1 | tee "$WORK/train.log"
}

evaluate() {
    local step
    step=$(ls "$NANOCHAT_BASE_DIR"/chatsft_checkpoints/d24-sft-r7/model_*.pt | sort | tail -1 | sed -E 's/.*model_0*([0-9]+)\.pt/\1/')
    for spec in "d24-sft-r6 $R6_STEP" "d24-sft-r7 $step"; do
        read -r tag s <<<"$spec"
        # The engine here has no query classifier: every tool call is the model's own choice
        TAG=$tag STEP=$s SOURCE=sft WITH_TOOLS=1 $PY -m scripts.eval_suite_v2 | tee "$WORK/probes_$tag.log"
        $PY -m scripts.eval_agent --tag "$tag" --step "$s" --tasks "$WORK/agent_eval.jsonl" | tee "$WORK/agent_$tag.log"
        run scripts.chat_eval -i sft -g "$tag" -s "$s" -a "ARC-Easy|ARC-Challenge|MMLU|GSM8K" -x "${MAX_PROBLEMS:-400}" | tee "$WORK/heldout_$tag.log"
        # Does it still use a fact from the first message as the chat grows?
        $PY -m scripts.context_recall_eval --tag "$tag" --step "$s" --lengths 2000 4000 8000 14000 --out "$WORK/recall_$tag.json"
    done
}

case "${1:-}" in
    data) data ;;
    preview) SKIP_WEIGHTS=1 data ;;
    train) train ;;
    eval) evaluate ;;
    *) echo "usage: $0 data|preview|train|eval" >&2; exit 2 ;;
esac
