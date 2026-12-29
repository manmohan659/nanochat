"""Reply budgets and history limits sent to the inference service."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from src.config import get_settings
from src.models import Conversation, Message
from src.routes.messages import _SYS_DEFAULT, _SYS_THINK
from src.services.conversation_service import build_history_for_inference

from .conftest import stub_auth_validate


async def _send(app, client, user, body: dict) -> dict:
    """Send one message and return the payload the inference service received."""
    stub_auth_validate(respx.mock, user)
    headers = {"Authorization": "Bearer valid-token"}
    captured: dict = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, content=b'data: {"token":"ok"}\n\ndata: {"done":true}\n\n')

    convo_id = (await client.post("/api/conversations", json={}, headers=headers)).json()["id"]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as inference:
        app.state.inference_http_client = inference
        resp = await client.post(f"/api/conversations/{convo_id}/messages", json=body, headers=headers)
    assert resp.status_code == 200
    return captured


@pytest.mark.asyncio
@respx.mock
async def test_thinking_gets_its_own_budget(app, client, seeded_user):
    payload = await _send(app, client, seeded_user, {"content": "hi", "thinking_mode": True})
    settings = get_settings()
    assert payload["max_tokens"] == settings.inference_default_max_tokens == 2048
    assert payload["thinking_max_tokens"] == settings.inference_thinking_max_tokens == 4096
    assert payload["system_prompt"] == _SYS_THINK
    assert payload["messages"][0]["content"] == f"{_SYS_THINK}\n\nhi"


@pytest.mark.asyncio
@respx.mock
async def test_direct_mode_has_only_the_answer_budget(app, client, seeded_user):
    payload = await _send(app, client, seeded_user, {"content": "hi"})
    assert payload["max_tokens"] == 2048
    assert "thinking_max_tokens" not in payload
    assert payload["system_prompt"] == _SYS_DEFAULT


async def _history(session_factory, user, contents: list[tuple[str, str]]) -> list[dict]:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    async with session_factory() as session:
        convo = Conversation(user_id=uuid.UUID(user["id"]), title="t", model_tag="default")
        session.add(convo)
        await session.flush()
        for i, (role, content) in enumerate(contents):
            session.add(
                Message(conversation_id=convo.id, role=role, content=content, created_at=start + timedelta(seconds=i))
            )
        await session.commit()
        return await build_history_for_inference(session, conversation_id=convo.id)


@pytest.mark.asyncio
async def test_history_longer_than_the_old_limits_is_kept(session_factory, seeded_user):
    # 81 messages and about 16,000 characters: over both old limits (50 and 6,000)
    contents = [("user" if i % 2 == 0 else "assistant", f"{i} " + "x" * 200) for i in range(81)]
    history = await _history(session_factory, seeded_user, contents)
    assert [(m["role"], m["content"]) for m in history] == contents


@pytest.mark.asyncio
async def test_history_is_trimmed_by_whole_messages_from_a_user_message(session_factory, seeded_user, monkeypatch):
    monkeypatch.setenv("MAX_TOKEN_BUDGET", "1000")
    get_settings.cache_clear()
    # About 250 tokens each: the newest three fit, plus none of the fourth
    contents = [("user" if i % 2 == 0 else "assistant", f"{i} " + "x" * 1000) for i in range(9)]
    history = await _history(session_factory, seeded_user, contents)
    assert [(m["role"], m["content"]) for m in history] == contents[6:]

    # Room for two would start with a reply whose question is gone, so it is dropped too
    monkeypatch.setenv("MAX_TOKEN_BUDGET", "600")
    get_settings.cache_clear()
    history = await _history(session_factory, seeded_user, contents)
    assert [(m["role"], m["content"]) for m in history] == contents[8:]


@pytest.mark.asyncio
async def test_newest_message_is_sent_even_if_over_budget(session_factory, seeded_user, monkeypatch):
    monkeypatch.setenv("MAX_TOKEN_BUDGET", "10")
    get_settings.cache_clear()
    history = await _history(session_factory, seeded_user, [("user", "old"), ("user", "y" * 500)])
    assert [m["content"] for m in history] == ["y" * 500]
