"""
Write the generated RL tasks to JSONL, to read them or to pin them for a run.

python -m scripts.build_rl_tasks --split=train --n=3000 --out=rl_train.jsonl
python -m scripts.build_rl_tasks --split=heldout --n=400 --out=rl_heldout.jsonl
"""

import argparse
import json
from collections import Counter

from tasks.verifiable import make_rows

parser = argparse.ArgumentParser(description="Write generated RL tasks to JSONL")
parser.add_argument("--split", choices=["train", "heldout"], required=True)
parser.add_argument("--n", type=int, default=3000)
parser.add_argument("--seed", type=int, default=0)
parser.add_argument("--out", type=str, required=True)
args = parser.parse_args()

rows = make_rows(args.split, args.n, seed=args.seed)
with open(args.out, "w", encoding="utf-8") as f:
    for row in rows:
        f.write(json.dumps(row) + "\n")
print(f"Wrote {len(rows)} rows to {args.out}")
for family, count in sorted(Counter(row["spec"]["family"] for row in rows).items()):
    print(f"  {family}: {count}")
