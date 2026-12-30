"""End-to-end test of the baseline harness on a tiny random model, through the real modal/serve.py."""
import json
import pickle

import pytest
import tiktoken
import torch

from scripts import check_overlap, serving_baseline as sb


@pytest.fixture(scope="module")
def weights_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("weights")
    serve, _ = sb.load_serving_module(str(root))
    from _model import GPT, GPTConfig
    from _tokenizer import SPECIAL_TOKENS, SPLIT_PATTERN
    folder = root / serve.MODEL_TAG
    folder.mkdir()
    ranks = {bytes([i]): i for i in range(256)}
    encoding = tiktoken.Encoding("tiny", pat_str=SPLIT_PATTERN, mergeable_ranks=ranks,
                                 special_tokens={n: 256 + i for i, n in enumerate(SPECIAL_TOKENS)})
    (folder / "tokenizer.pkl").write_bytes(pickle.dumps(encoding))
    config = dict(sequence_len=4096, vocab_size=265, n_layer=2, n_head=2, n_kv_head=2, n_embd=32, window_pattern="L")
    (folder / "meta.json").write_text(json.dumps({"model_config": config}))
    torch.manual_seed(0)
    torch.save(GPT(GPTConfig(**config)).state_dict(), folder / "model.pt")
    return str(root)


@pytest.fixture(scope="module")
def model(weights_root):
    return sb.ServingModel(sb.load_serving_module(weights_root)[0])


SETTINGS = {"temperature": 0.8, "top_k": 50, "max_tokens": 12}


def test_classifier_arms_use_the_real_injection(model):
    prompt = "system\n\nWhat is 356 times 478?"
    on = model.ask(prompt, classifier=True, seed=1, settings=SETTINGS)
    off = model.ask(prompt, classifier=False, seed=1, settings=SETTINGS)
    assert on["forced_tool"] == "calculator" and "170168" in on["forced_text"]
    assert "170168" not in on["model_text"]  # injected answers are never credited to the model
    assert off["forced_tool"] is None and off["forced_text"] == ""


def test_search_uses_the_fixture(model):
    hit = {"url": "https://example.com", "title": "t", "snippet": "Hanne Lindqvar"}
    on = model.ask("s\n\nWho is the current mayor of Ostrel?", classifier=True, seed=1, settings=SETTINGS, search_hits=[hit])
    assert on["forced_tool"] == "web_search" and on["search_calls"] == 1 and "Hanne Lindqvar" in on["forced_text"]


def test_same_seed_same_reply_and_arms_match_when_classifier_is_silent(model):
    a, b, c = (model.ask("s\n\nHello there", classifier=arm, seed=s, settings=SETTINGS)["model_text"]
               for arm, s in ((True, 5), (False, 5), (True, 6)))
    assert a == b != c


def test_run_resume_and_incomplete(weights_root, tmp_path):
    out = str(tmp_path / "r.json")
    kwargs = dict(weights_root=weights_root, out=out, sizes={"ToolProbes": 100}, max_tokens=4, git={"commit": "test"})
    partial = sb.run(**kwargs, max_minutes=1e-9)
    assert partial["status"] == "incomplete"
    assert partial["results"]["classifier_on"]["ToolProbes"]["score"] is None
    full = sb.run(**kwargs)
    assert full["status"] == "complete"
    on, off = full["results"]["classifier_on"]["ToolProbes"], full["results"]["classifier_off"]["ToolProbes"]
    assert on["score"]["total"] == off["score"]["total"] == 25  # 5 of the 30 have no answer to check
    assert sum(on[k]["right_tool_choice"]["total"] for k in ("calculator", "web_search", "no_tool")) == 30
    assert on["forced_tool_calls"]["calculator"] > 0 and off["forced_tool_calls"] == {"calculator": 0, "web_search": 0}
    with open(out + "l") as f:
        assert len(f.readlines()) == 1 + 60
    with pytest.raises(SystemExit):  # other settings must not be mixed into the same file
        sb.run(**{**kwargs, "max_tokens": 5})


@pytest.mark.parametrize("text,ok", [
    ("so 5 + 7 = 12\n#### 1,012", True), ("The total is $1,012.", True), ("The total is 1012.00", True),
    ("#### 12", False), ("I do not know", False),
    ('<|python_start|>1<|python_end|><|output_start|>1012<|output_end|> it is 9', False),
])
def test_gsm8k_scoring(text, ok):
    assert sb.score_gsm8k({"answer": "1,012"}, text)["correct"] is ok


@pytest.mark.parametrize("text,parsed", [
    ("B", "B"), ("B.", "B"), ("(B) because", "B"), ("**B**", "B"), ("The answer is C.", "C"),
    ("<think>A</think>D", "D"), ("A dog is an animal", None), ("", None),
])
def test_choice_scoring(text, parsed):
    assert sb.score_choice({"letters": ["A", "B", "C", "D"], "answer": "B"}, text)["parsed"] == parsed


def test_code_grader():
    item = {"id": "x", "prompt": "from typing import List\n\ndef add(a: int, b: int) -> int:\n", "entry_point": "add",
            "test": "def check(f):\n    assert f(1, 2) == 3\n", "solution": "    return a + b\n"}
    sb.check_code_grader([item])
    assert sb.score_humaneval(item, "```python\ndef add(a, b):\n    return a + b\n```")["correct"]
    assert not sb.score_humaneval(item, "```python\ndef add(a, b):\n    return a - b\n```")["correct"]
    with pytest.raises(RuntimeError):
        sb.check_code_grader([{**item, "solution": "    return 0\n"}])


def test_pick_items_ignores_order_and_grows():
    items = [{"id": str(i)} for i in range(50)]
    assert sb.pick_items(items, 10) == sb.pick_items(items[::-1], 10) == sb.pick_items(items, 20)[:10]


def test_overlap(tmp_path):
    copied = "A baker made 48 loaves on Monday and half as many on Tuesday so how many loaves did she make"
    items = {"GSM8K": [{"id": "copied", "question": copied}, {"id": "short", "question": "What is this?"},
                       {"id": "clean", "question": "Seven painters need nine days to finish a long wall, how many days do three painters need"}]}
    train = tmp_path / "train.jsonl"
    train.write_text(json.dumps([{"role": "user", "content": "Solve: " + copied.upper() + "?"}]) + "\n")
    report = check_overlap.check(items, [("jsonl", str(train))], workers=1)["benchmarks"]["GSM8K"]
    assert report["overlapping_ids"] == ["copied"] and report["too_short_to_check"] == 1


def test_chat_probes(model):
    items, _ = sb.load_all_items("ChatProbes")
    assert len({it["id"] for it in items}) == len(items) == 12
    late = next(it for it in items if it["category"] == "recall_later")
    messages = sb.build_messages("SYS", late)
    assert messages[0]["content"].startswith("SYS\n\n") and [m["role"] for m in messages] == ["user", "assistant"] * 3 + ["user"]
    reply = model.ask(messages, classifier=True, seed=1, settings=SETTINGS)
    assert reply["forced_tool"] is None and "correct" in sb.score("ChatProbes", late, reply)
    assert sb.repeats_itself("The boss is Ann Lee today. The boss is Ann Lee today.") and not sb.repeats_itself("Yes. Yes.")


@pytest.mark.parametrize("text,ok", [
    ("54 divided by 32, which is 1.975.", False),  # a real r6 reply, first scored as correct
    ("54.", True), ("1728 divided by 32 is 54.", True), ("54 is what you get from 1728 / 32.", True), ("I am not sure.", False),
])
def test_numeric_probe_scoring(text, ok):
    item = {"prompt": "What is 1728 divided by 32?", "answer": "54", "expected_tool": "calculator"}
    reply = {"forced_tool": "calculator", "forced_text": "The result is ", "model_text": text}
    assert sb.score("ToolProbes", item, reply)["correct"] is ok


@pytest.mark.parametrize("text,ok", [
    ("def add(a, b):\n    return a + b\n```", True),                  # bare code, stray closing fence
    ("def add(a, b):\n    return a + b\n```\nThis adds.", True),
    ("Here it is:\n```python\ndef add(a, b):\n    return a + b", True),  # never closed
    ("def add(a, b):\n    return a - b\n```", False),
])
def test_code_fences(text, ok):
    item = {"prompt": "def add(a, b):\n", "entry_point": "add", "test": "def check(f):\n    assert f(1, 2) == 3\n"}
    assert sb.score_humaneval(item, text)["correct"] is ok


def test_leaked_tool_json_is_not_an_answer():
    item = {"prompt": "What is 356 times 478?", "answer": "170168", "expected_tool": "calculator"}
    leak = '{"error":null,"metadata":{},"output":{"expression":"356*478","value":170168},"success":true,"tool":"calculator"}'
    def correct(text):
        return sb.score("ToolProbes", item, {"forced_tool": "calculator", "forced_text": "", "model_text": text})["correct"]
    assert not correct(leak) and not correct(leak[:-20])
    assert correct(leak + " The answer is 170168.")


def test_choice_text_and_conflicts():
    item = {"letters": ["A", "B", "C"], "answer": "C", "prompt": "Q\n- nucleus=A\n- −2.6% and 4.9%=B\n- Chloroplast=C\n\nRespond"}
    parsed = lambda t: sb.score_choice(item, t)["parsed"]
    assert parsed("Chloroplast") == parsed("Chloroplast (C).") == "C"
    assert parsed("A: −2.6% and 4.9%=B") is None and parsed("ribosome") is None


def test_rescore_summary(weights_root, tmp_path):
    out = str(tmp_path / "r.json")
    sb.run(weights_root=weights_root, out=out, sizes={"ToolProbes": 100}, max_tokens=4, git={"commit": "test"})
    items = sb.load_all_items("ToolProbes")[0]
    new = sb.rescore_summary(out, {"ToolProbes": items}, str(tmp_path / "r2.json"), git={"commit": "test"})
    assert new["rescore"]["rescored"] == ["ToolProbes"] and new["rescore"]["not_rescored"] == []
    assert new["results"]["classifier_on"]["ToolProbes"]["score"]["total"] == 25
    with pytest.raises(RuntimeError):  # other items than the run used
        sb.rescore_summary(out, {"ToolProbes": items[1:]}, str(tmp_path / "r3.json"))
