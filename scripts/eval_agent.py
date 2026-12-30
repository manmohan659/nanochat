#!/usr/bin/env python3
"""
Score a checkpoint on tasks that need several tool steps, with exact answers.
Browsing tasks (gen_browse_steps.py --eval-out) also check which pages were opened and
whether the quotes in the answer are really on them.

Each task has its own simulated web search, so the right answer is known and no API key is
needed. The calculator is the real one. There is no query classifier: every call is the
model's own. Tasks come from gen_agent_steps.py --eval-out and are not in the training data.

  python -m scripts.eval_agent --tag d24-sft-r7 --step 100 --tasks agent_eval.jsonl
"""

from __future__ import annotations

import argparse
import collections
import json
import os

from scripts.eval_suite_v2 import _final_answer, _tool_calls, simulated_tools
from scripts.gen_agent_steps import score_answer
from scripts.gen_browse_steps import browser_for, score_browse


def task_tools(item: dict):
    if "pages" in item:
        return browser_for(item["pages"], item["question"].rsplit("\n\n", 1)[-1])
    return simulated_tools(item["search"], item["empty_searches"])


def score(item: dict, completion: str, finished: bool, tools=None) -> dict[str, bool]:
    if "pages" in item:
        found = score_browse(item, _final_answer(completion), tools.opened)
        return {**found, "answer": finished and found["answer"], "finished": finished}
    return {
        "answer": finished and score_answer(item, _final_answer(completion)),
        "tools": sorted(_tool_calls(completion)) == sorted(item["tools"]),
        "several steps": len(_tool_calls(completion)) >= 2,
        "finished": finished,
    }


def evaluate(items: list[dict], tokenizer, make_engine, max_tokens: int = 3072, show: int = 3) -> list[dict]:
    rows = []
    for i, item in enumerate(items):
        messages = [{"role": "user", "content": item["question"]}, {"role": "assistant", "content": ""}]
        prompt = tokenizer.render_for_completion({"messages": messages})
        tools = task_tools(item)
        results, _ = make_engine(tools).generate_batch(prompt, num_samples=1, max_tokens=max_tokens, temperature=0.0)
        completion = tokenizer.decode(results[0][len(prompt):])
        rows.append({"kind": item["kind"], **score(item, completion, len(results[0]) - len(prompt) < max_tokens, tools)})
        if i < show:
            print(f"[{item['kind']}] {item['question'].splitlines()[-1]}\n{completion}\n---")
    return rows


def main():
    from nanochat.checkpoint_manager import load_model
    from nanochat.common import autodetect_device_type, compute_cleanup, compute_init
    from nanochat.engine import Engine

    parser = argparse.ArgumentParser(description="Score multi-step tool use")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--step", type=int, required=True)
    parser.add_argument("--source", default="sft")
    parser.add_argument("--tasks", default="agent_eval.jsonl")
    parser.add_argument("--max-problems", type=int, default=None)
    args = parser.parse_args()

    with open(args.tasks, encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()][: args.max_problems]
    *_, device = compute_init(autodetect_device_type())
    model, tokenizer, _ = load_model(args.source, device, phase="eval", model_tag=args.tag, step=args.step)
    rows = evaluate(items, tokenizer, lambda tools: Engine(model, tokenizer, tools=tools))

    kinds = collections.defaultdict(list)
    for row in rows:
        kinds[row["kind"]].append(row)
    for kind, group in [*sorted(kinds.items()), *([("all", rows)] if rows else [])]:
        print(f"{kind}: " + ", ".join(f"{name} {sum(r[name] for r in group)}/{len(group)}" for name in group[0] if name != "kind"))
    if path := os.getenv("R7_METRICS"):
        with open(path, "w") as f:
            json.dump({"passed": sum(r["answer"] for r in rows), "total": len(rows),
                       "agent_tools": sum(r.get("tools", r.get("right pages")) for r in rows),
                       "agent_joint": sum(all(v for k, v in r.items() if k not in ("kind", "several steps")) for r in rows)}, f)
    compute_cleanup()


if __name__ == "__main__":
    main()
