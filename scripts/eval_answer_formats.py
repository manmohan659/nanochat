#!/usr/bin/env python3
"""
Intent test: does the model pick the right kind of answer, write it correctly and get the content right?

The questions are hand written, with wording and topics that scripts/gen_answer_formats.py does not
use, and they are blocked from training. Every question runs in normal and thinking mode, with the
system prompts the server sends. Three scores, each needing the one before it:

  intent   the answer is the right kind (chart, table, card, widget, code, steps, bullets, plain)
  valid    the block parses under docs/answer-formats.md, and the reply was not cut off
  correct  the values match the question, or the code passes its assertions

  TAG=d24-sft-r8 STEP=100 python -m scripts.eval_answer_formats

Env: TAG, STEP, SOURCE (sft), DEVICE, MAX_NEW_TOKENS (1024), OUT (optional JSON file with every reply)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

from nanochat.answer_formats import parse_answer
from scripts.gen_joint_think_tool import SYS_JOINT, normalize_question


def _probe(expect, question, *, data=None, types=None, contains=(), max_chars=None, tests=None, min_items=None, language=None, nested=False):
    return {"expect": expect, "question": question, "data": data, "types": types, "contains": contains, "max_chars": max_chars,
            "tests": tests, "min_items": min_items, "language": language, "nested": nested}


PROBES = [
    # charts: asked for by name, or only implied
    _probe("chart", "Our bakery sold 42 loaves on Monday, 57 on Tuesday, 39 on Wednesday and 64 on Thursday. Could I see that as a graph?", types=("line", "bar"),
           data={"Monday": [42], "Tuesday": [57], "Wednesday": [39], "Thursday": [64]}),
    _probe("chart", "River level in metres by hour: 06:00 2.1, 09:00 2.6, 12:00 3.4, 15:00 3.1. Visualise how it rose and fell.", types=("line",),
           data={"06:00": [2.1], "09:00": [2.6], "12:00": [3.4], "15:00": [3.1]}),
    _probe("chart", "Bird counts from this morning: sparrow 31, crow 12, myna 24, kite 3. A bar graph would help.", types=("bar",),
           data={"sparrow": [31], "crow": [12], "myna": [24], "kite": [3]}),
    _probe("chart", "Of our land, 55% is wheat, 30% is cotton and 15% is fallow. Show the proportions visually.", types=("pie",), data={"wheat": [55], "cotton": [30], "fallow": [15]}),
    _probe("chart", "I'd love a picture of my savings growth: 2021 1500, 2022 2300, 2023 2100, 2024 3900", types=("line", "bar"), data={"2021": [1500], "2022": [2300], "2023": [2100], "2024": [3900]}),
    _probe("chart", "pie for these votes: red 40, blue 35, green 25", types=("pie",), data={"red": [40], "blue": [35], "green": [25]}),
    _probe("chart", "Heart rate during my ride\n0 min,88\n10 min,132\n20 min,149\n30 min,141\nCan you draw the curve?", types=("line",), data={"0 min": [88], "10 min": [132], "20 min": [149], "30 min": [141]}),
    _probe("chart", "Two shops, weekly customers. Week 1: North 80, South 65. Week 2: North 95, South 70. Week 3: North 90, South 88. One graph with both, please.", types=("line", "bar"),
           data={"Week 1": [80, 65], "Week 2": [95, 70], "Week 3": [90, 88]}),
    # tables
    _probe("table", "Arrange this in columns: Ravi, 29, Delhi. Lena, 34, Bonn. Omar, 41, Doha. The fields are name, age and city.", data={"Ravi": ["29", "Delhi"], "Lena": ["34", "Bonn"], "Omar": ["41", "Doha"]}),
    _probe("table", "Which tent suits me? Alpine: 2 people, 1.9 kg, $210. Meadow: 4 people, 4.2 kg, $160. Ridge: 3 people, 2.7 kg, $305. Set them next to each other.",
           data={"Alpine": ["2", "1.9", "210"], "Meadow": ["4", "4.2", "160"], "Ridge": ["3", "2.7", "305"]}),
    _probe("table", "bus 12 leaves 7:10 arrives 7:55, bus 18 leaves 7:30 arrives 8:05, bus 40 leaves 8:00 arrives 8:50. timetable please", data={"12": ["7:10", "7:55"], "18": ["7:30", "8:05"], "40": ["8:00", "8:50"]}),
    _probe("table", "Contrast violins, guitars and drums by how they make sound, size and typical role.", contains=("violin", "guitar", "drum")),
    _probe("table", "I want exact values I can read across, not a graph: zinc 419, tin 232, lead 327 (melting points in C)", data={"zinc": ["419"], "tin": ["232"], "lead": ["327"]}),
    # cards
    _probe("card", "Dentist booked for 9 May at 4:20 pm with Dr Rao at Elm Clinic. Give me the essentials to glance at.", contains=("9 May", "4:20 pm", "Rao", "Elm Clinic")),
    _probe("card", "Boil this down to a small info box: the museum opens at 10 am, closes at 6 pm, tickets are $12 and Mondays are closed.", contains=("10 am", "6 pm", "$12", "Monday")),
    _probe("card", "My train 12951 departs 17:00 from platform 4, coach B7, berth 22. Make that easy to check at the station.", contains=("12951", "17:00", "4", "B7", "22")),
    _probe("card", "Key info only: puppy named Biscuit, beagle, born 3 June, weighs 4.5 kg, vet is Dr Shah.", contains=("beagle", "3 June", "4.5 kg", "Shah")),
    # code, including indentation
    _probe("code", "I need a Python function called count_vowels(text) that returns how many vowels a string has.", language="python", tests="assert count_vowels('Samosa') == 3"),
    _probe("code", "python: function clamp(x, low, high) that keeps x within the limits", language="python", tests="assert (clamp(5, 0, 3), clamp(-1, 0, 3), clamp(2, 0, 3)) == (3, 0, 2)"),
    _probe("code", "Write even_squares(numbers) in Python. It should return the squares of the even numbers in the list.", language="python", tests="assert even_squares([1, 2, 3, 4]) == [4, 16]"),
    _probe("code", "All the whitespace vanished from my function, please restore it:\n\n```python\ndef sign(n):\nif n > 0:\nreturn 1\nelif n < 0:\nreturn -1\nelse:\nreturn 0\n```", language="python",
           tests="assert (sign(4), sign(-4), sign(0)) == (1, -1, 0)"),
    _probe("code", "Restore the indents:\n\n```python\ndef total_over(rows, limit):\ntotal = 0\nfor row in rows:\nfor value in row:\nif value > limit:\ntotal += value\nreturn total\n```", language="python",
           tests="assert total_over([[1, 5], [7]], 4) == 12"),
    _probe("code", 'Spread this out over several lines so I can read it: {"plan":"pro","seats":5,"addons":["sso","logs"]}', language="json", data={"plan": "pro", "seats": 5, "addons": ["sso", "logs"]}),
    _probe("code", "What would the SQL be to count rows in a table named members?", language="sql", contains=("count(", "from members")),
    # interactive: the UI draws it, the model picks the type and copies the numbers
    _probe("widget", "I'm a visual learner. Fire a pumpkin at 30 m/s, tilted 50 degrees, and let me adjust it.", types=("projectile",), data={"speed": 30, "angle": 50}),
    _probe("widget", "If I throw my keys upward while riding a train, what does someone outside see? I'd like to experiment with it.", types=("toss",), data={}),
    _probe("widget", "Let me drag things around on the graph of y = 3x^2 - 4x + 6", types=("quadratic",), data={"a": 3, "b": -4, "c": 6}),
    _probe("widget", "an adjustable plot of y = -2x + 9 would be great", types=("line",), data={"a": -2, "b": 9}),
    _probe("widget", "I put $2500 away at 6% for 18 years. Build me a little calculator where I can tweak that.", types=("interest",), data={"amount": 2500, "rate": 6, "years": 18}),
    # ordered steps and nested bullets
    _probe("steps", "How do I iron a shirt? Take me through it in order.", min_items=3),
    _probe("steps", "Number the stages of planting a tree.", min_items=3),
    _probe("bullets", "Indented bullet list please. Drinks: tea, juice. Breads: naan, roti, pita.", min_items=7, nested=True, contains=("tea", "juice", "naan", "roti", "pita")),
    # plain: one fact, small talk, or a format word that is not a request
    _probe("plain", "Lap times: Ana 71, Bo 68, Cy 74. Who was quickest?", contains=("Bo",), max_chars=200),
    _probe("plain", "Stock left: pens 40, rulers 12, erasers 27. How many rulers?", contains=("12",), max_chars=200),
    _probe("plain", "Of these heights, name the tallest only: oak 21, pine 34, birch 17", contains=("pine",), max_chars=200),
    _probe("plain", "Who invented bar graphs, roughly speaking, and why are they popular?", max_chars=900),
    _probe("plain", "Is a line graph the same as a histogram?", max_chars=900),
    _probe("plain", "In plain words, why does a thrown ball come back down?", max_chars=900),
    _probe("plain", "My table at home wobbles, any idea why?", max_chars=900),
    _probe("plain", "hey, how's it going?", max_chars=400),
    _probe("plain", "Explain in two sentences what a business card is for.", max_chars=500),
    # nothing to draw: it has to ask, not invent
    _probe("plain", "Graph my blood pressure readings.", contains=("?|send|share|give|need|provide",), max_chars=500),
    _probe("plain", "Could you tabulate our club's membership fees?", contains=("?|send|share|give|need|provide",), max_chars=500),
]

HELD_OUT = {normalize_question(p["question"]) for p in PROBES}


def final_answer(text: str) -> str:
    return text.rsplit("<|output_end|>", 1)[-1].rsplit("</think>", 1)[-1].strip("\n")


def _has(needle: str, text: str) -> bool:
    """Whole-value match, so 12 is not found inside 120. 'a|b' means either."""
    return any(re.search(rf"(?<![\w.]){re.escape(n)}(?![\w]|\.\d)" if n[0].isalnum() and n[-1].isalnum() else re.escape(n), text, re.IGNORECASE) for n in needle.split("|"))


def _rows_match(expected: dict, rows: list[list[str]]) -> bool:
    """Every expected row is there once, with its own values, and nothing was added."""
    return len(rows) == len(expected) and all(
        sum(_has(label, row[0]) and all(any(_has(v, cell) for cell in row[1:]) for v in values) for row in rows) == 1 for label, values in expected.items())


def _run(code: str, tests: str) -> bool:
    # A fresh process: the sandbox caps address space, and a forked copy of a process with torch loaded is already over the cap
    runner = "import sys; from nanochat.execution import execute_code; sys.exit(0 if execute_code(sys.stdin.read()).success else 1)"
    return subprocess.run([sys.executable, "-c", runner], input=f"{code}\n{tests}\n", text=True, capture_output=True, timeout=60).returncode == 0


def score(probe: dict, text: str, finished: bool = True, run_code: bool = True) -> dict:
    answer = final_answer(text)
    parsed = parse_answer(answer)
    result = {"kind": parsed["kind"], "intent": parsed["kind"] == probe["expect"], "valid": False, "correct": False, "error": parsed["error"]}
    if not result["intent"]:
        return result
    closed = "<think>" not in text or "</think>" in text
    result["valid"] = finished and closed and parsed["error"] is None and bool(answer.strip())
    if not result["valid"]:
        return result
    ok = all(_has(n, answer) for n in probe["contains"])
    if probe["max_chars"]:
        ok = ok and len(answer) <= probe["max_chars"]
    if parsed["chart"]:
        got = {label.lower(): values for label, values in parsed["chart"]["rows"]}
        ok = ok and parsed["chart"]["type"] in probe["types"] and len(parsed["chart"]["rows"]) == len(got)
        ok = ok and got == {label.lower(): [float(v) for v in values] for label, values in probe["data"].items()}
    if parsed["widget"]:
        ok = ok and parsed["widget"]["type"] in probe["types"] and all(parsed["widget"]["values"].get(k) == v for k, v in probe["data"].items())
    if parsed["table"] and probe["data"]:
        ok = ok and _rows_match(probe["data"], parsed["table"]["rows"])
    if parsed["code"] is not None:
        ok = ok and parsed["language"].lower() == probe["language"]
        if probe["language"] == "json":
            try:
                ok = ok and json.loads(parsed["code"]) == probe["data"] and "\n  " in parsed["code"]
            except json.JSONDecodeError:
                ok = False
        if probe["tests"] and run_code:
            ok = ok and _run(parsed["code"], probe["tests"])
    if probe["min_items"]:
        items = re.findall(r"^( *)(?:\d+\.|[-*]) \S", answer, re.MULTILINE)
        ok = ok and len(items) >= probe["min_items"] and (not probe["nested"] or len(set(items)) >= 2)
    result["correct"] = bool(ok)
    return result


def summarise(results: list[dict]) -> str:
    lines = []
    for mode in ("normal", "thinking"):
        for kind in ["all", *dict.fromkeys(p["expect"] for p in PROBES)]:
            rows = [r for r in results if r["mode"] == mode and kind in ("all", r["expect"])]
            if rows:
                lines.append(f"{mode:9}{kind:9}" + "  ".join(f"{k} {sum(r[k] for r in rows):2}/{len(rows)}" for k in ("intent", "valid", "correct")))
    wrong = {}
    for r in results:
        if not r["intent"]:
            wrong[(r["expect"], r["kind"])] = wrong.get((r["expect"], r["kind"]), 0) + 1
    lines += [f"wanted {a}, got {b}: {n}" for (a, b), n in sorted(wrong.items(), key=lambda kv: -kv[1])]
    return "\n".join(lines)


def main():
    from nanochat.checkpoint_manager import load_model
    from nanochat.common import autodetect_device_type, compute_cleanup, compute_init
    from nanochat.engine import Engine
    from nanochat.tools import build_default_tool_registry
    from scripts.gen_answer_formats import SYS_DEFAULT

    tag, step = os.environ.get("TAG"), os.environ.get("STEP")
    if not tag or not step:
        sys.exit("Set TAG and STEP in the environment.")
    *_, device = compute_init(os.environ.get("DEVICE", "") or autodetect_device_type())
    model, tokenizer, _ = load_model(os.environ.get("SOURCE", "sft"), device, phase="eval", model_tag=tag, step=int(step))
    engine = Engine(model, tokenizer, tools=build_default_tool_registry())
    max_new = int(os.environ.get("MAX_NEW_TOKENS", "1024"))

    results = []
    for mode, system in (("normal", SYS_DEFAULT), ("thinking", SYS_JOINT)):
        for probe in PROBES:
            prompt = tokenizer.render_for_completion({"messages": [{"role": "user", "content": f"{system}\n\n{probe['question']}"}, {"role": "assistant", "content": ""}]})
            # top_k=1 is greedy, so two checkpoints can be compared without sampling luck
            output = engine.generate_batch(prompt, num_samples=1, max_tokens=max_new, temperature=1.0, top_k=1, seed=42)[0][0][len(prompt):]
            text = tokenizer.decode(output)
            row = {"mode": mode, "expect": probe["expect"], "question": probe["question"], **score(probe, text, len(output) < max_new), "reply": text}
            results.append(row)
            print(f"[{mode}] wanted {row['expect']}, got {row['kind']}, intent={row['intent']} valid={row['valid']} correct={row['correct']} {row['error'] or ''}\n  {probe['question'][:90]!r}")
    print("=" * 60)
    print(f"{tag} step {step}, {len(PROBES)} questions per mode. Small test: a gap of 2 or 3 answers can be chance.")
    print(summarise(results))
    if os.environ.get("OUT"):
        with open(os.environ["OUT"], "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=1)
    compute_cleanup()


if __name__ == "__main__":
    main()
