"""
Does a checkpoint still use a fact from the first message of a long chat?

Runs the same measurement as modal/eval_context.py, on any machine that has the
checkpoint. The windows of the sliding-window layers follow the checkpoint's
sequence_len, unless --window sets another size.

python -m scripts.context_recall_eval --tag d24-sft-r6 --step 754 --lengths 2000 4000 8000 14000
"""
import argparse
import json
import os
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modal"))

from _load import load_model
from _recall import measure
from _tokenizer import get_tokenizer


def main():
    base = os.environ.get("NANOCHAT_BASE_DIR", os.path.expanduser("~/.cache/nanochat"))
    parser = argparse.ArgumentParser(description="Recall of the first message, by context length")
    parser.add_argument("--tag", required=True, help="checkpoint folder name, e.g. d24-sft-r6")
    parser.add_argument("--step", type=int, required=True)
    parser.add_argument("--checkpoints-dir", default=os.path.join(base, "chatsft_checkpoints"))
    parser.add_argument("--tokenizer-dir", default=os.path.join(base, "tokenizer"))
    parser.add_argument("--lengths", type=int, nargs="+", default=[2000, 4000, 8000, 14000])
    parser.add_argument("--window", type=int, default=None, help="override the short window size")
    parser.add_argument("--out", default=None, help="also write the results, with missed replies, as JSON")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model, config = load_model(os.path.join(args.checkpoints_dir, args.tag), device, step=args.step)
    if args.window is not None:
        model.window_sizes = [(w if w < 0 else args.window, r) for w, r in model.window_sizes]
    windows = sorted({w for w, _ in model.window_sizes if w >= 0})
    print(f"{args.tag} step {args.step} | sequence_len {config.sequence_len} | short windows {windows}")

    rows = measure(model, get_tokenizer(args.tokenizer_dir), args.lengths)
    for row in rows:
        print(f"{row['length']:>6} tokens: {row['correct']}/{row['total']}")
    if args.out:
        with open(args.out, "w") as f:
            json.dump({"tag": args.tag, "step": args.step, "sequence_len": config.sequence_len,
                       "windows": windows, "results": rows}, f, indent=2)


if __name__ == "__main__":
    main()
