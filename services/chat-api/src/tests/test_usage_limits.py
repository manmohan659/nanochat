"""Usage limits on messages, conversations and request size."""
from __future__ import annotations

import asyncio
import json
import uuid

import httpx
import pytest
import respx
from fastapi import HTTPException

from src.config import get_settings
from src.services import usage_limits

from .conftest import stub_auth_validate

ALICE = {"Authorization": "Bearer alice-token"}
BOB = {"Authorization": "Bearer bob-token"}


@pytest.fixture(autouse=True)
def _slots():
    usage_limits.reset_slots()
    yield
    usage_limits.reset_slots()


@pytest.fixture(autouse=True)
def _mid_window(monkeypatch):
    # Hold the clock still, so that no window rolls over during a test
    monkeypatch.setattr(usage_limits.time, "time", lambda: 1_800_000_010)


def _limit(monkeypatch, **limits: int) -> None:
    for name, value in limits.items():
        monkeypatch.setenv(f"USAGE_{name.upper()}", str(value))
    get_settings.cache_clear()


@pytest.fixture
def calls(app):
    """Counts the requests that reach the inference service."""
    seen: list[dict] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, content=b'data: {"token":"ok"}\n\ndata: {"done":true}\n\n')

    app.state.inference_http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return seen


async def _conversation(client, headers=ALICE) -> str:
    return (await client.post("/api/conversations", json={}, headers=headers)).json()["id"]


async def _send(client, convo: str, headers=ALICE, **body) -> httpx.Response:
    return await client.post(
        f"/api/conversations/{convo}/messages", json={"content": "hi", **body}, headers=headers
    )


@pytest.mark.asyncio
@respx.mock
async def test_message_limit_is_per_user_and_stops_before_the_gpu(client, calls, seeded_user, other_user, monkeypatch):
    _limit(monkeypatch, messages_per_minute=2)
    stub_auth_validate(respx.mock, seeded_user, "alice-token")
    stub_auth_validate(respx.mock, other_user, "bob-token")
    convo = await _conversation(client)

    assert [(await _send(client, convo)).status_code for _ in range(3)] == [200, 200, 429]
    assert len(calls) == 2
    saved = (await client.get(f"/api/conversations/{convo}", headers=ALICE)).json()["messages"]
    assert len(saved) == 4  # the refused message is not stored

    limited = await _send(client, convo)
    assert limited.headers["retry-after"] == "50"
    assert "too quickly" in limited.json()["detail"]

    assert (await _send(client, await _conversation(client, BOB), BOB)).status_code == 200


@pytest.mark.asyncio
@respx.mock
async def test_deleting_or_regenerating_does_not_reset_the_daily_limit(client, calls, seeded_user, monkeypatch):
    _limit(monkeypatch, messages_per_day=2)
    stub_auth_validate(respx.mock, seeded_user, "alice-token")
    convo = await _conversation(client)
    assert (await _send(client, convo)).status_code == 200
    assert (await client.post(f"/api/conversations/{convo}/regenerate", json={}, headers=ALICE)).status_code == 200
    refused = await client.post(f"/api/conversations/{convo}/regenerate", json={}, headers=ALICE)
    assert refused.status_code == 429
    saved = (await client.get(f"/api/conversations/{convo}", headers=ALICE)).json()["messages"]
    assert [m["role"] for m in saved] == ["user", "assistant"]  # the old reply survives a refusal

    await client.delete(f"/api/conversations/{convo}", headers=ALICE)
    assert (await _send(client, await _conversation(client))).status_code == 429
    assert len(calls) == 2


@pytest.mark.asyncio
@respx.mock
async def test_total_limit_covers_all_users(client, calls, seeded_user, other_user, monkeypatch):
    _limit(monkeypatch, messages_per_day_total=1)
    stub_auth_validate(respx.mock, seeded_user, "alice-token")
    stub_auth_validate(respx.mock, other_user, "bob-token")
    assert (await _send(client, await _conversation(client))).status_code == 200
    assert (await _send(client, await _conversation(client, BOB), BOB)).status_code == 429

    _limit(monkeypatch, messages_per_day_total=0)
    assert (await _send(client, await _conversation(client))).status_code == 429
    assert len(calls) == 1


@pytest.mark.asyncio
@respx.mock
async def test_search_limit_leaves_normal_messages_working(client, calls, seeded_user, monkeypatch):
    _limit(monkeypatch, forced_searches_per_day=1, messages_per_day=3)
    stub_auth_validate(respx.mock, seeded_user, "alice-token")
    convo = await _conversation(client)
    assert (await _send(client, convo, force_web_search=True)).status_code == 200
    assert (await _send(client, convo, force_web_search=True)).status_code == 429
    # The refused search was not counted as a message, so two are left
    assert [(await _send(client, convo)).status_code for _ in range(3)] == [200, 200, 429]


@pytest.mark.asyncio
@respx.mock
async def test_concurrent_replies_are_limited_and_released(app, client, seeded_user, monkeypatch):
    _limit(monkeypatch, concurrent_replies=1)
    stub_auth_validate(respx.mock, seeded_user, "alice-token")
    started, finish = asyncio.Event(), asyncio.Event()

    async def handler(request: httpx.Request) -> httpx.Response:
        started.set()
        await finish.wait()
        return httpx.Response(200, content=b'data: {"token":"ok"}\n\ndata: {"done":true}\n\n')

    app.state.inference_http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    first_convo, second_convo = await _conversation(client), await _conversation(client)
    first = asyncio.create_task(_send(client, first_convo))
    await asyncio.wait_for(started.wait(), 5)
    assert (await _send(client, second_convo)).status_code == 429
    finish.set()
    assert (await first).status_code == 200
    assert (await _send(client, second_convo)).status_code == 200
    # A request that fails before streaming gives its slot back too
    assert (await _send(client, str(uuid.uuid4()))).status_code == 404
    assert (await _send(client, second_convo)).status_code == 200


@pytest.mark.asyncio
async def test_abandoned_slot_expires(monkeypatch):
    usage_limits.ReplySlot("u", 1)
    with pytest.raises(HTTPException):
        usage_limits.ReplySlot("u", 1)
    later = usage_limits.time.monotonic() + usage_limits.SLOT_MAX_SECONDS + 1
    monkeypatch.setattr(usage_limits.time, "monotonic", lambda: later)
    usage_limits.ReplySlot("u", 1)


@pytest.mark.asyncio
@respx.mock
async def test_new_conversations_are_limited(client, seeded_user, monkeypatch):
    _limit(monkeypatch, new_conversations_per_minute=2)
    stub_auth_validate(respx.mock, seeded_user, "alice-token")
    codes = [(await client.post("/api/conversations", json={}, headers=ALICE)).status_code for _ in range(3)]
    assert codes == [201, 201, 429]


@pytest.mark.asyncio
async def test_oversized_bodies_are_refused_with_or_without_a_declared_length(client):
    big = b"x" * 200_000

    async def chunks():
        for i in range(0, len(big), 10_000):
            yield big[i : i + 10_000]

    assert (await client.post("/api/conversations", content=big)).status_code == 413
    assert (await client.post("/api/conversations", content=chunks())).status_code == 413
    assert (await client.post("/api/conversations", content=b"{}")).status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("url,sent", [("https://x--generate.modal.run", True), ("http://inference.test", False)])
async def test_modal_credentials_go_only_to_modal(url, sent, monkeypatch):
    from src.services.inference_client import InferenceClient

    monkeypatch.setenv("INFERENCE_SERVICE_URL", url)
    monkeypatch.setenv("MODAL_PROXY_KEY", "wk-test")
    monkeypatch.setenv("MODAL_PROXY_SECRET", "ws-test")
    get_settings.cache_clear()
    seen: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers)
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        async with InferenceClient(http_client=http_client).stream_generate(messages=[]):
            pass
    assert (seen[0].get("modal-key") == "wk-test" and seen[0].get("modal-secret") == "ws-test") is sent
    assert ("modal-key" in seen[0]) is sent
