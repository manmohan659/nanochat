#!/usr/bin/env python3
"""
Build one HTML file that shows whether the model is improving. Needs only Python.

  python -m scripts.progress_page <folder with results> [--out progress.html]

It looks through the folder for JSON files of two kinds:
  - summaries written by scripts/serving_baseline.py, which go in the "Standard tests" table
  - comparison.json from a training run (scripts/r7_run.py), which scores the old and new round
    side by side, {"step": 100, "pairs": {"GSM8K": {"r6": 0.1, "r7": 0.2}, "agent": {"r6": 4, "r7": 41}}},
    and goes in the "Checks made after training" table

Scores are copied, never estimated. Unfinished runs, trials, and scores from different questions
or settings than round 6 are left out, and the page says so.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import mimetypes
import os
import re

PAGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evals", "progress")
COLUMNS = ("r6", "r7", "r8")

# Rounds 1-6: evals/eval_results.jsonl and eval_results_v2.jsonl in the Hugging Face model repo.
ROUNDS = [
    ("Round 1", 11, 14, "First mix of chat, identity, dessert and tool examples."),
    ("Round 2", 10, 14, "Repeated the examples about who made it 15 times. It got worse."),
    ("Round 3", 9, 14, "Repeated them 100 times. Worse again."),
    ("Round 4", 13, 14, "Took out the general chat data. Maths and identity recovered."),
    ("Round 5", 30, 33, "Put general chat and reasoning data back. Reasoning slipped."),
    ("Round 6", 32, 33, "Extra reasoning practice. This is the live model."),
]
NEXT = {"r7": ("Round 7", "Teaches thinking and tools together."),
        "r8": ("Round 8", "Teaches when to use tables, charts and cards.")}
CATEGORIES = [("Facts", 6, 6, 6), ("India and food", 6, 6, 6), ("Maths", 3, 4, 4), ("Reasoning", 1, 2, 3),
              ("Who it is", 6, 6, 6), ("Creative writing", 2, 2, 2), ("Everyday chat", 3, 3, 3), ("Using tools", 3, 3, 3)]
LIVE = [  # typed into samosachaat.art on 29 December 2026, one try each
    ("What is 3847 × 296?", "1,138,712", "113,232,912", "The calculator gave it the right answer. It copied it wrongly."),
    ("The same sum, asked as boxes of pens", "1,138,712", "657,321,888", "It never used the calculator."),
    ("Change left after buying samosas and chai", "170", "302", "Its thinking steps were wrong."),
]
# Key, name and smallest full run
TESTS = [
    ("GSM8K", "School maths (GSM8K)", 200), ("MMLU", "General knowledge (MMLU)", 300),
    ("ARC-Easy", "Easy science (ARC-Easy)", 150), ("ARC-Challenge", "Hard science (ARC-Challenge)", 150),
    ("HumanEval", "Writing code (HumanEval)", 164), ("ToolProbes", "Picking the right tool", 25),
    ("ChatProbes", "Remembering and following instructions", 12),
]
# Key in comparison.json, name, number of questions, and the early model's score with the same script
# (report/chat-evaluation-sft.md on Hugging Face). The first four are stored as fractions, the rest as counts.
CHECKS = [("GSM8K", "School maths (GSM8K)", 400, 6.75), ("MMLU", "General knowledge (MMLU)", 400, 36.3),
          ("ARC-Easy", "Easy science (ARC-Easy)", 400, 64.48), ("ARC-Challenge", "Hard science (ARC-Challenge)", 400, 50.43),
          ("probes", "Thinking and using a tool", 10, None), ("agent", "Tasks that need several tools", 100, None),
          ("recall_2000", "Finding a fact in 2,000 tokens", 10, None), ("recall_4000", "Finding a fact in 4,000 tokens", 10, None),
          ("recall_8000", "Finding a fact in 8,000 tokens", 10, None), ("recall_14000", "Finding a fact in 14,000 tokens", 10, None)]
# Round 6 writes tool calls as plain text, which this job's engine never runs, and it was built for 4,096 tokens.
# Its scores on these checks say nothing about it, so they are not shown.
NOT_FOR_R6 = {"probes", "agent", "recall_4000", "recall_8000", "recall_14000"}


def interval(passed: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval, in percent."""
    p, z2 = passed / total, z * z
    centre, half = p + z2 / (2 * total), z * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total))
    return max(0.0, 100 * (centre - half) / (1 + z2 / total)), 100 * (centre + half) / (1 + z2 / total)


def cells(scores: dict[str, tuple[int, int]]) -> dict:
    """Percent and range for each round. A round without a score stays empty."""
    row = {}
    for column in COLUMNS:
        hit = scores.get(column)
        row[column] = round(100 * hit[0] / hit[1], 1) if hit else None
        row[column + "_range"] = "{:.0f} to {:.0f}".format(*interval(*hit)) if hit else None
    return row


def column_of(tag: str | None) -> str | None:
    found = re.search(r"r\d+$", tag or "")
    return found[0] if found and found[0] in COLUMNS else None


def find_runs(folder: str) -> list[dict]:
    runs = []
    for base, _, names in os.walk(folder):
        for name in sorted(names):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(base, name), encoding="utf-8") as f:
                    run = json.load(f)
            except (OSError, ValueError):
                print(f"skipped {name}: not readable JSON")
                continue
            if not isinstance(run, dict):
                continue
            if isinstance(run.get("pairs"), dict):
                runs.append({**run, "file": name, "when": str(os.path.getmtime(os.path.join(base, name)))})
            elif isinstance(run.get("checkpoint"), dict) and "results" in run:
                column = column_of(run["checkpoint"].get("tag"))
                if column:
                    runs.append({**run, "column": column, "file": name, "when": run.get("finished_at") or ""})
    return sorted(runs, key=lambda r: r["when"])


def collect(runs: list[dict]) -> tuple[dict, list[str]]:
    """Newest usable score for each (test, round), and a note for each score left out."""
    scores, left_out = {}, []
    benchmarks = [r for r in runs if "column" in r]
    full = {key: size for key, _, size in TESTS}

    def usable(run):
        """Why each benchmark in a run can't be used, or None if it can."""
        for key, result in run["results"].get("classifier_on", {}).items():
            s = result.get("score")
            if key in full:
                yield key, s, "it did not finish" if not s else "it was only a short trial" if s["total"] < full[key] else None

    def setup(run, key):
        return [run.get("settings"), run.get("mode"), run.get("seed"), run["benchmarks"].get(key, {}).get("items_sha256")]

    reference = {}  # each test's setup in the newest usable round 6 run, or else the first usable run
    for run in [r for r in benchmarks if r["column"] == "r6"][::-1] + benchmarks:
        for key, _, problem in usable(run):
            if not problem:
                reference.setdefault(key, setup(run, key))
    for run in benchmarks:
        for key, s, problem in usable(run):
            if not problem and setup(run, key) != reference[key]:
                problem = "it used different questions or settings"
            if problem:
                left_out.append((key, run["column"], problem))
            else:
                scores[key, run["column"]] = (s["passed"], s["total"])
    names = {key: name for key, name, _ in TESTS}
    notes = [f"{names[key]} for round {column[1:]} is left out because {problem}."
             for key, column, problem in dict.fromkeys(left_out) if (key, column) not in scores]
    return scores, notes


def training_checks(runs: list[dict]) -> dict[str, dict[str, tuple[int, int]]]:
    """Scores from the newest comparison of each round, as passed and total."""
    found = {}
    for run in runs:
        for key, _, total, _ in CHECKS if "pairs" in run else []:
            pair = {c: v for c, v in (run["pairs"].get(key) or {}).items()
                    if c in COLUMNS and v is not None and not (c == "r6" and key in NOT_FOR_R6)}
            if pair:
                found.setdefault(key, {}).update(
                    {c: (round(v * total) if total == 400 else v, total) for c, v in pair.items()})
    return found


def verdict(tables: list[dict]) -> list[dict]:
    """Count where the newest round differs from round 6 by more than luck (ranges that do not overlap)."""
    for column in reversed(COLUMNS[1:]):
        pairs = [(interval(*t["r6"]), interval(*t[column])) for t in tables if "r6" in t and column in t]
        if pairs:
            better = sum(new[0] > old[1] for old, new in pairs)
            worse = sum(new[1] < old[0] for old, new in pairs)
            return [{"round": "Round " + column[1:], "better": better, "worse": worse,
                     "close": len(pairs) - better - worse, "compared": len(pairs)}]
    return []


def page_data(runs: list[dict]) -> dict[str, list[dict]]:
    scores, notes = collect(runs)
    checks = training_checks(runs)
    by_test = {key: {c: v for (k, c), v in scores.items() if k == key} for key, *_ in TESTS}
    everything = [*by_test.values(), *checks.values()]
    rounds = [dict(zip(("round", "right", "total", "change"), r)) for r in ROUNDS]
    for column, (name, goal) in NEXT.items():
        scored = any(column in t for t in everything)
        rounds.append({"round": name, "right": None, "total": None,
                       "change": goal + (" Its scores are in the tables above." if scored else " No results yet.")})
    return {
        "rounds": rounds,
        "categories": [dict(category=a, round5=b, round6=c, questions=d, gain=c - b) for a, b, c, d in CATEGORIES],
        "live": [dict(zip(("question", "right_answer", "it_said", "why"), r)) for r in LIVE],
        "tests": [{"test": name, **cells(by_test[key])} for key, name, _ in TESTS],
        "checks": [{"check": name, "early": early, **cells(checks[key])} for key, name, _, early in CHECKS if key in checks],
        "verdict": verdict(everything),
        "left_out": [{"note": n} for n in notes],
    }


def build(data: dict) -> str:
    """The page as one file that opens anywhere, with its pictures, font and scores inside."""
    with open(os.path.join(PAGE_DIR, "page.html"), encoding="utf-8") as f:
        page = f.read()

    def inline(match):
        with open(os.path.join(PAGE_DIR, "assets", match[1]), "rb") as f:
            kind = mimetypes.guess_type(match[1])[0] or ("font/woff2" if match[1].endswith("woff2") else "image/webp")
            return f"url(data:{kind};base64,{base64.b64encode(f.read()).decode()})"
    page = re.sub(r"url\(asset:([\w.-]+)\)", inline, page)
    rows = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    # The same page also runs as a claude.ai dashboard, which supplies `dash` itself.
    shim = ("<script>const rows = " + rows + ";\nwindow.dash = {data: (id) => ({status: 'ok', data: rows[id]}), onData: (f) => f(),\n"
            "  draw: (name, f) => document.querySelectorAll(`[data-draw=\"${name}\"]`).forEach((el) => f(el))};</script>")
    return ('<!doctype html>\n<html lang="en" style="color-scheme:light dark"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Is samosaChaat improving?</title></head>\n'
            f'<body style="margin:0;font-family:system-ui,sans-serif">{shim}<div id="dash-root">{page}</div></body></html>\n')


def main():
    parser = argparse.ArgumentParser(description="Build the model progress page from saved results.")
    parser.add_argument("folder", nargs="?", default="evals", help="folder with result files, searched all the way down")
    parser.add_argument("--out", default="progress.html")
    parser.add_argument("--data", help="also write each table as JSON into this folder")
    args = parser.parse_args()
    if not os.path.isdir(args.folder):
        parser.error(f"no such folder: {args.folder}")
    runs = find_runs(args.folder)
    data = page_data(runs)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(build(data))
    if args.data:
        os.makedirs(args.data, exist_ok=True)
        for name, rows in data.items():
            with open(os.path.join(args.data, name + ".json"), "w", encoding="utf-8") as f:
                json.dump({"rows": rows}, f, ensure_ascii=False, indent=1)
    print(f"read {len(runs)} result file(s): " + (", ".join(r["file"] for r in runs) or "no scores yet"))
    for row in data["left_out"]:
        print(row["note"])
    print(f"open {os.path.abspath(args.out)} in a browser")


if __name__ == "__main__":
    main()
