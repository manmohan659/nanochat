"""
For checkpoints trained with upstream nanochat's data only, such as the March chat model.

They know one tool, a calculator inside the sentence: "He has 12-5=" <expression> <result> "7 apples".
The model writes the number itself, and ends such answers with "#### 7".
They never saw JSON calls, <think> blocks or a system prompt, so they get none. Told who it is in front of
every question, March wrote about itself in emails and sums. Never told, it named Google Brain as its
maker. So it is told only when somebody asks or says hello.
"""
from __future__ import annotations

import re

_BLOCK_RX = re.compile(r"<\|python_start\|>.*?<\|python_end\|>|<\|output_start\|>.*?<\|output_end\|>|<think>.*?</think>", re.S)
_LOOKUP_RX = re.compile(r"I'll look that up for you\. ?|Let me calculate that\. ?|I'll read that page\. ?")
# What chat-api says about the assistant, its tools and thinking. The time may follow.
_TOOL_TALK_RX = re.compile(r"(You are samosaChaat[^.]*\.)? ?You have access to tools:.*?(?:directly and concisely\.|after the closing tag\.)", re.S)
_COUNT_RX = re.compile(r"""\s*(['"])([\w ]{1,100})\1\.count\((['"])(\w{1,20})\3\)\s*""")


def without_tools(text: str) -> str:
    """The reply as its reader sees it: no calls, results or thoughts."""
    if "<|" not in text and "<think>" not in text:
        return text
    return _LOOKUP_RX.sub("", _BLOCK_RX.sub("", text)).lstrip()


def plain_chat(system_prompt: str, messages: list[dict]) -> tuple[str, list[dict]]:
    """The system prompt and messages without anything about tools."""
    from _query_classifier import _is_identity_or_meta

    asked = next((m.get("content") or "" for m in reversed(messages) if isinstance(m, dict) and m.get("role") == "user"), "")
    asks_who = _is_identity_or_meta(asked.removeprefix(system_prompt + "\n\n").strip()[:2000])
    short = _TOOL_TALK_RX.sub(lambda m: (m[1] or "") if asks_who else "", system_prompt).strip()
    out, first = [], True
    for m in messages:
        if isinstance(m, dict) and m.get("role") == "assistant":
            m = {**m, "content": without_tools(m.get("content") or "")}
        elif isinstance(m, dict) and m.get("role") == "user" and first:
            first = False
            content = m.get("content") or ""
            if system_prompt and content.startswith(system_prompt + "\n\n"):
                rest = content[len(system_prompt) + 2:]
                m = {**m, "content": f"{short}\n\n{rest}" if short else rest}
        out.append(m)
    return short, out


def python_sum(expression: str) -> str:
    """The value of a sum as upstream wrote it, or nothing if it is not one."""
    from _tools import CalculatorTool

    count = _COUNT_RX.fullmatch(expression)
    if count:
        return str(count[2].count(count[4]))
    try:
        result = CalculatorTool().run({"expression": expression.replace(",", "")})
        value = result.output.get("value") if result.success else None
    except Exception:
        return ""
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 6)
    return "" if value is None else str(value)
