"""
Before/after evaluation for RL on verifiable tasks (tasks/verifiable.py).

Greedy decoding on the GSM8K test set and on the held-out generated tasks. GSM8K is
reported twice: `correct` takes the final number however it is worded, `strict` needs the
"#### 45" format that tasks/gsm8k.py and chat_eval use. If only `strict` rises, the model
learned the format and not better reasoning.

torchrun --standalone --nproc_per_node=8 -m scripts.rl_eval -- --source=sft --model-tag=d24-sft-r6 --model-step=754 --out=before.json
torchrun --standalone --nproc_per_node=8 -m scripts.rl_eval -- --source=rl --model-tag=d24-rl-r1 --out=after.json
python -m scripts.rl_eval --compare before.json after.json
"""

import argparse
import json
import math

import torch
import torch.distributed as dist

from nanochat.common import autodetect_device_type, compute_cleanup, compute_init, get_dist_info, print0
from nanochat.engine import Engine
from tasks.verifiable import VerifiableGSM8K, VerifiableTask, build_offline_registry, make_rows, parse_rollout, score


def grade(tokenizer, spec, generated, masks, max_new_tokens):
    # generate_batch leaves out the end token, so a full-length reply is one that never ended
    return score(spec, parse_rollout(tokenizer, generated, masks, truncated=len(generated) >= max_new_tokens))


def evaluate(model, tokenizer, task, max_examples=-1, max_new_tokens=512):
    """Greedy eval, spread over all ranks. Returns one record per example, sorted by id, on every rank."""
    ddp, rank, _, world_size = get_dist_info()
    engine = Engine(model, tokenizer, tools=build_offline_registry(getattr(task, "docs", [])))
    n = len(task) if max_examples < 0 else min(max_examples, len(task))
    records = []
    for idx in range(rank, n, world_size):
        conversation = task[idx]
        spec = conversation["spec"]
        prompt = tokenizer.render_for_completion(conversation)
        sequences, masks = engine.generate_batch(prompt, num_samples=1, max_tokens=max_new_tokens, temperature=0.0)
        generated = sequences[0][len(prompt):]
        record = {"id": spec["id"], "family": spec["family"], **grade(tokenizer, spec, generated, masks[0][len(prompt):], max_new_tokens)}
        if spec["family"] == "gsm8k":
            record["strict"] = bool(task.gsm8k.evaluate(conversation, tokenizer.decode(generated)))
        records.append(record)
    if ddp:
        gathered = [None] * world_size
        dist.all_gather_object(gathered, records)
        records = [r for part in gathered for r in part]
    return sorted(records, key=lambda r: r["id"])


def mean(records, key):
    return sum(float(r[key]) for r in records) / max(len(records), 1)


def summarize(records):
    out = {"n": len(records), "correct": mean(records, "correct"), "reward": mean(records, "reward"), "tool_quality": mean(records, "tool_quality"),
           "problems": sum(r["problem"] is not None for r in records) / max(len(records), 1)}
    if records and "strict" in records[0]:
        out["strict"] = mean(records, "strict")
    return out


def compare(before, after, key):
    """Paired change on the same examples, with a two-sided exact sign test on those that flipped."""
    a, b = {r["id"]: r for r in before}, {r["id"]: r for r in after}
    if a.keys() != b.keys():
        raise ValueError("The two files cover different examples, so they cannot be compared")
    gained = sum(bool(b[i][key]) and not a[i][key] for i in a)
    lost = sum(bool(a[i][key]) and not b[i][key] for i in a)
    flips = gained + lost
    tail = sum(math.comb(flips, k) for k in range(min(gained, lost) + 1)) / 2**flips
    return {"before": mean(before, key), "after": mean(after, key), "gained": gained, "lost": lost, "p_value": min(1.0, 2 * tail)}


def main():
    parser = argparse.ArgumentParser(description="Before/after eval for RL on verifiable tasks")
    parser.add_argument("--compare", nargs=2, metavar=("BEFORE", "AFTER"), help="compare two result files and exit")
    parser.add_argument("--source", choices=["sft", "rl"], default="sft")
    parser.add_argument("--model-tag", type=str, default=None)
    parser.add_argument("--model-step", type=int, default=None)
    parser.add_argument("--device-type", type=str, default="", help="cuda|cpu|mps (empty = autodetect)")
    parser.add_argument("--gsm8k-examples", type=int, default=-1, help="GSM8K test problems (-1 = all 1319, 0 = skip)")
    parser.add_argument("--heldout-examples", type=int, default=400)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--out", type=str, default="rl_eval.json")
    args = parser.parse_args()

    if args.compare:
        before, after = (json.load(open(path, encoding="utf-8")) for path in args.compare)
        if before["max_new_tokens"] != after["max_new_tokens"]:
            raise ValueError("The two files used different --max-new-tokens")
        for name in before["records"]:
            for key in ["correct", "strict"] if name == "gsm8k" else ["correct"]:
                c = compare(before["records"][name], after["records"][name], key)
                print(f"{name:8s} {key:8s} {c['before']:.4f} -> {c['after']:.4f} | gained {c['gained']}, lost {c['lost']}, p={c['p_value']:.4f}")
            print(f"{name:8s} tool quality {mean(before['records'][name], 'tool_quality'):.4f} -> {mean(after['records'][name], 'tool_quality'):.4f}")
        return

    from nanochat.checkpoint_manager import load_model
    device_type = args.device_type or autodetect_device_type()
    _, rank, _, _, device = compute_init(device_type)
    model, tokenizer, _ = load_model(args.source, device, phase="eval", model_tag=args.model_tag, step=args.model_step)
    tasks = {"heldout": VerifiableTask(make_rows("heldout", args.heldout_examples))}
    if args.gsm8k_examples != 0:
        from tasks.gsm8k import GSM8K
        tasks["gsm8k"] = VerifiableGSM8K(GSM8K(subset="main", split="test"))
    records = {
        name: evaluate(model, tokenizer, task, args.gsm8k_examples if name == "gsm8k" else -1, args.max_new_tokens)
        for name, task in tasks.items()
    }
    for name, rows in records.items():
        print0(f"{name}: {summarize(rows)}")
        for family in sorted({r["family"] for r in rows}) if name == "heldout" else []:
            print0(f"  {family}: {summarize([r for r in rows if r['family'] == family])}")
    if rank == 0:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"source": args.source, "model_tag": args.model_tag, "model_step": args.model_step, "max_new_tokens": args.max_new_tokens, "records": records}, f)
        print0(f"Wrote {args.out}")
    compute_cleanup()


if __name__ == "__main__":
    main()
