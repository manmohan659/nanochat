import torch

from scripts import diagnose_mc as d


class Tok:
    """Character-level stand-in: every character is one token, BOS is 0."""
    def get_bos_token_id(self):
        return 0

    def encode(self, text):
        return [1 + ord(c) % 60 for c in text]

    def render_for_completion(self, conversation):
        return [0] + self.encode(conversation["messages"][0]["content"]) + [61]


class Favour:
    """Logits that always prefer one token, so the chosen answer is known in advance."""
    def __init__(self, token):
        self.token = token

    def get_device(self):
        return torch.device("cpu")

    def __call__(self, ids):
        logits = torch.zeros(*ids.shape, 64)
        logits[..., self.token] = 5.0
        return logits


def item(answer, labels="ABCD"):
    return {"question": "Which?", "choices": ["red", "green", "blue", "grey"], "labels": list(labels), "answer": answer}


def test_prompts_never_contain_the_test_answer():
    examples = [item(0), item(2)]
    prompt = d.letter_prompt(item(3), examples)
    assert prompt.endswith("D. grey\nAnswer:")
    assert prompt.count("Answer: A\n") == 1 and prompt.count("Answer: C\n") == 1
    assert d.cloze_prompt(item(1)) == "Question: Which?\nAnswer:"


def test_picks_the_most_likely_label_on_both_paths():
    tok = Tok()
    items = [item(1), item(2)]
    # chat: single-token letters, one forward pass; letter: " B" is two tokens, so the continuation path runs
    result = d.score_task(Favour(tok.encode("B")[0]), tok, items, [item(0)] * 5, with_chat=True, batch_size=1)
    assert result["chat"]["predictions"] == [1, 1] and result["chat"]["passed"] == 1
    assert result["chat"]["picked"] == {"B": 2}
    assert result["letter"]["predictions"] == [1, 1]
    assert result["cloze"]["total"] == 2


def test_base_checkpoints_skip_the_chat_template():
    tok = Tok()
    result = d.score_task(Favour(5), tok, [item(0)], [item(0)] * 5, with_chat=False, batch_size=4)
    assert "chat" not in result and {"letter", "cloze", "cloze_unnormalised"} <= set(result)


def test_gate_needs_a_paired_gain_and_never_passes_missing_scores():
    from scripts import next_round_gate as g
    def mc(correct):
        return {"tasks": {t: {"chat": {"correct": correct}} for t in ("MMLU", "ARC-Easy", "ARC-Challenge")}}
    old = [0] * 300 + [1] * 100
    better = [1] * 160 + [0] * 140 + [1] * 100
    same = list(old)
    skills = {"probes": 9, "agent": 50, "recall_2000": 4, "extra_probes": {"passed": 3, "total": 3}}
    gsm = {"outcomes": [1] * 50 + [0] * 350}
    result = g.decide(mc(better), mc(old), gsm, gsm, skills)
    assert result["decision"] == "passed" and result["detail"]["MMLU"]["low"] > 0
    assert g.decide(mc(same), mc(old), gsm, gsm, skills)["decision"] == "failed"
    assert g.decide(mc(better), mc(old), None, gsm, skills)["decision"] == "incomplete"
    assert g.decide(mc(better), mc(old), gsm, gsm, {**skills, "agent": 10})["checks"]["agent"] is False


def test_next_round_data_balances_letters_and_removes_test_questions(monkeypatch):
    import datasets
    from scripts import next_round_data as nd
    question = "A train leaves the station at nine and travels sixty miles per hour for three hours how far does it go"
    aux = [{"question": f"Pick the colour number {i} of the rainbow", "choices": ["red", "green", "blue", "grey"], "answer": i % 4}
           for i in range(400)]
    fake = {("cais/mmlu", "auxiliary_train", "train"): aux,
            ("cais/mmlu", "all", "test"): [{"question": question}],
            ("allenai/ai2_arc", "ARC-Easy", "test"): [], ("allenai/ai2_arc", "ARC-Challenge", "test"): [],
            ("openai/gsm8k", "main", "test"): []}
    class Rows(list):
        def shuffle(self, seed=None):
            return self
    monkeypatch.setattr(datasets, "load_dataset", lambda path, config=None, split=None: Rows(fake[(path, config, split)]))
    rows = list(nd.mmlu_rows())
    letters = [r[1]["content"] for r in rows]
    assert len(rows) == 400 and all(80 <= letters.count(l) <= 120 for l in "ABCD")
    for row in rows[:20]:  # the shuffled choices still put the right answer under the letter
        text = row[0]["content"]
        assert f"{['red', 'green', 'blue', 'grey'][int(text.split()[7]) % 4]}={row[1]['content']}" in text
    dirty = [[{"role": "user", "content": "Solve: " + question}, {"role": "assistant", "content": "180 miles"}]]
    removed, report = nd.decontaminate(rows[:5] + dirty, workers=1)
    assert removed == {5} and report["test_questions_found"]["MMLU"] == 1


def test_public_rows_with_an_unclosed_think_block_are_dropped():
    from scripts.mix_r7_data import Rejected, normalize_row
    import pytest
    for bad in ("<think>All of it in here", "<think>done</think>   ", ""):
        with pytest.raises(Rejected):
            normalize_row([{"role": "user", "content": "q"}, {"role": "assistant", "content": bad}])
    gsm = [{"role": "user", "content": "2+3?"}, {"role": "assistant", "content": [
        {"type": "text", "text": "2+3="}, {"type": "python", "text": '{"arguments":{"expression":"2+3"},"tool":"calculator"}'},
        {"type": "python_output", "text": "5"}, {"type": "text", "text": "5\n#### 5"}]}]
    assert normalize_row(gsm)[1]["content"][-1]["text"].endswith("#### 5")


def test_next_round_probes_and_gate():
    from scripts import eval_suite_v2 as ev, next_round_gate as g
    probes = ev.next_round_probes()
    assert [p["name"] for p in probes] == ["think_closes_then_answers", "word_problem_apples", "word_problem_think"]
    good = "<think>\nRayleigh scattering.\n</think>\nSunlight scatters off air molecules, and blue light scatters most."
    assert ev.probe_reward(probes[0]["checks"], good, True) == 1.0
    assert ev.probe_reward(probes[0]["checks"], "<think>Sunlight scatters and blue light", True) < 1.0
    assert ev.probe_reward(probes[1]["checks"], "12 - 5 - 8 = 1", True) < 1.0
    result = g.decide(None, None, None, None, {"probes": 9, "agent": 50, "recall_2000": 4, "extra_probes": {"passed": 2, "total": 3}})
    assert result["checks"]["extra_probes"] is False and result["decision"] == "failed"


def test_unpaired_code_fences_are_rejected():
    import pytest
    from scripts.mix_r7_data import Rejected
    from scripts.next_round_data import check_fences
    ok = [{"role": "user", "content": "code?"}, {"role": "assistant", "content": "```python\nprint(1)\n```"}]
    assert check_fences(ok) == ok
    with pytest.raises(Rejected):
        check_fences([{"role": "user", "content": "code?"}, {"role": "assistant", "content": "print(1)\n```"}])
