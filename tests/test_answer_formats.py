"""Tests for the answer formats: parser, training rows and the intent test. No GPU or model needed."""

import collections
import json

import pytest

from nanochat.answer_formats import WIDGETS, FormatError, parse_answer, parse_card, parse_chart, parse_widget
from scripts import eval_answer_formats as ev
from scripts import gen_answer_formats as gen
from scripts import mix_r7_data as mix
from scripts.answer_format_snippets import PYTHON

CHART = "type: line\ntitle: Rain\nunit: mm\nMonth | Pune | Oslo\nJan | 20 | -1\nFeb | 24.5 | 2"


@pytest.fixture(scope="module")
def rows():
    return gen.build()


def test_chart_and_card_parse():
    chart = parse_chart(CHART)
    assert (chart["type"], chart["unit"], chart["columns"]) == ("line", "mm", ["Month", "Pune", "Oslo"])
    assert chart["rows"] == [("Jan", [20.0, -1.0]), ("Feb", [24.5, 2.0])]
    assert parse_card("title: Trip\nLeaves: 9:30 am\nGate: B7")["facts"] == [("Leaves", "9:30 am"), ("Gate", "B7")]


@pytest.mark.parametrize("old,new", [("type: line", "type: area"), ("title: Rain\n", ""), ("24.5", "24.5mm"), ("24.5", "1,200"), ("Feb | 24.5 | 2", "Feb | 24.5"), ("type: line", "type: pie"), ("\nFeb | 24.5 | 2", "")])
def test_bad_charts_are_rejected(old, new):
    with pytest.raises(FormatError):
        parse_chart(CHART.replace(old, new))


def test_widget_parse_and_limits():
    assert parse_widget("type: line\na: -2\nb: 9.5")["values"] == {"a": -2.0, "b": 9.5}
    for bad in ("speed: 3", "type: volcano", "type: line\nspeed: 3", "type: line\na: 11", "type: line\na: 2x"):
        with pytest.raises(FormatError):
            parse_widget(bad)


def test_widgets_match_the_frontend():
    import re
    from pathlib import Path

    source = Path(__file__).parent.parent / "services/frontend/lib/widget.ts"
    if not source.exists():
        pytest.skip("the frontend widgets are not on this branch yet")
    blocks = re.findall(r"^  (\w+): \{\n    title:.*?^  \},", source.read_text(), re.DOTALL | re.MULTILINE)
    assert set(blocks) == set(WIDGETS)
    for name in WIDGETS:
        block = re.search(rf"^  {name}: \{{\n(.*?)^  \}},", source.read_text(), re.DOTALL | re.MULTILINE).group(1)
        fields = re.findall(r"field\('(\w+)', '[^']*', '[^']*', (-?[\d_.]+), (-?[\d_.]+)", block)
        assert {k: (float(a), float(b)) for k, a, b in fields} == WIDGETS[name]


def test_answer_kinds():
    kind = lambda text: (lambda p: (p["kind"], p["error"] is None))(parse_answer(text))
    assert kind(f"Here.\n\n```chart\n{CHART}\n```\n\nDone.") == ("chart", True)
    assert kind(f"```chart\n{CHART}") == ("chart", False)  # cut off
    assert kind("| a | b |\n| --- | --- |\n| 1 | 2 |") == ("table", True)
    assert kind("| a | b |\n| --- | --- |\n| 1 |") == ("table", False)
    assert kind("```python\nx = 1\n```") == ("code", True)
    assert kind("1. one\n2. two") == ("steps", True)
    assert kind("- a\n  - b") == ("bullets", True)
    assert kind("Mango, at 9 kg.") == ("plain", True)
    indented = parse_answer("- item\n  ```python\n  if x:\n      y()\n  ```")
    assert indented["code"] == "if x:\n    y()\n"


def test_every_snippet_works():
    for questions, _, code, tests in PYTHON:
        assert ev._run(code, tests), questions[0]
    assert not ev._run("def f():\nreturn 1", "f()")


def test_every_row_is_valid_and_copied_from_the_question(rows):
    for group, messages in rows:
        mix.normalize_row(messages)
        asked = ""
        for user, assistant in zip(messages[::2], messages[1::2]):
            asked += user["content"].replace("%", "") + "\n"
            answer = ev.final_answer(assistant["content"])
            parsed = parse_answer(answer)
            assert parsed["error"] is None, (group, answer, parsed["error"])
            if parsed["chart"]:
                for label, values in parsed["chart"]["rows"]:
                    assert label in asked and all(ev._has(f"{v:g}", asked) for v in values), (group, asked, answer)
            if parsed["card"]:
                for _, value in parsed["card"]["facts"]:
                    assert ev._has(value, asked), (value, asked)
            if parsed["widget"]:
                values = parsed["widget"]["values"].values()
                assert all(ev._has(f"{abs(v):g}", asked.replace("x", " ")) for v in values), (asked, answer)
            if parsed["table"] and not group.startswith("knowledge"):
                assert all(cell in asked for row in parsed["table"]["rows"] for cell in row), (asked, answer)
            if parsed["language"] == "json":
                json.loads(parsed["code"])


def test_mix_is_varied_and_modes_match_the_server(rows):
    kinds = collections.Counter(parse_answer(ev.final_answer(m[-1]["content"]))["kind"] for _, m in rows)
    assert set(kinds) == {"chart", "table", "card", "code", "steps", "bullets", "plain", "widget"}
    assert kinds["plain"] > 0.15 * len(rows) and max(kinds.values()) < 0.45 * len(rows)
    for _, messages in rows:
        think = messages[0]["content"].startswith(gen.SYS_JOINT)
        assert think or messages[0]["content"].startswith(gen.SYS_DEFAULT)
        assert all(m["content"].startswith("<think>") == think for m in messages[1::2])


def test_system_prompts_match_chat_api():
    import ast
    from pathlib import Path

    tree = ast.parse((Path(__file__).parent.parent / "services/chat-api/src/routes/messages.py").read_text())
    prompts = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "").startswith("_SYS_")}
    assert prompts["_SYS_DEFAULT"] == gen.SYS_DEFAULT and prompts["_SYS_THINK"] == gen.SYS_JOINT


def test_probe_questions_are_not_in_training(rows):
    assert len(ev.HELD_OUT) == len(ev.PROBES)
    questions = {gen.normalize_question(m["content"]) for _, messages in rows for m in messages[::2]}
    assert not questions & ev.HELD_OUT


def _ideal(probe):
    """A right answer for each probe, to prove that the test can be passed."""
    if probe["expect"] == "chart":
        names = ["Label", *[f"S{i}" for i in range(len(next(iter(probe["data"].values()))))]]
        return gen.chart(probe["types"][0], "T", "", names, [(k, *v) for k, v in probe["data"].items()])
    if probe["expect"] == "table":
        data = probe["data"] or {c: ["x"] for c in probe["contains"]}
        return gen.table(["Label", *[f"C{i}" for i in range(len(next(iter(data.values()))))]], [(k, *v) for k, v in data.items()])
    if probe["expect"] == "card":
        return gen.card("T", [(f"Fact {i}", v) for i, v in enumerate(probe["contains"])])
    if probe["expect"] == "widget":
        return gen.fence("widget", "\n".join([f"type: {probe['types'][0]}", *[f"{k}: {v}" for k, v in probe["data"].items()]]))
    if probe["expect"] == "steps":
        return "1. a\n2. b\n3. c"
    if probe["expect"] == "bullets":
        return "- Drinks\n  - tea\n  - juice\n- Breads\n  - naan\n  - roti\n  - pita"
    if probe["language"] == "json":
        return gen.fence("json", json.dumps(probe["data"], indent=2))
    if probe["language"] == "sql":
        return gen.fence("sql", "SELECT COUNT(*)\nFROM members;")
    if probe["expect"] == "code":
        return None
    return " ".join(c.split("|")[-1] for c in probe["contains"]) or "A short answer."


def test_probes_can_be_passed_and_failed():
    for probe in ev.PROBES:
        ideal = _ideal(probe)
        if ideal is not None:
            assert ev.score(probe, f"<think>\nok\n</think>\n{ideal}")["correct"], (probe["question"], ideal)
            assert not ev.score(probe, ideal, finished=False)["valid"]
    bakery = ev.PROBES[0]
    wrong_number = _ideal(bakery).replace("57", "75")
    result = ev.score(bakery, wrong_number)
    assert result["intent"] and result["valid"] and not result["correct"]
    assert not ev.score(bakery, "Thursday was best.")["intent"]
    clamp = next(p for p in ev.PROBES if "clamp" in p["question"])
    assert ev.score(clamp, "```python\ndef clamp(x, low, high):\n    return max(low, min(x, high))\n```")["correct"]
    assert not ev.score(clamp, "```python\ndef clamp(x, low, high):\nreturn x\n```")["correct"]
