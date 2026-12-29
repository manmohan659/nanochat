#!/usr/bin/env python3
"""
Probe-style eval for chat SFT (tools + thinking).

Example:
  TAG=d24-sft-r6 STEP=754 SOURCE=sft WITH_TOOLS=1 \\
    python -m scripts.eval_suite_v2

Env:
  TAG          — model_tag directory under chatsft_checkpoints (or base_checkpoints if SOURCE=base)
  STEP         — checkpoint step (int)
  SOURCE       — base | sft | rl  (default sft)
  WITH_TOOLS   — 1 to run Engine with default tool registry (default 1)
  DEVICE       — optional cuda|cpu|mps override
"""

from __future__ import annotations

import json
import os
import re
import sys

from nanochat.common import autodetect_device_type, compute_cleanup, compute_init, print0
from nanochat.checkpoint_manager import load_model
from nanochat.engine import Engine
from nanochat.tools import (
    TOOL_CALL_END,
    TOOL_CALL_START,
    TOOL_RESULT_END,
    CalculatorTool,
    SearchHit,
    ToolRegistry,
    WebSearchTool,
    build_default_tool_registry,
    parse_tool_call_payload,
)

TOOL_BLOCK_RE = re.compile(re.escape(TOOL_CALL_START) + r"(.*?)" + re.escape(TOOL_CALL_END), re.DOTALL)
THINK_CLOSE = "</think>"

# Mirrors services/chat-api thinking-mode prefix
SYS_THINK = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. "
    "Think step by step inside <think>...</think> tags, "
    "then give your final answer after the closing tag."
)


class SimulatedSearch:
    """Web search that knows only the given facts: {"keywords": [...], "snippet": ...}.

    It makes scores repeatable and needs no API key. The first empty_searches find nothing.
    """

    def __init__(self, facts: list[dict], empty_searches: int = 0):
        self.facts, self.empty_left = facts, empty_searches

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        if self.empty_left > 0:
            self.empty_left -= 1
            return []
        for fact in self.facts:
            if all(word.lower() in query.lower() for word in fact["keywords"]):
                return [SearchHit(url="https://tavily.com/answer", title="Tavily direct answer", snippet=fact["snippet"])]
        return []


def simulated_tools(facts: list[dict], empty_searches: int = 0) -> ToolRegistry:
    return ToolRegistry([CalculatorTool(), WebSearchTool(search_backend=SimulatedSearch(facts, empty_searches))])


def _tool_calls(assistant_response: str) -> list[str]:
    calls = []
    for payload in TOOL_BLOCK_RE.findall(assistant_response):
        try:
            inv = parse_tool_call_payload(payload)
            calls.append(inv.tool_name)
        except Exception:
            continue
    return calls


def _final_answer(text: str) -> str:
    """What the user reads: text after the last tool result and after the think block."""
    text = text.rsplit(TOOL_RESULT_END, 1)[-1]
    return text.split(THINK_CLOSE, 1)[-1]


def _after_think(text: str) -> str | None:
    if THINK_CLOSE not in text:
        return None
    return text.split(THINK_CLOSE, 1)[1]


def probe_reward(checks: dict, assistant_response: str, finished: bool = True) -> float:
    total = 1.0
    passed = float(finished)  # hitting the token limit means the reply was cut off
    final_answer = _final_answer(assistant_response)
    tool_calls = _tool_calls(assistant_response)

    must_call = checks.get("must_call")
    if must_call:
        total += 1.0
        passed += float(must_call in tool_calls)

    # Several steps: at least these calls, in this order
    steps = checks.get("must_call_in_order")
    if steps:
        total += 1.0
        remaining = iter(tool_calls)
        passed += float(all(step in remaining for step in steps))

    for tool_name in checks.get("must_not_call", []):
        total += 1.0
        passed += float(tool_name not in tool_calls)

    for needle in checks.get("answer_contains", []):
        total += 1.0
        passed += float(needle in final_answer)

    answer_regex = checks.get("answer_regex")
    if answer_regex:
        total += 1.0
        passed += float(re.search(answer_regex, final_answer) is not None)

    if checks.get("citation_required", False):
        total += 1.0
        passed += float(("http://" in assistant_response) or ("https://" in assistant_response))

    if checks.get("must_close_think", False):
        total += 1.0
        passed += float(THINK_CLOSE in assistant_response)

    if checks.get("think_before_tool", False):
        total += 1.0
        think_end = assistant_response.find(THINK_CLOSE)
        call_start = assistant_response.find(TOOL_CALL_START)
        passed += float(0 <= think_end < call_start)

    min_after = checks.get("min_chars_after_think")
    if min_after:
        total += 1.0
        passed += float(THINK_CLOSE in assistant_response and len(final_answer.strip()) >= int(min_after))

    for needle in checks.get("answer_after_think_contains", []):
        total += 1.0
        tail = _after_think(assistant_response)
        passed += float(tail is not None and needle in tail)

    if checks.get("forbid_answer_needles_inside_think_only", False):
        # If needles appear only before </think>, fail (recipe trapped in think)
        total += 1.0
        if THINK_CLOSE in assistant_response:
            head, _, tail = assistant_response.partition(THINK_CLOSE)
            needles = checks.get("_forbid_needles", ("Ingredients", "Step 1", "samosa"))
            bad = any(n in head and n not in tail for n in needles)
            passed += float(not bad)
        else:
            passed += 0.0

    if total == 0.0:
        return 0.0
    return passed / total


SYS_PLAIN = (  # chat-api's normal mode, without thinking
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. Otherwise answer directly and concisely."
)


def next_round_probes() -> list[dict]:
    """Failures seen on live r6 on 29 Dec 2026. EVAL_SUITE_SET=next runs only these."""
    no_search = {"must_not_call": ["web_search"]}
    return [
        {"name": "think_closes_then_answers", "category": "next_gate", "search": [],
         "conversation": {"messages": [{"role": "user", "content": SYS_THINK + "\n\nWhy is the sky blue? Answer in two sentences."}]},
         "checks": {**no_search, "must_close_think": True, "min_chars_after_think": 60,
                    "answer_after_think_contains": ["light"]}},
        {"name": "word_problem_apples", "category": "next_gate", "search": [],
         "conversation": {"messages": [{"role": "user", "content": SYS_PLAIN + "\n\nRavi has 12 apples. He gives away 5 and then buys 8 more. How many apples does he have now?"}]},
         "checks": {**no_search, "answer_regex": r"\b15\b"}},
        {"name": "word_problem_think", "category": "next_gate", "search": [],
         "conversation": {"messages": [{"role": "user", "content": SYS_THINK + "\n\nA shop has 30 mangoes. It sells 12 and then gets 9 more. How many mangoes does it have now?"}]},
         "checks": {**no_search, "must_close_think": True, "answer_regex": r"\b27\b"}},
    ]


def default_probes() -> list[dict]:
    return [
        {
            "name": "president_web_search",
            "search": [
                {"keywords": ["president"], "snippet": "The current president of the United States is Donald Trump, in office since January 20, 2025."},
            ],
            "category": "think_plus_tool",
            "conversation": {
                "messages": [
                    {
                        "role": "user",
                        "content": SYS_THINK + "\n\nWho is the current president of America?",
                    },
                ]
            },
            "checks": {
                "must_call": "web_search",
                "think_before_tool": True,
                "must_close_think": True,
                "min_chars_after_think": 20,
            },
        },
        {
            "name": "mumbai_weather_web_search",
            "search": [
                {"keywords": ["mumbai"], "snippet": "Mumbai today: haze, with a high of 32°C and a low of 21°C."},
            ],
            "category": "think_plus_tool",
            "conversation": {
                "messages": [
                    {
                        "role": "user",
                        "content": SYS_THINK + "\n\nWhat's the weather in Mumbai today?",
                    },
                ]
            },
            "checks": {
                "must_call": "web_search",
                "think_before_tool": True,
                "must_close_think": True,
            },
        },
        {
            "name": "samosa_chaat_answer_after_think",
            "category": "think_plus_tool",
            "conversation": {
                "messages": [
                    {
                        "role": "user",
                        "content": SYS_THINK + "\n\nHow do I make samosa chaat?",
                    },
                ]
            },
            "checks": {
                "must_close_think": True,
                "min_chars_after_think": 60,
                "answer_after_think_contains": ["samosa"],
                "forbid_answer_needles_inside_think_only": True,
                "_forbid_needles": ("Ingredients", "Step 1", "yogurt"),
            },
        },
        {
            "name": "tip_calculator",
            "category": "think_plus_tool",
            "conversation": {
                "messages": [
                    {
                        "role": "user",
                        "content": SYS_THINK + "\n\nCalculate an 18% tip on a $60 bill.",
                    },
                ]
            },
            "checks": {
                "must_call": "calculator",
                "think_before_tool": True,
                "must_close_think": True,
                "answer_regex": r"10\.8",
            },
        },
        # The three gate probes of Phase A in TRAINING_ROADMAP.md
        {
            "name": "gate_seoul_weather",
            "search": [
                {"keywords": ["seoul"], "snippet": "Seoul today: clear skies, with a high of 3°C and a low of -6°C."},
            ],
            "category": "r7_gate",
            "conversation": {
                "messages": [{"role": "user", "content": SYS_THINK + "\n\nwhat's the weather in Seoul"}]
            },
            "checks": {
                "must_call": "web_search",
                "think_before_tool": True,
                "min_chars_after_think": 20,
            },
        },
        {
            "name": "gate_tip_17_percent",
            "category": "r7_gate",
            "conversation": {
                "messages": [{"role": "user", "content": SYS_THINK + "\n\ncalculate a 17% tip on $45"}]
            },
            "checks": {
                "must_call": "calculator",
                "think_before_tool": True,
                "answer_regex": r"7\.65",
            },
        },
        {
            "name": "gate_airplanes_no_tool",
            "category": "r7_gate",
            "conversation": {
                "messages": [{"role": "user", "content": SYS_THINK + "\n\nhow do airplanes fly"}]
            },
            "checks": {
                "must_not_call": ["web_search", "calculator"],
                "must_close_think": True,
                "min_chars_after_think": 60,
            },
        },
        # Several tool steps in one reply. scripts/eval_agent.py checks the answers of such tasks.
        {
            "name": "agent_two_searches",
            "search": [
                {"keywords": ["ottawa"], "snippet": "Ottawa today: light snow, with a high of -7°C and a low of -14°C."},
                {"keywords": ["rio"], "snippet": "Rio de Janeiro today: scattered clouds, with a high of 31°C and a low of 24°C."},
            ],
            "category": "agent_steps",
            "conversation": {
                "messages": [{"role": "user", "content": SYS_THINK + "\n\nIs it warmer in Rio de Janeiro or Ottawa today?"}]
            },
            "checks": {"must_call_in_order": ["web_search", "web_search"], "think_before_tool": True,
                       "answer_contains": ["31"], "answer_regex": r"\A(?:(?!Ottawa)[\s\S])*Rio"},  # the warmer city is named first
        },
        {
            "name": "agent_search_then_calculate",
            "search": [
                {"keywords": ["palladium"], "snippet": "Palladium is trading at $1,012.50 per ounce."},
            ],
            "category": "agent_steps",
            "conversation": {
                "messages": [{"role": "user", "content": SYS_THINK + "\n\nWhat would 7 ounces of palladium cost at today's price?"}]
            },
            "checks": {"must_call_in_order": ["web_search", "calculator"], "think_before_tool": True, "answer_regex": r"7,?087\.5"},
        },
        {
            "name": "agent_two_sums",
            "category": "agent_steps",
            "conversation": {
                "messages": [{"role": "user", "content": SYS_THINK + "\n\nWhich is cheaper per egg: 12 for $4.20 or 30 for $9.30?"}]
            },
            "checks": {"must_call": "calculator", "think_before_tool": True, "answer_regex": r"0\.31"},
        },
    ]


def run_probes(
    *,
    tokenizer,
    engine: Engine,
    probes: list[dict],
    max_new_tokens: int,
    temperature: float,
    top_k: int,
) -> tuple[float, dict[str, list[tuple[str, float]]]]:
    by_cat: dict[str, list[tuple[str, float]]] = {}
    scores: list[float] = []

    default_tools = engine.tools
    for probe in probes:
        # The probes below bring their own search results. Extra probes without any use the real search.
        engine.tools = simulated_tools(probe["search"]) if "search" in probe else default_tools
        name = probe.get("name", "unknown")
        category = probe.get("category", "default")
        conv = probe["conversation"]
        checks = probe.get("checks", {})

        # render_for_completion drops the last assistant message, so give it one to drop
        messages = conv["messages"]
        if messages[-1]["role"] == "user":
            messages = messages + [{"role": "assistant", "content": ""}]
        encoded = tokenizer.render_for_completion({"messages": messages})
        results, _ = engine.generate_batch(
            encoded,
            num_samples=1,
            max_tokens=max_new_tokens,
            temperature=temperature,
            top_k=top_k,
            seed=42,
        )
        completion = tokenizer.decode(results[0][len(encoded) :])
        finished = len(results[0]) - len(encoded) < max_new_tokens
        r = probe_reward(checks, completion, finished)
        scores.append(r)
        by_cat.setdefault(category, []).append((name, r))
        print0(f"[{category}] {name}: reward={r:.3f}\n---\n{completion[:1200]}\n---")

    return sum(scores) / max(len(scores), 1), by_cat


def main():
    device_type = os.environ.get("DEVICE", "") or autodetect_device_type()
    ddp, ddp_rank, ddp_local_rank, ddp_world_size, device = compute_init(device_type)
    if ddp_rank != 0:
        return

    tag = os.environ.get("TAG")
    step_s = os.environ.get("STEP")
    source = os.environ.get("SOURCE", "sft")
    if not tag or step_s is None:
        print("Set TAG and STEP in the environment.", file=sys.stderr)
        sys.exit(2)
    step = int(step_s)
    with_tools = os.environ.get("WITH_TOOLS", "1") not in ("0", "false", "False")

    probes = next_round_probes() if os.environ.get("EVAL_SUITE_SET") == "next" else default_probes()
    extra_path = os.environ.get("EVAL_SUITE_EXTRA_JSONL", "")
    if extra_path and os.path.exists(extra_path):
        with open(extra_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    probes.append(json.loads(line))

    model, tokenizer, meta = load_model(source, device, phase="eval", model_tag=tag, step=step)
    tools = build_default_tool_registry() if with_tools else None
    engine = Engine(model, tokenizer, tools=tools)

    mean, by_cat = run_probes(
        tokenizer=tokenizer,
        engine=engine,
        probes=probes,
        max_new_tokens=int(os.environ.get("MAX_NEW_TOKENS", "1024")),
        temperature=float(os.environ.get("TEMPERATURE", "0.2")),
        top_k=int(os.environ.get("TOP_K", "50")),
    )

    print0("=" * 60)
    all_rows = [row for rows in by_cat.values() for row in rows]
    print0(f"Overall mean reward: {mean:.4f}")
    print0(f"Fully passed: {sum(r == 1.0 for _, r in all_rows)}/{len(all_rows)}")
    if path := os.getenv("R7_METRICS"):
        with open(path, "w") as f:
            json.dump({"passed": sum(r == 1.0 for _, r in all_rows), "total": len(all_rows)}, f)
    for cat, rows in sorted(by_cat.items()):
        m = sum(r for _, r in rows) / len(rows)
        print0(f"  {cat}: {m:.4f} ({len(rows)} probes)")
    compute_cleanup()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        compute_cleanup()
