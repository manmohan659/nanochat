#!/usr/bin/env python3
"""
Score a checkpoint on tasks that need several tool steps, with exact answers.

Each task has its own simulated web search, so the right answer is known and no API key is
needed. The calculator is the real one. There is no query classifier: every call is the
model's own. Tasks come from gen_agent_steps.py --eval-out and are not in the training data.

  python -m scripts.eval_agent --tag d24-sft-r7 --step 100 --tasks agent_eval.jsonl
"""

from __future__ import annotations

import argparse
import collections
import json

from nanochat.tools import CalculatorTool, SearchHit, ToolRegistry, WebSearchTool
from scripts.eval_suite_v2 import _final_answer, _tool_calls
from scripts.gen_agent_steps import score_answer


class TaskSearch:
    """Web search that knows only the facts of one task."""

    def __init__(self, item: dict):
        self.item = item
        self.empty_left = item["empty_searches"]

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        if self.empty_left > 0:
            self.empty_left -= 1
            return []
        for fact in self.item["search"]:
            if all(word.lower() in query.lower() for word in fact["keywords"]):
                return [SearchHit(url="https://tavily.com/answer", title="Tavily direct answer", snippet=fact["snippet"])]
        return []


def task_tools(item: dict) -> ToolRegistry:
    return ToolRegistry([CalculatorTool(), WebSearchTool(search_backend=TaskSearch(item))])


def score(item: dict, completion: str, finished: bool) -> dict[str, bool]:
    return {
        "answer": finished and score_answer(item, _final_answer(completion)),
        "tools": sorted(_tool_calls(completion)) == sorted(item["tools"]),
        "several steps": len(_tool_calls(completion)) >= 2,
        "finished": finished,
    }


def evaluate(items: list[dict], tokenizer, make_engine, max_tokens: int = 1536, show: int = 3) -> list[dict]:
    rows = []
    for i, item in enumerate(items):
        messages = [{"role": "user", "content": item["question"]}, {"role": "assistant", "content": ""}]
        prompt = tokenizer.render_for_completion({"messages": messages})
        results, _ = make_engine(task_tools(item)).generate_batch(prompt, num_samples=1, max_tokens=max_tokens, temperature=0.0)
        completion = tokenizer.decode(results[0][len(prompt):])
        rows.append({"kind": item["kind"], **score(item, completion, len(results[0]) - len(prompt) < max_tokens)})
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
    for kind, group in [*sorted(kinds.items()), ("all", rows)]:
        print(f"{kind}: " + ", ".join(f"{name} {sum(r[name] for r in group)}/{len(group)}" for name in ("answer", "tools", "several steps", "finished")))
    compute_cleanup()


if __name__ == "__main__":
    main()
