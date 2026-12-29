from __future__ import annotations

import asyncio
import json

import httpx
import pytest

import main
from config import Settings

TOKEN = 'data: {"token": "Add the diced shallots", "gpu": 0}\n\n'
DONE = 'data: {"done": true, "finish_reason": "stop"}\n\n'


def _proxy(monkeypatch, chunks: list[str], error: Exception | None = None) -> list[dict]:
    async def body():
        for chunk in chunks:
            yield chunk.encode()
        if error is not None:
            raise error

    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body()))
    client = httpx.AsyncClient
    monkeypatch.setattr(main.httpx, "AsyncClient", lambda **kwargs: client(transport=transport, **kwargs))
    settings = Settings(upstream_generate_url="https://example.test/generate", demo_fallback_enabled=True)
    request = main.GenerateRequest(messages=[main.ChatMessage(role="user", content="recipe")])

    async def collect() -> str:
        return "".join([chunk async for chunk in main.proxy_upstream_generate(request, settings)])

    events = []
    for line in asyncio.run(collect()).splitlines():
        try:
            events.append(json.loads(line.removeprefix("data:")))
        except ValueError:
            continue  # blank line, or an event cut in half
    return events


@pytest.mark.parametrize("error", [httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("closed"), None])
@pytest.mark.parametrize("cut", ["", 'data: {"tok'])
def test_broken_stream_ends_the_reply_without_demo_text(monkeypatch, error, cut) -> None:
    chunks = [TOKEN, cut] if cut else [TOKEN]
    assert _proxy(monkeypatch, chunks, error) == [
        {"token": "Add the diced shallots", "gpu": 0},
        {"error": "upstream_stream_interrupted"},
        {"done": True, "finish_reason": "interrupted"},
    ]


def test_complete_stream_is_passed_on_unchanged(monkeypatch) -> None:
    events = _proxy(monkeypatch, [TOKEN, DONE[:9], DONE[9:]])
    assert [e.get("finish_reason") for e in events] == [None, "stop"]


def test_failure_before_the_first_token_still_uses_the_demo_reply(monkeypatch) -> None:
    events = _proxy(monkeypatch, [], httpx.ReadTimeout("slow"))
    assert events[0]["gpu"] == "fallback"
