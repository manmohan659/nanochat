#!/usr/bin/env python3
"""
Generate SFT data that teaches several tool steps in one reply.

  lookup_calc   web_search -> calculator -> answer
  compare       web_search -> web_search -> answer
  difference    web_search -> web_search -> calculator -> answer
  retry         web_search (no results) -> web_search with other words -> answer, or say it was not found
  options       calculator -> calculator -> answer (which offer is cheaper)

Same row format as gen_joint_think_tool.py: one <think> block with the plan, then the calls.
A third of the rows use the prompt of the normal chat mode, which has no <think> block.
Calculator values come from the real tool. SEARCH RESULTS ARE INVENTED: never use them as facts.

The eval file has the same tasks in wordings, cities and companies that training never sees,
plus what the simulated search returns and what the answer must say. scripts/eval_agent.py runs it.

  python -m scripts.gen_agent_steps --train-out agent_train.jsonl --val-out agent_val.jsonl --eval-out agent_eval.jsonl
"""

from __future__ import annotations

import argparse
import json
import random

from nanochat.tools import CalculatorTool
from scripts.gen_joint_think_tool import CITIES, COMPANIES, HELD_OUT, SYS_JOINT, normalize_question, write_jsonl

# Keep in sync with services/chat-api/src/routes/messages.py _SYS_DEFAULT
SYS_DEFAULT = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. Otherwise answer directly and concisely."
)
EVAL_CITIES, TRAIN_CITIES = CITIES[::6], [c for i, c in enumerate(CITIES) if i % 6]
EVAL_COMPANIES, TRAIN_COMPANIES = COMPANIES[::6], [c for i, c in enumerate(COMPANIES) if i % 6]
GOODS = [("gold", "ounce", 1800, 4500), ("silver", "ounce", 20, 60), ("copper", "pound", 3, 6), ("crude oil", "barrel", 50, 110),
         ("coffee", "pound", 1, 5), ("wheat", "bushel", 4, 9), ("platinum", "ounce", 800, 1600), ("cocoa", "tonne", 3000, 9000)]
CURRENCIES = {"euros": (0.8, 0.99), "British pounds": (0.7, 0.85), "Indian rupees": (80, 95), "Japanese yen": (130, 160),
              "Canadian dollars": (1.3, 1.45), "Swiss francs": (0.8, 0.95), "Australian dollars": (1.4, 1.6), "Singapore dollars": (1.25, 1.4)}
EVAL_CURRENCIES = ("Swiss francs", "Singapore dollars")

_calculator = CalculatorTool()


def money(value: float) -> str:
    return f"${value:,.2f}"


def plain(value: float) -> str:
    return f"{value:,.2f}".rstrip("0").rstrip(".")


class Task:
    """One question, the steps that answer it, and how to check an answer."""

    def __init__(self, kind: str, question: str, plan: str):
        self.kind, self.question, self.plan = kind, question, plan
        self.parts: list[dict] = []
        self.search: list[dict] = []  # what the simulated search knows: {"keywords": [...], "snippet": ...}
        self.expect: list[str] = []   # each must be in the final answer
        self.order: list[str] = []    # the first must come before the second in the answer
        self.empty_searches = 0       # how many searches find nothing before the rest work
        self.tools: list[str] = []

    def web(self, query: str, snippet: str | None, keywords: list[str], say: str = "") -> None:
        """One search. No snippet means it finds nothing."""
        results = [{"url": "https://tavily.com/answer", "title": "Tavily direct answer", "snippet": snippet}] if snippet else []
        self._step("web_search", {"query": query, "top_k": 1}, say, {
            "output": {"query": query, "results": results},
            "metadata": {"search_backend": "TavilySearchBackend", "fetch_backend": None, "num_results": len(results)},
        })
        if not snippet:
            self.empty_searches += 1
        else:
            self.search.append({"keywords": keywords, "snippet": snippet})

    def calc(self, expression: str, say: str = "") -> float:
        result = _calculator.run({"expression": expression})
        assert result.success, (expression, result.error)
        self._step("calculator", {"expression": expression}, say, {"output": result.output})
        return result.output["value"]

    def _step(self, tool: str, arguments: dict, say: str, result: dict) -> None:
        if say:
            self.parts.append({"type": "text", "text": say + "\n"})
        self.parts += [
            {"type": "tool_call", "tool_name": tool, "arguments": arguments},
            {"type": "tool_result", "tool_name": tool, "success": True, **result},
        ]
        self.tools.append(tool)

    def answer(self, text: str, *expect: str, order: tuple[str, ...] = ()) -> "Task":
        self.parts.append({"type": "text", "text": text})
        self.expect, self.order = list(expect), list(order)
        assert score_answer(self.eval_item(), text), (text, expect, order)
        return self

    def row(self, think: bool) -> list[dict]:
        opening = [{"type": "text", "text": f"<think>\n{self.plan}\n</think>\n"}] if think else []
        return [
            {"role": "user", "content": f"{SYS_JOINT if think else SYS_DEFAULT}\n\n{self.question}"},
            {"role": "assistant", "content": opening + self.parts},
        ]

    def eval_item(self) -> dict:
        return {"kind": self.kind, "question": f"{SYS_JOINT}\n\n{self.question}", "search": self.search,
                "empty_searches": self.empty_searches, "expect": self.expect, "order": self.order, "tools": self.tools}


def score_answer(item: dict, answer: str) -> bool:
    """Whether a final answer is right: the exact figures, and the right winner named first."""
    if not item["expect"]:  # nothing could be found: a figure would be made up
        return bool(answer.strip()) and not any(ch.isdigit() for ch in answer)
    if not all(text in answer for text in item["expect"]):
        return False
    return not item["order"] or 0 <= answer.find(item["order"][0]) < (answer + item["order"][1]).find(item["order"][1])


def pick(rng: random.Random, wordings: list[str], held_out: bool) -> str:
    """The last wording is only for the eval file."""
    return wordings[-1] if held_out else rng.choice(wordings[:-1])


def lookup_calc(rng: random.Random, held_out: bool) -> Task:
    roll = rng.random()
    if roll < 0.4:
        name, unit, low, high = rng.choice(GOODS)
        price, n = round(rng.uniform(low, high), 2), rng.randint(2, 60)
        q = pick(rng, [f"How much would {n} {unit}s of {name} cost at today's price?", f"what do {n} {unit}s of {name} cost right now",
                       f"I want to buy {n} {unit}s of {name}. What will I pay at the current price?",
                       f"At the latest {name} price, what is a holding of {n} {unit}s worth?"], held_out)
        t = Task("lookup_calc", q, f"The price of {name} changes, so I need to look it up first. Then I multiply it by {n} with the calculator.")
        t.web(f"{name} price per {unit} today", f"{name.capitalize()} is trading at ${price:,.2f} per {unit}.", [name])
        total = t.calc(f"{price}*{n}", rng.choice([f"The price is ${price:,.2f} per {unit}. Now I'll multiply by {n}.", f"Now I have the price, so I can work out {n} {unit}s."]))
        return t.answer(f"{n} {unit}s of {name} cost about {money(total)}, at ${price:,.2f} per {unit}.", money(total))
    if roll < 0.75:
        name = rng.choice(EVAL_CURRENCIES if held_out else [c for c in CURRENCIES if c not in EVAL_CURRENCIES])
        rate, amount = round(rng.uniform(*CURRENCIES[name]), 3), rng.randint(3, 900) * 5
        q = pick(rng, [f"How many {name} do I get for {amount} US dollars today?", f"convert ${amount} to {name}", f"What is ${amount} in {name} at the current rate?",
                       f"I'm changing ${amount} into {name}. How much should I receive?"], held_out)
        t = Task("lookup_calc", q, f"Exchange rates move, so I need the current rate first. Then I multiply it by {amount}.")
        t.web(f"US dollar to {name} exchange rate today", f"1 US dollar = {rate} {name}.", [name.split()[-1].rstrip("s"), name.split()[0]])
        total = t.calc(f"{amount}*{rate}", rng.choice([f"The rate is {rate}. Now I'll convert the {amount} dollars.", "I have the rate, so now I can convert."]))
        return t.answer(f"${amount} is about {total:,.2f} {name}, at a rate of {rate}.", f"{total:,.2f}")
    company = rng.choice(EVAL_COMPANIES if held_out else TRAIN_COMPANIES)
    price, n = round(rng.uniform(15, 900), 2), rng.randint(2, 300)
    q = pick(rng, [f"I own {n} {company} shares. What are they worth now?", f"value of {n} shares of {company} today", f"How much would {n} shares of {company} cost me today?",
                   f"If I sold my {n} {company} shares today, how much money is that?"], held_out)
    t = Task("lookup_calc", q, f"I need the latest {company} share price, and then I multiply it by {n}.")
    t.web(f"{company} share price today", f"{company} shares last traded at ${price:,.2f}.", [company])
    total = t.calc(f"{price}*{n}", f"The latest price is ${price:,.2f}. Next, I'll multiply it by {n}.")
    return t.answer(f"{n} {company} shares are worth about {money(total)}, at ${price:,.2f} each.", money(total))


def _two_facts(rng, held_out):
    if rng.random() < 0.6:
        a, b = rng.sample(EVAL_CITIES if held_out else TRAIN_CITIES, 2)
        x, y = rng.sample(range(-4, 42), 2)
        return a, b, x, y, "weather today", lambda n, v: f"{n} today: a high of {v}°C.", lambda v: f"{v}°C"
    a, b = rng.sample(EVAL_COMPANIES if held_out else TRAIN_COMPANIES, 2)
    x, y = (v / 100 for v in rng.sample(range(1500, 90000), 2))
    return a, b, x, y, "share price today", lambda n, v: f"{n} shares last traded at ${v:,.2f}.", money


def compare(rng: random.Random, held_out: bool) -> Task:
    a, b, x, y, topic, fact, show = _two_facts(rng, held_out)
    weather = topic.startswith("weather")
    if weather:
        q = pick(rng, [f"Is it hotter in {a} or {b} today?", f"Which is warmer right now, {a} or {b}?", f"compare today's weather in {a} and {b}",
                       f"I can fly to {a} or {b} this afternoon. Which one is warmer?"], held_out)
    else:
        q = pick(rng, [f"Which stock costs more today, {a} or {b}?", f"compare the share prices of {a} and {b}", f"Is {a} or {b} trading at a higher price now?",
                       f"One share of {a} or one share of {b}: which is more expensive at the moment?"], held_out)
    t = Task("compare", q, f"I need today's figure for both {a} and {b}. That takes two searches, and then I can compare them.")
    t.web(f"{a} {topic}", fact(a, x), [a])
    t.web(f"{b} {topic}", fact(b, y), [b], rng.choice([f"Now {b}.", f"That covers {a}. Next, I'll look up {b}.", f"Next, I'll check {b}."]))
    (hi, hv), (lo, lv) = ((a, x), (b, y)) if x > y else ((b, y), (a, x))
    if weather:
        return t.answer(f"{hi} is warmer today, with a high of {show(hv)} against {show(lv)} in {lo}.", show(hv), order=(hi, lo))
    return t.answer(f"{hi} costs more, at {show(hv)} a share against {show(lv)} for {lo}.", show(hv), order=(hi, lo))


def difference(rng: random.Random, held_out: bool) -> Task:
    a, b, x, y, topic, fact, show = _two_facts(rng, held_out)
    weather = topic.startswith("weather")
    if weather:
        q = pick(rng, [f"How much hotter or colder is {a} than {b} today?", f"temperature difference between {a} and {b} today", f"By how many degrees do {a} and {b} differ today?",
                       f"What is the gap between today's highs in {a} and {b}?"], held_out)
    else:
        q = pick(rng, [f"What is the difference between the {a} and {b} share prices today?", f"How far apart are {a} and {b} shares right now, in dollars?",
                       f"price gap between one {a} share and one {b} share today", f"How many dollars separate the {a} and {b} stock prices?"], held_out)
    t = Task("difference", q, f"I need the current figure for {a} and for {b}, so I will search twice. Then I subtract with the calculator.")
    t.web(f"{a} {topic}", fact(a, x), [a])
    t.web(f"{b} {topic}", fact(b, y), [b], f"Next, I'll look up {b}.")
    hi, lo, hv, lv = (a, b, x, y) if x > y else (b, a, y, x)
    gap = t.calc(f"{hv}-{lv}" if lv >= 0 else f"{hv}-({lv})", "I have both figures, so now I'll subtract.")
    gap_text = f"{plain(gap)}°C" if weather else money(gap)
    return t.answer(f"{hi} is {gap_text} {'warmer' if weather else 'higher'} than {lo}: {show(hv)} against {show(lv)}.", gap_text, order=(hi, lo))


def retry(rng: random.Random, held_out: bool) -> Task:
    company = rng.choice(EVAL_COMPANIES if held_out else TRAIN_COMPANIES)
    topic, other, make = rng.choice([
        ("headcount", "number of employees", lambda: f"{rng.randint(20, 9000) * 100:,} employees"),
        ("annual revenue", "yearly sales results", lambda: f"${rng.randint(20, 6000) / 10} billion"),
        ("store count", "number of locations", lambda: f"{rng.randint(50, 30000):,} locations"),
        ("carbon footprint", "yearly emissions", lambda: f"{rng.randint(10, 900) / 10} million tonnes of emissions"),
        ("research budget", "R&D spending", lambda: f"${rng.randint(10, 900) / 10} billion of R&D spending"),
        ("dividend", "payout per share", lambda: f"${rng.randint(10, 900) / 100:.2f} per share"),
    ])
    q = pick(rng, [f"What is the latest {topic} of {company}?", f"{company} {topic} this year", f"Look up the current {topic} for {company}.",
                   f"Can you find out {company}'s most recent {topic}?"], held_out)
    t = Task("retry", q, f"This figure is updated over time, so I will search for it. If the first search finds nothing, I will try other words.")
    t.web(f"{company} latest {topic}", None, [])
    say = rng.choice(["That search found nothing. I'll try different words.", "No results. Let me rephrase the search."])
    if rng.random() < 0.3:
        t.web(f"{company} {other}", None, [], say)
        return t.answer(f"I searched twice and found no current {topic} for {company}, so I won't guess. {company}'s investor relations page is the best place to check.")
    value = make()
    t.web(f"{company} {other}", f"{company} reported {value} in its latest filing.", [company], say)
    return t.answer(f"{company} reported {value} in its latest filing.", value)


def options(rng: random.Random, held_out: bool) -> Task:
    if rng.random() < 0.5:
        p, n = rng.randint(5, 90) * 1000, rng.choice([24, 36, 48, 60])
        r1, r2 = (v / 4 for v in rng.sample(range(12, 60), 2))
        n2 = rng.choice([m for m in (24, 36, 48, 60, 72) if m != n])
        q = pick(rng, [f"Which has the lower monthly payment for a ${p:,} loan: {r1}% over {n} months or {r2}% over {n2} months?",
                       f"${p:,} loan. Bank A: {r1}% for {n} months. Bank B: {r2}% for {n2} months. Which monthly payment is smaller?",
                       f"I'm borrowing ${p:,} and want the smallest monthly bill. Should I take {r1}% for {n} months or {r2}% for {n2} months?"], held_out)
        t = Task("options", q, "I will work out the monthly payment of each loan with the calculator and compare the two results.")
        a, b = t.calc(f"emi({p},{r1},{n})"), t.calc(f"emi({p},{r2},{n2})", "Now the second loan.")
        names, unit = (f"{r1}% over {n} months", f"{r2}% over {n2} months"), " a month"
    else:
        (n1, p1), (n2, p2) = ((rng.randint(3, 60), rng.randint(200, 6000) / 100) for _ in range(2))
        q = pick(rng, [f"Which is the better deal per item: {n1} for ${p1:.2f} or {n2} for ${p2:.2f}?", f"{n1} pack at ${p1:.2f} vs {n2} pack at ${p2:.2f}, which is cheaper each",
                       f"The shop sells a box of {n1} for ${p1:.2f} and a box of {n2} for ${p2:.2f}. Which box gives me the lower unit price?"], held_out)
        t = Task("options", q, "I will divide each price by the number of items and compare the two unit prices.")
        a, b = t.calc(f"{p1}/{n1}"), t.calc(f"{p2}/{n2}", "Now the second one.")
        names, unit = (f"{n1} for ${p1:.2f}", f"{n2} for ${p2:.2f}"), " each"
    if money(a) == money(b) or names[0] == names[1]:
        return options(rng, held_out)
    best, other = (0, 1) if a < b else (1, 0)
    values = (money(a), money(b))
    return t.answer(f"{names[best]} is cheaper, at {values[best]}{unit} against {values[other]}{unit}.", values[best], order=(names[best], names[other]))


KINDS = [lookup_calc, compare, difference, retry, options]


def build(per_kind: int, seed: int, seen: set[str], held_out: bool = False) -> list[Task]:
    """per_kind tasks of each kind, with no question that is in seen. Adds to seen."""
    rng = random.Random(seed)
    tasks = []
    for kind in KINDS:
        found = tries = 0
        while found < per_kind:
            tries += 1
            if tries > per_kind * 200:
                raise SystemExit(f"Only {found} unique '{kind.__name__}' questions found, {per_kind} requested")
            task = kind(rng, held_out)
            key = normalize_question(task.question)
            if key not in seen and key not in HELD_OUT:
                seen.add(key)
                tasks.append(task)
                found += 1
    rng.shuffle(tasks)
    return tasks


def main():
    parser = argparse.ArgumentParser(description="Generate multi-step tool SFT JSONL")
    parser.add_argument("--train-out", default="agent_train.jsonl")
    parser.add_argument("--val-out", default="agent_val.jsonl")
    parser.add_argument("--eval-out", default="agent_eval.jsonl")
    parser.add_argument("--per-kind", type=int, default=400, help="training rows for each of the five kinds")
    parser.add_argument("--val-per-kind", type=int, default=20)
    parser.add_argument("--eval-per-kind", type=int, default=20)
    parser.add_argument("--seed", type=int, default=43)
    args = parser.parse_args()

    seen: set[str] = set()
    held = build(args.eval_per_kind, args.seed + 2, seen, held_out=True)
    val = build(args.val_per_kind, args.seed + 1, seen)
    train = build(args.per_kind, args.seed, seen)
    write_jsonl(args.train_out, [t.row(think=i % 3 != 0) for i, t in enumerate(train)])
    write_jsonl(args.val_out, [t.row(think=i % 3 != 0) for i, t in enumerate(val)])
    write_jsonl(args.eval_out, [t.eval_item() for t in held])
    print(f"Wrote {len(train)} train rows, {len(val)} val rows and {len(held)} eval tasks")


if __name__ == "__main__":
    main()
