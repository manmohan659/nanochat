#!/usr/bin/env python3
"""
Build SFT rows that teach browsing: search, open a page, follow what it says, then answer.

The questions, pages and answers are real: HotpotQA (Yang et al. 2018, CC BY-SA 4.0), whose
questions need facts from two Wikipedia pages. Only the short lines between steps are ours.
The rows run through the Browser class the server uses (modal/_browse.py), so what the model
reads in training has the same layout as in production.

  both      search -> open two of the results -> answer
  follow    search -> open a page -> search for what it mentions -> open that page -> answer
  links     the user sends two links -> open both -> answer
  missing   like follow, but the second page cannot be found -> say what is known and what is not

  python -m scripts.gen_browse_steps --train-out browse_train.jsonl --val-out browse_val.jsonl --eval-out browse_eval.jsonl

Train and val rows come from HotpotQA's train split, eval tasks from its validation split.
scripts/eval_agent.py runs the eval file. Rows made from CC BY-SA text keep that licence.
"""

from __future__ import annotations

import argparse
import collections
import math
import os
import random
import re
import sys
from urllib.parse import quote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modal"))
from _browse import Browser  # noqa: E402

from nanochat.tools import CalculatorTool, SearchHit, ToolRegistry, WebSearchTool
from scripts.gen_agent_steps import SYS_DEFAULT
from scripts.gen_joint_think_tool import SYS_JOINT, write_jsonl

KINDS = ("both", "follow", "links", "missing")
TOP_K = 4
_WORD_RE = re.compile(r"\w+")
_COMMON = set("the a an of in on at to and or is was were are be by for with from as that which who what when where how did does do it its his her their this than same both".split())


def words(text: str) -> list[str]:
    return [w for w in _WORD_RE.findall(text.lower()) if w not in _COMMON]


class SimulatedWeb:
    """Search and page reading over the pages of one task: {"url", "title", "text"}."""

    def __init__(self, pages: list[dict]):
        self.pages = pages
        self.vocab = [(set(words(p["title"])), set(words(p["text"]))) for p in pages]
        self.count = collections.Counter(w for title, text in self.vocab for w in title | text)

    def _score(self, query: str, i: int) -> float:
        title, text = self.vocab[i]
        weight = lambda w: math.log(1 + len(self.pages) / self.count[w])
        return sum(3 * weight(w) if w in title else weight(w) for w in set(words(query)) if w in title or w in text)

    def search(self, query: str, top_k: int) -> list[SearchHit]:
        ranked = sorted(((self._score(query, i), -i) for i in range(len(self.pages))), reverse=True)
        hits = [self.pages[-i] for score, i in ranked[:top_k] if score > 0]
        return [SearchHit(url=p["url"], title=p["title"], snippet=p["text"][:120].rsplit(" ", 1)[0] + " ...") for p in hits]

    def read(self, url: str, find: str) -> list[str]:
        return next(([p["text"][:800]] for p in self.pages if p["url"] == url), [])


def browser_for(pages: list[dict], question: str) -> Browser:
    web = SimulatedWeb(pages)
    registry = ToolRegistry([CalculatorTool(), WebSearchTool(search_backend=web)])
    return Browser(registry, web, user_text=question, question=question)


def address(title: str) -> str:
    return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="_,'-.!")


def spoken(title: str) -> str:
    """The title as a text would mention it: without "(film)" and the like."""
    return re.sub(r"\s*\([^)]*\)$", "", title)


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def contains(text: str, part: str) -> bool:
    return bool(normalize(part)) and f" {normalize(part)} " in f" {normalize(text)} "


class Unusable(ValueError):
    pass


def facts_of(record: dict) -> tuple[list[dict], list[tuple[str, str]]]:
    """The pages, and (title, sentence) of the two that hold the answer, the one to open first in front."""
    context, supporting = record["context"], record["supporting_facts"]
    sentences = dict(zip(context["title"], context["sentences"]))
    pages = [{"url": address(t), "title": t, "text": " ".join("".join(s).split())} for t, s in sentences.items()]
    needed: dict[str, list[str]] = {}
    for title, i in zip(supporting["title"], supporting["sent_id"]):
        if title not in sentences or not 0 <= i < len(sentences[title]):
            raise Unusable("supporting sentence is not in the pages")
        needed.setdefault(title, []).append(" ".join(sentences[title][i].split()))
    if len(needed) != 2:
        raise Unusable("does not need exactly two pages")
    text = {p["title"]: p["text"] for p in pages}
    if any(sentence not in text[t][:800] or not 20 <= len(sentence) <= 300 for t, found in needed.items() for sentence in found):
        raise Unusable("supporting sentence is cut off, very short or very long")
    facts = [(title, " ".join(found)) for title, found in needed.items()]
    if record["type"] == "bridge":
        holds = [contains(fact, record["answer"]) for _, fact in facts]
        if holds == [True, False]:
            facts.reverse()
        elif holds != [False, True]:
            raise Unusable("answer is not in exactly one page")
        if not contains(facts[0][1], spoken(facts[1][0])):
            raise Unusable("first page does not mention the second")
    elif normalize(record["answer"]) not in ("yes", "no") and not contains(" ".join(f for _, f in facts) + " ".join(t for t, _ in facts), record["answer"]):
        raise Unusable("answer is not in the pages")
    return pages, facts


PLANS = {
    "both": ["I should check this instead of guessing. I'll search, then open the pages that matter.",
             "The answer depends on facts from more than one page. I'll search first and read both.",
             "I'll look this up and compare what the pages say."],
    "links": ["The user sent two links. I'll read both before I answer.", "The answer should come from these two pages, so I'll open them."],
}
PLANS["follow"] = PLANS["missing"] = [
    "I need to find one thing first and then look up what it leads to. I'll start with a search.",
    "This takes more than one step. I'll search, read the best page and follow what it says.",
    "One page probably won't be enough. I'll search and see where it leads.",
]


def build_row(record: dict, kind: str, rng: random.Random, think: bool) -> tuple[list[dict], dict]:
    """A conversation, and the same task for the eval file."""
    pages, facts = facts_of(record)
    (first, fact_a), (second, fact_b) = facts
    question = " ".join(record["question"].split())
    answer = record["answer"].strip()
    if kind == "links":
        question = f"{question} Use {address(first)} and {address(second)}"
    if kind == "missing":
        pages = [p for p in pages if p["title"] != second]
        if any(contains(p["text"], answer) for p in pages):
            raise Unusable("another page has the answer too")
    browser, parts = browser_for(pages, question), []

    def step(say: str, tool: str, arguments: dict) -> dict:
        if say:
            parts.append({"type": "text", "text": say + "\n"})
        result = browser.execute(tool, arguments)
        if not result.success:
            raise Unusable(result.error)
        parts.append({"type": "tool_call", "tool_name": tool, "arguments": arguments})
        parts.append({"type": "tool_result", "tool_name": tool, "success": True, "output": result.output, "metadata": result.metadata})
        return result.output

    def number_of(title: str) -> int | None:
        return next((i for i, url in enumerate(browser.results, 1) if url == address(title)), None)

    if kind == "links":
        step("", "open_page", {"url": address(first), "find": spoken(first)})
        step("Now the second page.", "open_page", {"url": address(second), "find": spoken(second)})
    else:
        step("", "web_search", {"query": question.rstrip("?. "), "top_k": TOP_K})
        a, b = number_of(first), number_of(second)
        if a is None:
            raise Unusable("search does not find the first page")
        if (kind == "both") != (b is not None):
            raise Unusable("second page is found by the wrong search for this kind")
        step(rng.choice([f"The page on {first} looks right. I'll open it.", f"I'll open the page on {first}.", ""]),
             "open_page", {"result": a, "find": question.rstrip("?. ")})
        if kind != "both":
            step(rng.choice([f"It mentions {spoken(second)}. I'll look that up.", f"That leads to {spoken(second)}, so I'll search for it."]),
                 "web_search", {"query": spoken(second), "top_k": TOP_K})
            b = number_of(second)
        if kind != "missing":
            if b is None:
                raise Unusable("search does not find the second page")
            step(rng.choice([f"Now I'll read the page on {second}.", f"Next, {second}."]), "open_page", {"result": b, "find": question.rstrip("?. ")})

    if kind == "missing":
        reply = f"I couldn't find the full answer. I found no page about {spoken(second)}, so I won't guess.\n\nWhat I did find:\n\n- **{first}**: {fact_a}"
    else:
        reply = f"**{answer[0].upper() + answer[1:]}**\n\n- **{first}**: {fact_a}\n- **{second}**: {fact_b}"
    opening = [{"type": "text", "text": f"<think>\n{rng.choice(PLANS[kind])}\n</think>\n"}] if think else []
    row = [
        {"role": "user", "content": f"{SYS_JOINT if think else SYS_DEFAULT}\n\n{question}"},
        {"role": "assistant", "content": opening + parts + [{"type": "text", "text": reply}]},
    ]
    item = {"kind": f"browse_{kind}", "question": f"{SYS_JOINT}\n\n{question}", "pages": pages, "answer": None if kind == "missing" else answer,
            "open": [address(first)] if kind == "missing" else [address(first), address(second)]}
    return row, item


def score_browse(item: dict, answer: str, opened: list[str]) -> dict[str, bool]:
    """Whether the answer is right, comes from the right pages, and quotes them faithfully."""
    if item["answer"] is None:
        right = re.search(r"couldn.t find|could not find|no page|not find", answer) is not None
    elif normalize(item["answer"]) in ("yes", "no"):
        right = normalize(answer).split(" ")[0] == normalize(item["answer"])
    else:
        right = contains(answer, item["answer"])
    read = normalize(" ".join(p["text"] for p in item["pages"] if p["url"] in opened))
    quotes = [normalize(q) for q in re.findall(r"^- \*\*.+?\*\*: (.+)$", answer, re.MULTILINE)]
    return {"answer": right, "right pages": set(item["open"]) <= set(opened), "faithful quotes": bool(quotes) and all(q in read for q in quotes)}


def make(records, count: int, rng: random.Random, seen: set[str]) -> tuple[list, list, collections.Counter]:
    """`count` rows and eval items, an equal number of each kind as far as the records allow."""
    rows, items, dropped, made = [], [], collections.Counter(), collections.Counter()
    share = math.ceil(count / len(KINDS))
    for record in records:
        if len(rows) >= count:
            break
        key = normalize(record["question"])
        if key in seen:
            continue
        for kind in sorted((k for k in KINDS if made[k] < share), key=lambda k: made[k]):
            if kind in ("follow", "missing") and record["type"] != "bridge":
                continue
            try:
                row, item = build_row(record, kind, rng, think=len(rows) % 3 != 0)
            except Unusable as exc:
                dropped[str(exc)] += 1
                continue
            seen.add(key)
            made[kind] += 1
            rows.append(row)
            items.append(item)
            break
    print(f"{len(rows)} of {count} rows: {dict(made)}; not usable as: {dict(dropped)}")
    return rows, items, dropped


def main():
    from datasets import load_dataset

    parser = argparse.ArgumentParser(description="Browsing SFT rows from HotpotQA")
    parser.add_argument("--train-out", default="browse_train.jsonl")
    parser.add_argument("--val-out", default="browse_val.jsonl")
    parser.add_argument("--eval-out", default="browse_eval.jsonl")
    parser.add_argument("--count", type=int, default=6000)
    parser.add_argument("--val-count", type=int, default=100)
    parser.add_argument("--eval-count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=44)
    args = parser.parse_args()

    rng, seen = random.Random(args.seed), set()
    load = lambda split: load_dataset("hotpotqa/hotpot_qa", "distractor", split=split).shuffle(seed=args.seed)
    items = make(load("validation"), args.eval_count, rng, seen)[1]
    train = iter(load("train"))
    val = make(train, args.val_count, rng, seen)[0]
    rows = make(train, args.count, rng, seen)[0]
    if len(rows) < args.count * 0.9 or len(items) < args.eval_count * 0.9 or not val:
        raise SystemExit("HotpotQA gave too few usable rows: see the reasons above")
    write_jsonl(args.train_out, rows)
    write_jsonl(args.val_out, val)
    write_jsonl(args.eval_out, items)


if __name__ == "__main__":
    main()
