"""
Decide which tools the server runs before the model writes, and put the results in
the reply.

A message with several parts gets one tool call for each part that needs one:
"Who is the CEO of Microsoft, and what is 18% of 2,400?" is a search and a sum.
The model has not been trained to do this by itself up to r6.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from _browse import find_urls, page_answer

MAX_PLANNED_CALLS = 3
MAX_SPLIT_CHARS = 1000
PREFACES = {
    "web_search": "I'll look that up for you. ",
    "calculator": "Let me calculate that. ",
    "open_page": "I'll read that page. ",
}

MAIN_POINTS = "main points"
# "What does this page say?" is no use as a search inside the page
_WHOLE_PAGE_RE = re.compile(
    r"^(?:please |can you |could you )*(?:what(?:'s| is| does| do)|summari[sz]e|sum up|read|open|explain|tell me about|tl;?dr)\b"
    r"[\w ']{0,20}\b(?:this|that|these|it|page|link|site|website|article|url)\b[\w ]{0,12}[?.!: ]*$",
    re.IGNORECASE,
)

Call = dict[str, Any]  # {"tool": ..., "arguments": {...}}, the format the model writes

# A new part starts after a sentence, or after "and"/"then"/"also" before a question or command word
_PART_RE = re.compile(
    r"(?<=[?!;\n])\s*|(?<=[^\d\s]\.)\s+|,?\s+(?:and\s+then|and\s+also|and|then|also)\s+"
    r"(?=(?:who|what|when|where|which|how|is|calculate|compute|find|search|look\s+up|tell|give|show)\b)",
    re.IGNORECASE,
)
# "the weather in Delhi and Mumbai" is two searches
_TWO_PLACES_RE = re.compile(
    r"^(?P<head>.*\b(?:weather|temperature|forecast|price)\b.*\b(?:in|of|for|between)\s+)"
    r"(?P<a>[\w. ]{2,30}?)\s+(?:and|or|vs\.?|versus)\s+(?P<b>[\w. ]{2,30}?)(?P<tail>\s+(?:today|now|right now|tomorrow))?$",
    re.IGNORECASE,
)
_ONE_PLACE = re.compile(r"\b(?:tobago|barbuda|herzegovina|nevis|principe|grenadines|caicos)$", re.IGNORECASE)


def split_parts(text: str) -> list[str]:
    parts = []
    for part in _PART_RE.split(text):
        part = part.strip(" ,.?!;\n")
        pair = _TWO_PLACES_RE.match(part)
        if pair and not _ONE_PLACE.search(pair["b"]):
            head = re.sub(r"\bbetween(\s+)$", r"in\1", pair["head"])
            parts += [head + pair[name] + (pair["tail"] or "") for name in ("a", "b")]
        elif part:
            parts.append(part)
    return parts


def search_call(query: str) -> Call:
    return {"arguments": {"query": query, "top_k": 1}, "tool": "web_search"}


def open_calls(text: str) -> list[Call]:
    """One call for each link in a message, up to two. More links are pasted text, not a request."""
    urls = find_urls(text)
    if not 1 <= len(urls) <= 2:
        return []
    question = text
    for url in urls:
        question = question.replace(url, " ")
    question = " ".join(question.split())[:300]
    find = MAIN_POINTS if len(question.split()) <= 3 or _WHOLE_PAGE_RE.search(question) else question
    return [{"arguments": {"find": find, "url": url}, "tool": "open_page"} for url in urls]


def calculator_call(expression: str) -> Call:
    return {"arguments": {"expression": expression}, "tool": "calculator"}


def plan_calls(text: str, classify: Callable[[str], Call | None]) -> list[Call]:
    """The calls for a message, in the order of its parts. classify handles one part."""
    calls: list[Call] = []
    if len(text) > MAX_SPLIT_CHARS:  # pasted text, not a list of questions
        whole = classify(text)
        return [whole] if whole else []
    for part in split_parts(text):
        call = classify(part)
        if call and call not in calls:
            calls.append(call)
    if len(calls) < 2:  # one part or none: the whole message says more than its pieces
        whole = classify(text)
        return [whole] if whole else calls
    return calls[:MAX_PLANNED_CALLS]


def calculation_text(expression: str, value: Any) -> str:
    """The finished sum. The model often miscopies long numbers, so the server writes it."""
    percent = re.fullmatch(r"percent\(([\d.]+),([\d.]+)\)", expression)
    left = f"{percent[2]}% of {percent[1]}" if percent else expression.replace("*", "×")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{left} = {value:,}"


def forced_reply(calls: list[Call], execute: Callable[[str, dict], Any], clean: Callable[[str], str]) -> str:
    """Run the calls and write the start of the reply: each call with its result, then the findings.

    clean must make tool markers harmless, because pages and questions can contain them.
    """
    def run(call: Call):
        try:
            return execute(call["tool"], call["arguments"])
        except Exception as exc:
            return exc

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        results = list(pool.map(run, calls))

    text, findings = "", []
    for call, result in zip(calls, results):
        failed = isinstance(result, Exception)
        payload = json.dumps({"error": str(result)[:500]}) if failed else result.to_payload()[:4096]
        text = text or PREFACES[call["tool"]]
        text += (
            "<|python_start|>" + json.dumps(call, separators=(",", ":")).replace("<|", "\\u003c|") + "<|python_end|>"
            + "<|output_start|>" + clean(payload) + "<|output_end|>\n"
        )
        findings.append(clean(_finding(call, {} if failed else getattr(result, "output", None) or {})))

    if calls[0]["tool"] == "open_page":
        return text + "\n\n".join(findings) + "\n\n"
    if len(calls) > 1:
        return text + "Here's what I found:\n\n" + "".join(f"- {finding}\n" for finding in findings) + "\n"
    return text + ("Here's what I found: " if calls[0]["tool"] == "web_search" else "") + findings[0] + "\n\n"


def shorten(text: str, limit: int = 600) -> str:
    """At most limit characters, cut after a whole sentence, or else after a whole word."""
    text = text.strip()
    if len(text) <= limit:
        return text
    ends = [m.end() for m in re.finditer(r"[.!?।](?=\s)", text[:limit + 1]) if m.end() >= limit // 3]
    return text[:ends[-1]] if ends else text[:limit].rsplit(None, 1)[0] + "…"


def say_call(call: Call, output: dict) -> str:
    """The result of a call the model made itself, in words. Empty for a call that makes no sense."""
    arguments = call["arguments"]
    if call["tool"] == "web_search" and isinstance(arguments.get("query"), str):
        return "Here's what I found: " + _finding(call, output) + "\n\n"
    if call["tool"] == "calculator" and isinstance(arguments.get("expression"), str) and output.get("value") is not None:
        return _finding(call, output) + "\n\n"
    return ""


def _finding(call: Call, output: dict) -> str:
    """What a result says, in words. A tool that failed says so, or the model makes up an answer."""
    if call["tool"] == "web_search":
        snippet = shorten((output.get("results") or [{}])[0].get("snippet") or "")
        query = call["arguments"]["query"]
        return snippet or f'no results for "{query}".'
    if call["tool"] == "open_page":
        return page_answer(output, most=2 if call["arguments"]["find"] == MAIN_POINTS else 1) if output.get("passages") else f"I couldn't open {call['arguments']['url']}."
    expression, value = call["arguments"]["expression"], output.get("value")
    if value is None:
        return f"I couldn't calculate {expression}."
    return calculation_text(expression, value)
