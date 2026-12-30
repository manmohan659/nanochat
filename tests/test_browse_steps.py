"""Tests for the browsing data (gen_browse_steps) and its scoring (eval_agent). Records are made up."""

import json
import random

import pytest

from nanochat.tokenizer import RustBPETokenizer
from scripts import eval_agent, gen_browse_steps as gen, mix_r7_data as mix

NOISE = {f"Town {name}": [f"Town {name} is a small place in the hills.", f" It is known for its {thing}."]
         for name, thing in (("Aro", "mills"), ("Bex", "bridges"), ("Cid", "market"), ("Dov", "harbour"))}


def record(kind="bridge", question="Which river runs past the birthplace of the engineer Mira Sol?", answer="Lune", first=None, second=None, **extra):
    first = first or {"Mira Sol": ["Mira Sol was an engineer born in Velden.", " She designed lamps."]}
    second = second or {"Velden (city)": ["Velden is a city on the Lune.", " It has two mills."]}
    pages = {**NOISE, **second, **first}
    return {"question": question, "answer": answer, "type": kind,
            "supporting_facts": {"title": [*second, *first], "sent_id": [0, 0]},
            "context": {"title": list(pages), "sentences": list(pages.values())}, **extra}


BRIDGE = record()
WIDE = record(question="Which river runs past the city of Velden, the birthplace of the engineer Mira Sol?")
COMPARE = record("comparison", "Were Mira Sol and Otto Lind both engineers?", "yes",
                 second={"Otto Lind": ["Otto Lind was an engineer from Norway.", " He built boats."]})
CASES = [("both", WIDE), ("both", COMPARE), ("follow", BRIDGE), ("links", BRIDGE), ("links", COMPARE), ("missing", BRIDGE)]


@pytest.fixture(scope="module", params=CASES, ids=lambda c: f"{c[0]}-{c[1]['type']}")
def built(request):
    kind, source = request.param
    return kind, *gen.build_row(source, kind, random.Random(1), think=True)


def reference(row, item, reply=None):
    """Runs the row's own calls in the eval world and scores the reply."""
    parts, browser = row[1]["content"], eval_agent.task_tools(item)
    for i, part in enumerate(parts):
        if part["type"] == "tool_call":
            assert browser.execute(part["tool_name"], part["arguments"]).output == parts[i + 1]["output"]
    return eval_agent.score(item, reply or parts[-1]["text"], True, browser)


def test_the_reference_steps_score_full_marks(built):
    kind, row, item = built
    calls = [p["tool_name"] for p in row[1]["content"] if p["type"] == "tool_call"]
    assert calls == {"both": ["web_search", "open_page", "open_page"], "links": ["open_page"] * 2, "missing": ["web_search", "open_page", "web_search"],
                     "follow": ["web_search", "open_page"] * 2}[kind]
    assert all(reference(row, json.loads(json.dumps(item))).values())


def test_wrong_unread_or_invented_answers_do_not_score(built):
    kind, row, item = built
    assert not reference(row, item, "**Danube**")["answer"]
    invented = row[1]["content"][-1]["text"] + "\n- **Mira Sol**: She won four medals."
    assert not reference(row, item, invented)["faithful quotes"]
    guess = eval_agent.score(item, row[1]["content"][-1]["text"], True, eval_agent.task_tools(item))
    assert guess["right pages"] is False and guess["faithful quotes"] is False  # right words, but no page was read


def test_only_the_models_words_are_learned(built):
    kind, row, _ = built
    tok = RustBPETokenizer.train_from_iterator(iter(["one two three 123 <think> </think> { } : , "] * 50), 300)
    ids, mask = tok.render_conversation({"messages": mix.normalize_row(row)})
    learned = tok.decode([t for t, m in zip(ids, mask) if m])
    assert learned.count("<|python_start|>") == sum(p["type"] == "tool_call" for p in row[1]["content"])
    assert "<|output_start|>" not in learned and '"passages"' not in learned and '"results"' not in learned


@pytest.mark.parametrize("source, kind", [
    (BRIDGE, "both"),                                # the second page is not in the first search
    (WIDE, "follow"),                                # the second page already is
    (record(answer="Danube"), "links"),              # the answer is on neither page
    (record(first={"Mira Sol": ["Mira Sol was an engineer from the north."]}), "links"),  # nothing leads to the second
])
def test_records_that_do_not_fit_are_refused(source, kind):
    with pytest.raises(gen.Unusable):
        gen.build_row(source, kind, random.Random(1), think=False)


def test_make_uses_each_question_once_and_mixes_kinds():
    records = [record(question=f"Which river runs past the birthplace of the engineer Mira Sol, number {i}?") for i in range(40)]
    records += [record(question=f"Which river runs past the city of Velden, birthplace of the engineer Mira Sol, number {i}?") for i in range(10)]
    seen = set()
    rows, items, _ = gen.make(records + records, 12, random.Random(2), seen)
    assert len(rows) == 12 and len(seen) == 12 == len({i["question"] for i in items})
    assert {i["kind"] for i in items} == {f"browse_{kind}" for kind in gen.KINDS}
    assert not gen.make(records[:3], 5, random.Random(2), seen)[0]  # used questions stay out of the next split
