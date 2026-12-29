"""
Does the copy circuit fix r6's miscopied calculator results? Builds the same token sequence that
modal/serve.py builds for a calculator question, then lets the model write the answer under each arm.
"""
import json
import random
import re
import time
from decimal import Decimal, InvalidOperation

import torch

from experiments.copy_implant.implant import CopyImplant

SYSTEM = ("You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
          "You have access to tools: use web_search for facts that may change over time or "
          "require current information, and use calculator for arithmetic. Otherwise answer directly and concisely.")
ORDINARY = ["Who are you?", "Write a haiku about rain.", "Explain overfitting in one sentence.", "Name three Indian spices.",
            "What does HTTP stand for?", "Give me a tip for learning Python.", "Is the sky blue at night?", "Translate 'good morning' to Hindi."]
# host: production sampling. host_greedy: is it only sampling noise? host_no_comma: does "1,138,712" cause it?
# (numbers are split into pairs of digits, so adding commas means regrouping every pair)
# shifted: the same circuit pointed one token too far. It must do badly, or the test proves nothing.
ARMS = ["host", "host_greedy", "host_no_comma", "implant", "shifted"]
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?(?:e[+-]?\d+)?")


def problems(n, seed=0):
    rng, out, seen = random.Random(seed), [], set()
    while len(out) < n:
        digits = 1 + len(out) % 5
        a, b = (rng.randrange(10 ** (digits - 1), 10 ** digits) for _ in range(2))
        op = rng.choice("**+-/")
        if (a, op, b) not in seen:
            seen.add((a, op, b))
            out.append(f"{a} {op} {b}")
    return out


def same_number(reply, value):
    m = NUMBER.search(reply)
    try:
        return bool(m) and Decimal(m.group().replace(",", "")) == Decimal(str(value))
    except InvalidOperation:
        return False


def chat_ids(tok, user):
    special = lambda name: tok.encode_special(name)
    return special("<|bos|>") + special("<|user_start|>") + tok.encode(SYSTEM + "\n\n" + user) + special("<|user_end|>") + special("<|assistant_start|>")


def calculator_ids(tok, registry, expression):
    result = registry.execute("calculator", {"expression": expression})
    call = json.dumps({"arguments": {"expression": expression}, "tool": "calculator"}, separators=(",", ":"))
    forced = ("Let me calculate that. <|python_start|>" + call + "<|python_end|><|output_start|>" + tok.clean_result(result.to_payload())
              + "<|output_end|>\nThe result is ")
    return chat_ids(tok, f"What is {expression}?") + tok.encode_reply(forced), result.output["value"]


@torch.no_grad()
def generate(host, implant, rows, steps, temperature, banned, stop_ids, seed, device):
    """Right-padded batch without a cache, like production. Causal attention makes the padding harmless."""
    rng = torch.Generator(device=device).manual_seed(seed)
    lengths = torch.tensor([len(r) for r in rows], device=device)
    ids = torch.zeros(len(rows), int(lengths.max()) + steps, dtype=torch.long, device=device)
    for i, r in enumerate(rows):
        ids[i, :len(r)] = torch.tensor(r, device=device)
    here = torch.arange(len(rows), device=device)
    done, out = torch.zeros(len(rows), dtype=torch.bool, device=device), [[] for _ in rows]
    for _ in range(steps):
        seq = ids[:, :int(lengths.max())]
        logits = host(seq)[here, lengths - 1]
        if implant is not None:
            logits = logits + implant(seq)[here, lengths - 1].to(logits.dtype)
        if banned:
            logits[:, banned] = float("-inf")
        if temperature == 0:
            nxt = logits.argmax(-1)
        else:
            logits = logits / temperature
            logits[logits < torch.topk(logits, 50).values[:, [-1]]] = float("-inf")
            nxt = torch.multinomial(torch.softmax(logits, -1), 1, generator=rng)[:, 0]
        done |= torch.isin(nxt, stop_ids)
        for i in range(len(rows)):
            if not done[i]:
                out[i].append(int(nxt[i]))
        if done.all():
            break
        ids[here, lengths] = nxt
        lengths = lengths + 1
    return out


def run(host, tok, registry, device, n=120, batch=40, steps=20, arms=ARMS):
    vocab = [tok.decode([i]) for i in range(host.config.vocab_size)]
    implants = {"implant": CopyImplant(vocab).to(device), "shifted": CopyImplant(vocab, pointer_shift=1).to(device)}
    missing = implants["implant"].missing_pieces()
    if missing:
        raise SystemExit(f"This tokenizer has no token for {missing}, so the circuit cannot fire.")
    commas = [i for i, s in enumerate(vocab) if s and set(s) == {","}]
    stop = torch.tensor(tok.encode_special("<|assistant_end|>") + tok.encode_special("<|bos|>"), device=device)
    items = [(e, *calculator_ids(tok, registry, e)) for e in problems(n)]
    items.sort(key=lambda it: len(it[1]))
    rows, seconds = [], {}
    for arm in arms:
        start = time.time()
        for b in range(0, len(items), batch):
            part = items[b:b + batch]
            replies = generate(host, implants.get(arm), [it[1] for it in part], steps, 0 if arm == "host_greedy" else 0.8,
                               commas if arm == "host_no_comma" else [], stop, b, device)
            for (expression, _, value), reply in zip(part, replies):
                text = tok.decode(reply)
                rows.append({"arm": arm, "expression": expression, "value": value, "reply": text, "correct": same_number(text, value)})
        seconds[arm] = round(time.time() - start, 1)
    with torch.no_grad():  # ordinary questions: the circuit must add exactly nothing
        silent = all(int(torch.count_nonzero(implants["implant"](torch.tensor([chat_ids(tok, q)], device=device)))) == 0 for q in ORDINARY)
    correct = {arm: sum(r["correct"] for r in rows if r["arm"] == arm) for arm in arms}
    return {"n": n, "correct": correct, "seconds": seconds, "silent_on_ordinary_prompts": silent, "rows": rows}
