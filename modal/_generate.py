"""
Generate one assistant reply with a KV cache.

Thinking and the answer have separate budgets. When the thinking budget runs out,
the <think> block is closed for the model so that it still writes its answer.

The model can work in steps: call a tool, read the result, call another, then answer.
max_tool_calls limits the steps, and a call it already made is refused, so it cannot
circle. After a refusal it gets one chance to answer from what it has.
"""
from __future__ import annotations

import codecs
import json
import re
from collections import deque
from itertools import takewhile
from typing import Callable, Iterable, Iterator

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

# In upstream's format: sums in one reply, and the longest one, before the text is shown again
MAX_SUMS, HIDDEN_LIMIT = 24, 100

NO_CALLS_LEFT = "No tool calls left. Answer from the results above."
REPEATED_CALL = "You already made this call. Use its result above."


# A sentence this long, written word for word this many times, means the model is circling.
# Code may repeat a line more often, but not endlessly: replies also open a fence and never close it.
REPEAT_CHARS, REPEAT_LIMIT, REPEAT_LIMIT_IN_CODE = 30, 3, 8
GROUP_LIMIT, GROUP_LIMIT_IN_CODE = 12, 24
# A table of 24 rows or more that starts six times or more, on average, with the same first cell
TABLE_ROWS, TABLE_REPEATS = 24, 6


def is_circling(text: str) -> bool:
    """Whether the line that was just finished repeats earlier ones. Table rows may repeat."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    last = lines[-1] if lines else ""
    in_code = text.count("```") % 2
    # A group of up to six lines, however short, again and again: "- India: 10 trees" / "- Nepal: 10 trees"
    times = GROUP_LIMIT_IN_CODE if in_code else GROUP_LIMIT
    for size in range(1, 7):
        group = lines[-size:]
        if lines[-size * times:] == group * times and re.search(r"[^\W_]", "".join(group)):
            return True
    if last.startswith("|") and not in_code:
        rows = list(takewhile(lambda line: line.startswith("|"), reversed(lines)))
        first_cells = {row.strip("|").split("|")[0].strip() for row in rows}
        return len(rows) >= TABLE_ROWS and len(first_cells) * TABLE_REPEATS <= len(rows)
    if len(last) < REPEAT_CHARS or last.startswith("|"):
        return False
    return lines.count(last) >= (REPEAT_LIMIT_IN_CODE if in_code else REPEAT_LIMIT)


# The same few characters over and over inside one line, as in "+175+175+175"
_STUTTER_RE = re.compile(r"(.{3,40}?)\1{24,}$")


def is_stuttering(text: str) -> bool:
    """Whether the end of the line being written is one short piece, 25 times. Rules such as ----- may be long."""
    match = _STUTTER_RE.search(text[text.rfind("\n") + 1:][-1200:])
    return bool(match and len(set(match[1])) > 1 and re.search(r"[^\W_]", match[1]))


def call_key(payload: str) -> str:
    """The same for two calls that differ only in JSON layout."""
    try:
        return json.dumps(json.loads(payload), sort_keys=True)
    except ValueError:
        return payload.strip()


def sample(logits, temperature: float, top_k: int, min_p: float = 0.0, repeat_penalty: float = 1.0,
           recent: Iterable[int] = ()) -> int:
    """Pick the next token from logits of shape (vocab,).

    min_p drops tokens less likely than that share of the likeliest one: a small model does not
    recover from one absurd word. repeat_penalty makes the recent tokens less likely."""
    if repeat_penalty != 1.0 and recent:
        ids = torch.tensor(sorted(set(recent)), device=logits.device)
        seen = logits[ids]
        logits = logits.clone()
        logits[ids] = torch.where(seen > 0, seen / repeat_penalty, seen * repeat_penalty)
    if temperature <= 0:
        return int(logits.argmax())
    if min_p > 0:
        logits = logits.masked_fill(logits.softmax(-1) < min_p * logits.softmax(-1).max(), float("-inf"))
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
    max_tool_calls: int = 1,
    earlier_calls: Iterable[str] = (),
    min_p: float = 0.0,
    repeat_penalty: float = 1.0,
    say_result: Callable[[str], tuple[str, bool]] | None = None,
    python_sum: Callable[[str], str] | None = None,
) -> Iterator[tuple[str, str]]:
    """Yield ("text", piece) as the reply grows, then one ("done", reason).

    Reasons: "stop" (the model ended its turn), "length" (answer budget spent),
    "context" (context window full), "tool_loop" (the model began to repeat tool
    markers after a tool result, or wrote the same line three times). Circling
    while it thinks closes the <think> block instead, so that it still answers. Tool results are not counted in either budget.

    earlier_calls are the payloads of calls the prompt already holds with their
    results; they count towards max_tool_calls. With max_tool_calls=1 there is no
    second step, for checkpoints that never saw one in training; 0 allows no tools.

    say_result gives, for the payload of a call the model made in its answer, the result in
    words to add after it, and whether that is the end of the reply.

    python_sum works out a sum for checkpoints in upstream's tool format. Their calls and results
    are part of a sentence, so only the sentence around them is yielded.

    answer_budget is the most the answer may use. answer_reserve is the part that
    long tool results must leave free; the answer also gets what is left over.
    """
    device = next(model.parameters()).device
    close_ids = tokenizer.encode(CLOSE_THINK)
    reserve = answer_reserve + thinking_budget + len(close_ids)
    capacity = min(context_len, len(tokens) + answer_budget + thinking_budget + len(close_ids) + tool_budget)
    cache = KVCache(capacity)

    def feed(ids: list[int]):
        idx = torch.tensor([ids], dtype=torch.long, device=device)
        return model(idx, kv_cache=cache, last_only=True)[0, -1]

    def decode_bytes(ids: list[int]) -> bytes:
        try:
            return tokenizer.decode_bytes(ids)
        except Exception:
            return b""

    # One token can end in the middle of a character: Hindi letters take three bytes.
    # Keep the first bytes until the rest arrives, or the reader sees broken characters. Bytes that never become one are dropped.
    utf8 = codecs.getincrementaldecoder("utf-8")(errors="ignore")

    logits = feed(tokens)
    calls = [call_key(payload) for payload in earlier_calls]
    text = ""              # the reply since the last tool result
    thinking = False       # inside an open <think> block
    thinking_before = False  # the same, at the last tool result
    refused = False        # a call was refused, so the next one ends the reply
    answer_used = thinking_used = 0
    closed_for_model = False
    recent: deque[int] = deque(maxlen=256)
    written = 0            # tokens sampled in all
    hidden = 0             # tokens of a sum still kept from the reader, at most
    sums = 0
    held = ""              # line ends and #### of a sum, not shown yet
    since_tool = 0         # tokens sampled since the tool result

    while True:
        if answer_used >= answer_budget:
            yield "done", "length"
            return
        if cache.pos >= capacity:
            yield "done", "context"
            return

        token = sample(logits, temperature, top_k, min_p, repeat_penalty, recent)
        if token in stop_ids:
            if held.strip("\n# "):
                yield "text", held
            yield "done", "stop"
            return

        if thinking and thinking_budget:
            thinking_used += 1
        else:
            answer_used += 1
        piece = utf8.decode(decode_bytes([token]))
        text += piece
        if python_sum:
            if piece in (TOOL_START, RESULT_START):
                hidden = HIDDEN_LIMIT
            shown = piece if not hidden else ""
            hidden = 0 if piece in (TOOL_END, RESULT_END) else max(0, hidden - 1)
            # Its last line, "#### 7", is for a scoring script. A heading may start the same way.
            held += shown
            shown = ""
            if re.search(r"(?:^|\n)#### ?-?\$?\d[\d,.]*$", held):
                yield "done", "stop"
                return
            if not re.search(r"\n+#{0,4} ?$|^#{1,4} ?$", held):
                shown, held = held, ""
        else:
            shown = piece
        if shown:
            yield "text", shown
        logits = feed([token])
        if python_sum and piece == TOOL_END and sums < MAX_SUMS:
            sums += 1
            result = python_sum(text.rpartition(TOOL_START)[2].removesuffix(TOOL_END))
            ids = tokenizer.encode_reply(RESULT_START + result + RESULT_END) if result else []
            if ids and cache.pos + len(ids) <= capacity:
                logits = feed(ids)
        opened, closed = text.rfind(OPEN_THINK_TAG), text.rfind(CLOSE_THINK_TAG)
        thinking = thinking_before if opened == closed else opened > closed  # equal: neither is there

        written += 1
        recent.append(token)
        circling = "\n" in piece and is_circling(text) or written % 16 == 0 and is_stuttering(text)
        if circling and not thinking:
            yield "done", "tool_loop"
            return
        if thinking and thinking_budget and (circling or thinking_used >= thinking_budget):
            if cache.pos + len(close_ids) > capacity:
                yield "done", "context"
                return
            logits = feed(close_ids)
            if closed_for_model:  # it reopened <think>: bound this by the answer budget
                answer_used += len(close_ids)
            closed_for_model = True
            text += CLOSE_THINK
            thinking = False
            utf8.reset()
            yield "text", CLOSE_THINK

        if python_sum:
            continue

        if calls or not max_tool_calls:
            # After a tool result the model can loop and write fake tool blocks. End there.
            since_tool += 1
            fake = [RESULT_START, RESULT_END]
            if refused or max_tool_calls <= 1:
                fake += [TOOL_START, TOOL_END]
            if since_tool > 6 and any(marker in text for marker in fake):
                yield "done", "tool_loop"
                return
            if refused or max_tool_calls <= 1:
                continue

        start = text.rfind(TOOL_START)
        end = text.find(TOOL_END, start + len(TOOL_START)) if start >= 0 else -1
        if end < 0:
            continue
        payload = text[start + len(TOOL_START):end]
        key = call_key(payload)
        calls_left = max_tool_calls - len(calls)
        if calls_left <= 0 or key in calls:
            refused = True
            result = json.dumps({"error": REPEATED_CALL if key in calls else NO_CALLS_LEFT, "success": False})
        else:
            calls.append(key)
            result = run_tool(payload)
        # Keep the rest of the reply's budget free: shorten a result that is too long.
        # What is left for results is shared with the calls that may still come.
        opening, closing = tokenizer.encode_reply(RESULT_START), tokenizer.encode_reply(RESULT_END)
        remaining = max(0, reserve - answer_used - thinking_used)
        room = capacity - cache.pos - remaining - len(opening) - len(closing)
        body = tokenizer.encode(result)[:max(0, room // max(1, calls_left))]
        result_ids = opening + body + closing
        if cache.pos + len(result_ids) > capacity:
            yield "done", "context"
            return
        logits = feed(result_ids)
        utf8.reset()
        yield "text", decode_bytes(result_ids).decode("utf-8", errors="replace")
        text, since_tool, thinking_before = "", 0, thinking
        if say_result and not thinking:
            said, finished = say_result(payload)
            if said:
                yield "text", said
            if finished:
                yield "done", "stop"
                return
            said_ids = tokenizer.encode(said) if said else []
            if cache.pos + len(said_ids) > capacity:
                yield "done", "context"
                return
            if said_ids:
                logits = feed(said_ids)
