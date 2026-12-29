"""
Fit a conversation and its reply into the model's context window.

services/inference/src/context_window.py is a copy of this file, because the two
are deployed separately. tests/test_modal_serving.py checks that they match.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable


@dataclass(frozen=True)
class ReplyPlan:
    prompt: int    # most tokens the conversation may use
    answer: int    # tokens kept free for the answer
    thinking: int  # tokens for <think>...</think>; 0 means it shares the answer's
    tool: int      # tokens for the results of the tools the model calls


def _share(room: int, answer: int, thinking: int) -> tuple[int, int]:
    """Fit both budgets in room. If they are too big, the answer keeps at least half."""
    room = max(1, room)
    if not thinking:
        return min(answer, room), 0
    if answer + thinking > room:
        answer = min(answer, max(room - room // 2, room - thinking))
        thinking = room - answer
    return answer, thinking


def plan_reply(
    context_len: int, *, answer: int, thinking: int = 0, overhead: int = 0, tool_calls: int = 1
) -> ReplyPlan:
    """Decide how much of the context a long conversation may fill.

    In a small context the reply is promised a quarter of it, or half in thinking
    mode. grow_reply then hands it whatever the conversation leaves unused.
    tool_calls is how many calls the model may make itself; their results share at
    most a quarter.
    """
    answer, thinking = _share(context_len // (2 if thinking else 4), answer, thinking)
    tool = min(1024 * tool_calls, context_len * min(tool_calls, 2) // 8)
    prompt = max(1, context_len - answer - thinking - tool - overhead)
    return ReplyPlan(prompt=prompt, answer=answer, thinking=thinking, tool=tool)


def grow_reply(
    plan: ReplyPlan, context_len: int, *, used: int, answer: int, thinking: int = 0
) -> ReplyPlan:
    """Raise the budgets towards the requested ones, now that the prompt size is known."""
    answer, thinking = _share(context_len - used - plan.tool, answer, thinking)
    return replace(plan, answer=answer, thinking=thinking)


def encode_prompt(
    messages: list[dict],
    *,
    system_prompt: str,
    encode: Callable[[str], list[int]],
    special: Callable[[str], int],
    max_tokens: int,
    encode_reply: Callable[[str], list[int]] | None = None,
) -> list[int]:
    """Encode the conversation, dropping the oldest whole messages if it is too long.

    The system prompt goes in front of the first user message that is kept, which
    is where the model saw it in training. The latest user message is always kept;
    if it does not fit even on its own, its middle is cut out.

    encode_reply encodes assistant messages, for checkpoints whose tool markers are
    special tokens. By default they are encoded like any other text.
    """
    prefix = system_prompt + "\n\n" if system_prompt else ""
    turns = [(m["role"], m.get("content") or "") for m in messages if m.get("role") in ("user", "assistant")]
    users = [i for i, (role, _) in enumerate(turns) if role == "user"]
    if users and prefix and turns[users[0]][1].startswith(prefix):
        turns[users[0]] = ("user", turns[users[0]][1][len(prefix):])

    def wrap(role: str, body: list[int]) -> list[int]:
        return [special(f"<|{role}_start|>"), *body, special(f"<|{role}_end|>")]

    encoders = {"user": encode, "assistant": encode_reply or encode}
    encoded = [wrap(role, encoders[role](text)) for role, text in turns]

    def render(start: int) -> list[int]:
        out = [special("<|bos|>")]
        for i in range(start, len(turns)):
            if i == first_user(start):
                out += wrap("user", encode(prefix + turns[i][1]))
            else:
                out += encoded[i]
        return out + [special("<|assistant_start|>")]

    def first_user(start: int) -> int | None:
        return next((i for i in users if i >= start), None)

    tokens = render(0)
    if len(tokens) <= max_tokens or not users:
        return tokens
    # Start later and later, always at a user message so no reply loses its question
    for start in users[1:]:
        tokens = render(start)
        if len(tokens) <= max_tokens:
            return tokens

    # Only the latest user message is left, and it is too long by itself
    last = users[-1]
    head = encode(prefix) if prefix else []
    body = encode(turns[last][1])
    tail = [t for turn in encoded[last + 1:] for t in turn]
    room = max(0, max_tokens - len(head) - len(tail) - 4)  # 4 marker tokens
    first = room - room // 2
    body = body[:first] + body[len(body) - room // 2:]
    return [special("<|bos|>"), *wrap("user", head + body), *tail, special("<|assistant_start|>")]
