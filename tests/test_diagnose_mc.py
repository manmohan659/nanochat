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
