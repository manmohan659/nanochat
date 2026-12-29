"""
python -m pytest tests/test_copy_implant.py

The host here is a small random network with the real architecture, so these tests prove that the circuit
is exact and stays silent when it should. They say nothing about how well r6 writes the rest of the reply.
"""
import json
import os
import random
import sys

import pytest

torch = pytest.importorskip("torch")
rustbpe = pytest.importorskip("rustbpe")
import tiktoken

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
torch.set_num_threads(1)
sys.path[:0] = [ROOT, os.path.join(ROOT, "modal")]
from _model import GPT, GPTConfig
from _tokenizer import SPLIT_PATTERN
from experiments.copy_implant.implant import CopyImplant, WithImplant


def payload(value, expression="1+1"):
    out = {"expression": expression, "value": value}
    return json.dumps({"error": None, "metadata": {}, "output": out, "success": True, "tool": "calculator"},
                      separators=(",", ":"), sort_keys=True)


def prompt(value, expression="1+1"):
    return f"What is {expression}?Let me calculate that. <|output_start|>{payload(value, expression)}<|output_end|>\nThe result is "


@pytest.fixture(scope="module")
def setup():
    rng = random.Random(0)
    text = [open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()]
    text += [prompt(rng.choice([1, -1]) * rng.randrange(10 ** rng.randrange(1, 9)), "3 * 4") for _ in range(3000)]
    tok = rustbpe.Tokenizer()
    tok.train_from_iterator(iter(text), 1200, pattern=SPLIT_PATTERN)
    enc = tiktoken.Encoding("t", pat_str=SPLIT_PATTERN, mergeable_ranks={bytes(k): v for k, v in tok.get_mergeable_ranks()}, special_tokens={})
    vocab = [enc.decode_single_token_bytes(i).decode("utf-8", "replace") for i in range(enc.n_vocab)]
    torch.manual_seed(0)
    host = GPT(GPTConfig(sequence_len=512, vocab_size=enc.n_vocab, n_layer=4, n_head=2, n_kv_head=2, n_embd=64))
    host.init_rotary("cpu", torch.float32)
    return enc, vocab, host.eval()


@torch.no_grad()
def write(model, enc, text, n):
    ids = enc.encode_ordinary(text)
    start = len(ids)
    for _ in range(n):
        ids.append(model(torch.tensor([ids]))[0, -1].argmax().item())
    return enc.decode(ids[start:])


def values():
    rng = random.Random(1)
    fixed = [0, 7, 10, 100, 1138712, 1111111, 1212121212, 1180591620717411303424, -45, -1138712, 0.333333333333, 2.5, 48.0, 3e-07, -0.05]
    return fixed + [rng.choice([1, 1, 1, -1]) * rng.randrange(10 ** rng.randrange(1, 13)) for _ in range(85)]


def test_copies_every_value_exactly_and_then_stops(setup):
    enc, vocab, host = setup
    model = WithImplant(host, CopyImplant(vocab))
    assert not model.implant.missing_pieces()
    for v in values():
        expected = json.dumps(v)
        n = len(enc.encode_ordinary(expected)) + 1
        got = write(model, enc, prompt(v), n)
        assert got.startswith(expected) and not got[len(expected):][:1].isdigit(), (v, got)


def test_host_alone_and_shifted_control_fail(setup):
    enc, vocab, host = setup
    shifted = WithImplant(host, CopyImplant(vocab, pointer_shift=1))
    assert not write(host, enc, prompt(1138712), 6).startswith("1138712")
    assert not write(shifted, enc, prompt(1138712), 6).startswith("1138712")


@pytest.mark.parametrize("text", [
    "Tell me about samosas. The result is 42 boxes.",                       # no tool result
    "What is 2+2? " + payload(4) + "\nSo you have 4 pens in total.",        # tool result, no answer anchor
    "The result is 9. " + payload(4) + " and now",                          # anchors in the wrong order
    "x = {\"value\": 12}\nprint(x)\n" * 5,
])
def test_adds_exactly_zero_without_the_trigger(setup, text):
    enc, vocab, host = setup
    ids = torch.tensor([enc.encode_ordinary(text)])
    assert torch.count_nonzero(CopyImplant(vocab)(ids)) == 0
    with torch.no_grad():
        assert torch.equal(WithImplant(host, CopyImplant(vocab))(ids), host(ids))


def test_silent_after_the_number(setup):
    enc, vocab, _ = setup
    head = enc.encode_ordinary(prompt(1138712) + "1138712")
    tail = enc.encode_ordinary(", which is 5 more than 7. The end.")
    extra = CopyImplant(vocab)(torch.tensor([head + tail]))[0]
    assert torch.count_nonzero(extra[len(head) + 1:]) == 0


def test_uses_the_latest_tool_result(setup):
    enc, vocab, host = setup
    model = WithImplant(host, CopyImplant(vocab))
    assert write(model, enc, prompt(1234) + "1234. " + prompt(987654), 4).startswith("987654")


def test_evaluation_arms_end_to_end(setup, monkeypatch):
    enc, _, host = setup
    from _tools import build_default_tool_registry
    from experiments.copy_implant.evaluate import run, same_number

    class Tok:  # the stand-in vocabulary has no special tokens, so borrow ordinary ids
        encode = staticmethod(enc.encode_ordinary)
        encode_reply = encode
        clean_result = staticmethod(lambda text: text)
        decode = staticmethod(enc.decode)
        encode_special = staticmethod(lambda name: [0])

    report = run(host, Tok, build_default_tool_registry(), "cpu", n=10, batch=5, steps=14)
    assert report["correct"]["implant"] == 10 and report["silent_on_ordinary_prompts"]
    assert max(v for k, v in report["correct"].items() if k != "implant") <= 1
    assert same_number("1,138,712.", 1138712) and not same_number("113,232,912", 1138712) and not same_number("none", 5)
