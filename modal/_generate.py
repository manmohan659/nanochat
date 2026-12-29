"""
Generate one assistant reply with a KV cache.

Thinking and the answer have separate budgets. When the thinking budget runs out,
the <think> block is closed for the model so that it still writes its answer.
"""
from __future__ import annotations

from typing import Callable, Iterator

import torch

from _model import KVCache

OPEN_THINK_TAG = "<think>"
CLOSE_THINK_TAG = "</think>"
CLOSE_THINK = "\n" + CLOSE_THINK_TAG + "\n\n"

# Up to r6 the SFT data stored tool markers as ordinary text, which BPE can split in
# several ways, so markers are searched for in the decoded text and not by token id.
# That also finds the special tokens newer checkpoints use, which decode to the same text.
TOOL_START, TOOL_END = "<|python_start|>", "<|python_end|>"
RESULT_START, RESULT_END = "<|output_start|>", "<|output_end|>"


def sample(logits, temperature: float, top_k: int) -> int:
    """Pick the next token from logits of shape (vocab,)."""
    if temperature <= 0:
        return int(logits.argmax())
    logits = logits / temperature
    if top_k > 0:
        kth = torch.topk(logits, min(top_k, logits.size(-1))).values[-1]
        logits = logits.masked_fill(logits < kth, float("-inf"))
    return int(torch.multinomial(torch.softmax(logits, dim=-1), num_samples=1))


@torch.no_grad()
def generate_reply(
    model,
    tokenizer,
    tokens: list[int],
    *,
    context_len: int,
    answer_budget: int,
    answer_reserve: int,
    thinking_budget: int,
    tool_budget: int,
    temperature: float,
    top_k: int,
    stop_ids: set[int],
    run_tool: Callable[[str], str],
    tool_used: bool = False,
) -> Iterator[tuple[str, str]]:
    """Yield ("text", piece) as the reply grows, then one ("done", reason).

    Reasons: "stop" (the model ended its turn), "length" (answer budget spent),
    "context" (context window full), "tool_loop" (the model began to repeat tool
    markers after a tool result). Tool results are not counted in either budget.

    answer_budget is the most the answer may use. answer_reserve is the part that
    a long tool result must leave free; the answer also gets what is left over.
    """
    device = next(model.parameters()).device
    close_ids = tokenizer.encode(CLOSE_THINK)
    reserve = answer_reserve + thinking_budget + len(close_ids)
    capacity = min(context_len, len(tokens) + answer_budget + thinking_budget + len(close_ids) + tool_budget)
    cache = KVCache(capacity)

    def feed(ids: list[int]):
        idx = torch.tensor([ids], dtype=torch.long, device=device)
        return model(idx, kv_cache=cache, last_only=True)[0, -1]

    def decode(ids: list[int]) -> str:
        try:
            return tokenizer.decode(ids)
        except Exception:
            return ""

    logits = feed(tokens)
    text = ""              # the reply so far
    thinking = False       # inside an open <think> block
    answer_used = thinking_used = 0
    closed_for_model = False
    scan_from = 0          # where in text to look for repeated tool markers
    since_tool = 0         # tokens sampled since the tool result

    while True:
        if answer_used >= answer_budget:
            yield "done", "length"
            return
        if cache.pos >= capacity:
            yield "done", "context"
            return

        token = sample(logits, temperature, top_k)
        if token in stop_ids:
            yield "done", "stop"
            return

        if thinking and thinking_budget:
            thinking_used += 1
        else:
            answer_used += 1
        piece = decode([token])
        text += piece
        if piece:
            yield "text", piece
        logits = feed([token])
        thinking = text.rfind(OPEN_THINK_TAG) > text.rfind(CLOSE_THINK_TAG)

        if thinking and thinking_budget and thinking_used >= thinking_budget:
            if cache.pos + len(close_ids) > capacity:
                yield "done", "context"
                return
            logits = feed(close_ids)
            if closed_for_model:  # it reopened <think>: bound this by the answer budget
                answer_used += len(close_ids)
            closed_for_model = True
            text += CLOSE_THINK
            thinking = False
            yield "text", CLOSE_THINK

        if not tool_used:
            start = text.rfind(TOOL_START)
            end = text.find(TOOL_END, start + len(TOOL_START)) if start >= 0 else -1
            if end < 0:
                continue
            tool_used = True
            result = run_tool(text[start + len(TOOL_START):end])
            # Keep the rest of the reply's budget free: shorten a result that is too long
            opening, closing = tokenizer.encode_reply(RESULT_START), tokenizer.encode_reply(RESULT_END)
            remaining = max(0, reserve - answer_used - thinking_used)
            room = capacity - cache.pos - remaining - len(opening) - len(closing)
            body = tokenizer.encode(result)[:max(0, room)]
            result_ids = opening + body + closing
            if cache.pos + len(result_ids) > capacity:
                yield "done", "context"
                return
            logits = feed(result_ids)
            piece = decode(result_ids)
            text += piece
            scan_from = len(text)
            yield "text", piece
        else:
            # After a tool result the model can loop and write fake tool blocks. End there.
            since_tool += 1
            if since_tool > 6 and any(
                marker in text[scan_from:] for marker in (RESULT_START, RESULT_END, TOOL_START, TOOL_END)
            ):
                yield "done", "tool_loop"
                return
