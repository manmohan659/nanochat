"""Sign-in and session limits are counted per visitor, not per proxy."""
from __future__ import annotations

import pytest

from src.config import get_settings

KEY = {"X-Internal-API-Key": "test-internal-key"}
REFRESH = {"token": "junk"}


@pytest.fixture
def proxy_header(monkeypatch):
    def use(name: str) -> None:
        monkeypatch.setenv("CLIENT_IP_HEADER", name)
        get_settings.cache_clear()

    yield use
    monkeypatch.undo()
    get_settings.cache_clear()


async def _starts(client, headers, n=11) -> list[int]:
    # Without a PKCE challenge the route answers 400, after the limit has counted it
    return [(await client.get("/auth/google", headers=headers)).status_code for _ in range(n)]


@pytest.mark.asyncio
async def test_one_visitor_cannot_use_up_sign_in_for_others(client, proxy_header):
    proxy_header("x-real-ip")
    assert (await _starts(client, {"X-Real-IP": "203.0.113.1"}))[-1] == 429
    assert (await _starts(client, {"X-Real-IP": "203.0.113.2"}, 1)) == [400]


@pytest.mark.asyncio
async def test_address_written_by_the_caller_is_ignored(client, proxy_header):
    proxy_header("x-forwarded-for")
    codes = [
        (await client.get("/auth/google", headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.1"})).status_code
        for i in range(11)
    ]
    assert codes[-1] == 429


@pytest.mark.asyncio
async def test_header_is_not_trusted_unless_configured(client):
    codes = [(await client.get("/auth/google", headers={"X-Real-IP": f"203.0.113.{i}"})).status_code for i in range(11)]
    assert codes[-1] == 429


@pytest.mark.asyncio
async def test_railway_header_is_used_by_default_there(client, monkeypatch):
    monkeypatch.setenv("RAILWAY_PROJECT_ID", "p")
    get_settings.cache_clear()
    try:
        assert (await _starts(client, {"X-Real-IP": "203.0.113.1"}))[-1] == 429
        assert (await _starts(client, {"X-Real-IP": "203.0.113.2"}, 1)) == [400]
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_ipv6_visitor_cannot_rotate_within_its_network(client, proxy_header):
    proxy_header("x-real-ip")
    codes = [(await client.get("/auth/google", headers={"X-Real-IP": f"2001:db8::{i}"})).status_code for i in range(11)]
    assert codes[-1] == 429


@pytest.mark.asyncio
async def test_refresh_is_counted_for_the_visitor_behind_the_frontend(client):
    async def refresh(ip):
        return (await client.post("/auth/refresh", json=REFRESH, headers={**KEY, "X-Client-IP": ip})).status_code

    assert [await refresh("203.0.113.1") for _ in range(31)][-1] == 429
    assert await refresh("203.0.113.2") == 401
