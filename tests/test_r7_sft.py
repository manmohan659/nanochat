"""Tests for the r7 (thinking + tools) data path: rendering, generator, mixer and probe scoring."""

import json
import random
import sys
from pathlib import Path

import pytest

from nanochat.tokenizer import RustBPETokenizer, render_for_sft
from nanochat.tools import CalculatorTool
from scripts import gen_joint_think_tool as gen
from scripts import mix_r7_data as mix
from scripts.eval_suite_v2 import default_probes, probe_reward


@pytest.fixture(scope="module")
def tok():
    corpus = ["the quick brown fox thinks step by step about 1234567890 <think> </think> { } \" : , "] * 50
    return RustBPETokenizer.train_from_iterator(iter(corpus), 300)


@pytest.fixture(scope="module")
def data():
    return gen.build(per_pattern=1050, seed=42)


def supervised(tok, ids, mask):
    return tok.decode([i for i, m in zip(ids, mask) if m])


def test_long_conversation_keeps_answer_and_end_token(tok):
    thought = "step by step " * 1000
    conv = {"messages": [{"role": "user", "content": "q"}, {"role": "assistant", "content": f"<think>{thought}</think>FINAL ANSWER"}]}
    ids, mask = render_for_sft(tok, conv, max_tokens=100_000)
    assert len(ids) > 2048  # the old hard-coded limit
    assert ids[-1] == tok.encode_special("<|assistant_end|>") and mask[-1] == 1
    assert supervised(tok, ids, mask).endswith("FINAL ANSWER<|assistant_end|>")
    # exactly fits, and one token too long: never a cut conversation
    assert render_for_sft(tok, conv, max_tokens=len(ids)) == (ids, mask)
    assert render_for_sft(tok, conv, max_tokens=len(ids) - 1) is None


def test_long_prompt_is_not_cut_for_completion(tok):
    conv = {"messages": [{"role": "user", "content": "x " * 3000 + "LAST WORDS"}, {"role": "assistant", "content": ""}]}
    ids = tok.render_for_completion(conv)
    assert tok.decode(ids).endswith("LAST WORDS<|user_end|><|assistant_start|>")


def test_every_generated_row_renders_and_masks_tool_results(tok, data):
    for name, rows in data.items():
        for row in rows:
            mix.normalize_row(row)  # raises if the format is wrong
            ids, mask = tok.render_conversation({"messages": row})
            learned = supervised(tok, ids, mask)
            assert learned.endswith("<|assistant_end|>")
            assert "<|output_start|>" not in learned and '"results"' not in learned
            think, call = learned.find("</think>"), learned.find("<|python_start|>")
            assert (0 < think < call) if name != "direct" else (think > 0 and call == -1)


def test_generator_rows_are_unique_held_out_and_correct(data):
    questions = [gen.normalize_question(r[0]["content"]) for rows in data.values() for r in rows]
    assert len(questions) == len(set(questions)) == 3150
    probes = {gen.normalize_question(p["conversation"]["messages"][0]["content"]) for p in default_probes()}
    assert probes == gen.HELD_OUT
    assert not probes & set(questions)
    for row in data["calc"]:
        _, call, result, _ = row[1]["content"]
        assert CalculatorTool().run(call["arguments"]).output == result["output"]


def test_long_conversations_recall_an_early_fact(tok, data):
    short = [row for rows in data.values() for row in rows]
    rows = gen.long_rows(random.Random(0), short, 40)
    sizes = [sum(gen._chars(m) for m in row) for row in rows]
    assert min(sizes) >= 6_000 and max(sizes) > 30_000
    for row in rows:
        mix.normalize_row(row)
        thinks = row[0]["content"].startswith(gen.SYS_JOINT)
        text = row[-1]["content"][0]["text"]
        assert ("<think>" in json.dumps(row[1:])) == thinks
        assert text.split("</think>\n")[-1].rstrip(".").split()[-1].lstrip("$") in row[0]["content"] or "next month" in text


def test_long_conversations_do_not_teach_the_recall_test(data):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modal"))
    import _recall

    asked = {gen.normalize_question(q) for q in [f[1] for f in _recall.FACTS] + [f[0] for f in _recall.FILLER]}
    ours = {gen.normalize_question(f[1]) for f in gen.FACTS} | {gen.normalize_question(r[0]["content"]) for rows in data.values() for r in rows}
    assert not asked & ours
    facts = [gen.normalize_question(f[0]) for f in _recall.FACTS]
    stated = " ".join(row[0]["content"].lower() for row in gen.long_rows(random.Random(1), data["direct"], 100, 100, 200))
    assert not [f for f in facts if f in stated]


def test_changing_context_length_changes_the_attention_windows():
    from nanochat.gpt import GPT, GPTConfig

    build = lambda n: GPT(GPTConfig(sequence_len=n, vocab_size=64, n_layer=4, n_head=2, n_kv_head=2, n_embd=32, window_pattern="SSSL"))
    model = build(4096)
    model.set_sequence_len(16384)
    assert model.window_sizes == build(16384).window_sizes != build(4096).window_sizes
    assert model.config.sequence_len == 16384


def test_mixer_converts_marker_text_and_rejects_bad_rows(tok):
    text = '<think>t</think><|python_start|>{"tool":"calculator","arguments":{"expression":"6*7"}}<|python_end|><|output_start|>{"value":42}<|output_end|>It is 42.'
    row = mix.normalize_row([{"role": "user", "content": "q"}, {"role": "assistant", "content": text}])
    ids, mask = tok.render_conversation({"messages": row})
    assert tok.encode_special("<|python_start|>") in ids
    learned = supervised(tok, ids, mask)
    assert '"value":42' not in learned and learned.endswith("It is 42.<|assistant_end|>")

    result = "<|output_start|>1<|output_end|>"
    call = "<|python_start|>1<|python_end|>"
    for bad in ["<think>never closed", "<think>only thinking</think>", call + "no result", call + result, call + result + result + "x",
                "<|python_start|>cut", f"<think>a{call}{result}</think>x"]:
        with pytest.raises(mix.Rejected):
            mix.normalize_row([{"role": "user", "content": "q"}, {"role": "assistant", "content": bad}])


def test_mixer_keeps_val_and_probe_questions_out_of_train(tmp_path, monkeypatch):
    pair = lambda q, a="An answer.": [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
    train, val = tmp_path / "t.jsonl", tmp_path / "v.jsonl"
    train.write_text("\n".join(json.dumps(r) for r in [pair("Keep me"), pair("Keep me"), pair("sys\n\nIn val?"), pair("How do airplanes fly?")]))
    val.write_text(json.dumps(pair("in val")))
    out = tmp_path / "out.jsonl"
    monkeypatch.setattr("sys.argv", ["mix", "--source", f"{train}:3", "--val-source", str(val), "--train-out", str(out), "--val-out", str(tmp_path / "vo.jsonl")])
    mix.main()
    assert [json.loads(line) for line in out.read_text().splitlines()] == [pair("Keep me")] * 3


def test_probe_scoring_reads_the_final_answer():
    probe = {p["name"]: p["checks"] for p in default_probes()}["gate_tip_17_percent"]
    call = '<|python_start|>{"arguments":{"expression":"percent(45,17)"},"tool":"calculator"}<|python_end|><|output_start|>{"value":7.65}<|output_end|>'
    assert probe_reward(probe, f"<think>t</think>{call}The tip is $7.65.") == 1.0
    assert probe_reward(probe, f"<think>t</think>{call}The tip is $9.") < 1.0  # right in the tool result, wrong in the answer
    assert probe_reward(probe, f"{call}<think>t</think>The tip is $7.65.") < 1.0  # tool before thinking
    assert probe_reward(probe, f"<think>t</think>{call}The tip is $7.65.", finished=False) < 1.0


def test_every_probe_that_must_search_has_results_and_can_pass():
    from scripts.eval_suite_v2 import simulated_tools
    answers = {
        "agent_two_searches": (["Rio de Janeiro weather today", "Ottawa Ontario weather today"], [], "Rio de Janeiro is warmer: 31°C against -7°C in Ottawa."),
        "agent_search_then_calculate": (["palladium price per ounce today"], ["1012.5*7"], "7 ounces cost about $7,087.50."),
        "president_web_search": (["current president of America"], [], "The search result says it is Donald Trump."),
        "mumbai_weather_web_search": (["Mumbai weather today"], [], "Mumbai has haze today."),
        "gate_seoul_weather": (["Seoul weather today"], [], "Seoul has clear skies today."),
    }
    searching = {p["name"]: p for p in default_probes() if "web_search" in [p["checks"].get("must_call"), *p["checks"].get("must_call_in_order", [])]}
    assert searching.keys() == answers.keys()
    for name, (queries, sums, answer) in answers.items():
        probe = searching[name]
        tools = simulated_tools(probe["search"])
        text, snippets = "<think>plan</think>", []
        for tool, arguments in [("web_search", {"query": q}) for q in queries] + [("calculator", {"expression": e}) for e in sums]:
            result = tools.execute(tool, arguments)
            if tool == "web_search":
                snippets.append(result.output["results"][0]["snippet"])
            text += f"<|python_start|>{json.dumps({'tool': tool, 'arguments': arguments})}<|python_end|><|output_start|>{result.to_payload()}<|output_end|>"
        assert len(set(snippets)) == len(queries)
        assert probe_reward(probe["checks"], text + answer) == 1.0
        if name.startswith("agent"):
            assert probe_reward(probe["checks"], text + "Ottawa is warmer, or $99.") < 1.0
