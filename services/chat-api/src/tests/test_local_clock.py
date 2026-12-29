"""Exercise the real request, stream and database boundary using a fake inference transport."""
import json
import uuid
from datetime import datetime

import httpx
import pytest
import respx

from src.routes import messages
from src.services.local_clock import depends_on_now, resolve
from .conftest import stub_auth_validate

HEADERS = {"Authorization": "Bearer valid-token"}


@pytest.mark.parametrize(("zone", "timestamp", "expected"), [
    ("America/Los_Angeles", "2027-01-01T00:00:00Z", "2026-12-31T16:00-08:00"),
    ("America/New_York", "2026-03-08T06:59:00Z", "2026-03-08T01:59-05:00"),
    ("America/New_York", "2026-03-08T07:00:00Z", "2026-03-08T03:00-04:00"),
    ("America/New_York", "2026-11-01T06:00:00Z", "2026-11-01T01:00-05:00"),
    ("Asia/Kolkata", "2026-12-31T18:29:59Z", "2026-12-31T23:59+05:30"),
    ("Asia/Calcutta", "2026-12-31T18:30:00Z", "2027-01-01T00:00+05:30"),
    ("../bad", "2027-01-01T00:00:00Z", "2027-01-01T00:00+00:00"),
    ("Moon/Sea", "2027-01-01T00:00:00Z", "2027-01-01T00:00+00:00"),
    (None, "2027-01-01T00:00:00Z", "2027-01-01T00:00+00:00"),
])
def test_zone_boundaries(zone, timestamp, expected):
    clock = resolve(zone, "en\nweb_search", datetime.fromisoformat(timestamp))
    assert clock.now.isoformat(timespec="minutes") == expected and clock.locale == "en"


def test_the_model_reads_the_local_time_in_plain_words():
    clock = resolve("Asia/Kolkata", "en-IN", datetime.fromisoformat("2026-12-31T18:35:00Z"))
    assert clock.context == "For the user it is now Friday, 1 January 2027, 00:05."


def test_direct_clock_is_narrow_and_respects_geography():
    local = resolve("America/Los_Angeles", "en-US", datetime.fromisoformat("2026-12-31T18:30:00Z"))
    assert "10:30 AM" in local.direct("What time is it?")
    assert "Friday, 01 January 2027" in local.direct("What's the date in India?")
    assert "30 December" in local.direct("What day was yesterday?")
    assert "01 January" in local.direct("What day is tomorrow?")
    for q in ("What day is it in Sydney?", "What time is it in 2024?", "What is the date of Holi?"):
        assert local.direct(q) is None


@pytest.mark.parametrize(("question", "expected"), [
    ("How many days are left until 1 January?", True),
    ("What happened yesterday?", True),
    ("Which movies come out next Friday?", True),
    ("How old is Sachin Tendulkar?", True),
    ("What is (45 + 67) * 23?", False),
    ("What is 18% of 2,400?", False),
    ("Plan a five day trip through Rajasthan.", False),
    ("A train leaves at 9:40 and arrives at 13:05. How long is the trip?", False),
    ("I know the answer, just explain it", False),
])
def test_only_questions_about_time_depend_on_now(question, expected):
    assert depends_on_now(question) is expected


@respx.mock
async def test_an_ordinary_question_does_not_show_the_model_the_clock(app, client, seeded_user):
    stub_auth_validate(respx.mock, seeded_user)
    captured = []
    async def handler(request):
        captured.append(json.loads(request.content))
        return httpx.Response(200, content=b'data: {"token":"432"}\n\ndata: {"done":true}\n\n')
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as inference:
        app.state.inference_http_client = inference
        body = {"content": "What is 18% of 2,400?", "time_zone": "Asia/Kolkata", "locale": "en-IN", "create_if_missing": True}
        await client.post(f"/api/conversations/{uuid.uuid4()}/messages", json=body, headers=HEADERS)
    assert "local_date" in captured[0]  # searches still know the day
    assert "Kolkata" not in json.dumps(captured[0])
    assert captured[0]["messages"][0]["content"] == captured[0]["system_prompt"] + "\n\n" + body["content"]


@respx.mock
async def test_clock_direct_uses_no_gpu_persists_and_retries_once(client, seeded_user, other_user, monkeypatch):
    stub_auth_validate(respx.mock, seeded_user)
    stub_auth_validate(respx.mock, other_user, token="other")
    frozen = resolve("Asia/Kolkata", "en-IN", datetime.fromisoformat("2026-12-31T18:30:00Z"))
    monkeypatch.setattr(messages, "resolve", lambda *_: frozen)
    url = f"/api/conversations/{uuid.uuid4()}"
    body = {"content": "What's today's date?", "message_id": str(uuid.uuid4()), "create_if_missing": True,
            "time_zone": "Asia/Kolkata", "locale": "en-IN"}
    for _ in range(2):
        r = await client.post(url+"/messages", json=body, headers=HEADERS)
        assert r.status_code == 200 and "01 January 2027" in r.text and "done" in r.text
    other = await client.post(url+"/messages", json=body, headers={"Authorization": "Bearer other"})
    assert other.status_code == 404
    rows = (await client.get(url, headers=HEADERS)).json()["messages"]
    assert [m["role"] for m in rows] == ["user", "assistant"]
    assert rows[0]["content"] == body["content"]
    assert "12:00 AM" in rows[1]["content"] and rows[1]["inference_time_ms"] == 0


@respx.mock
async def test_clock_forwarding_and_failed_regeneration(app, client, seeded_user, monkeypatch):
    stub_auth_validate(respx.mock, seeded_user)
    now = datetime.fromisoformat("2026-12-31T18:30:00Z")
    monkeypatch.setattr(messages, "resolve", lambda z, l: resolve(z, l, now))
    captured = []
    async def handler(request):
        captured.append(json.loads(request.content))
        if len(captured) == 1:
            return httpx.Response(200, content=b'data: {"token":"Good"}\n\ndata: {"done":true}\n\n')
        return httpx.Response(200, content=b'data: {"token":"Partial"}\n\ndata: {"done":true,"finish_reason":"interrupted"}\n\n')
    url = f"/api/conversations/{uuid.uuid4()}"
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as inference:
        app.state.inference_http_client = inference
        body = {"content": "What's new today?", "time_zone": "Asia/Kolkata", "locale": "hi-IN", "create_if_missing": True}
        sent = await client.post(url+"/messages", json=body, headers=HEADERS)
        assert "Good" in sent.text
        regen = await client.post(url+"/regenerate", json={"time_zone":"America/New_York","locale":"en-US"}, headers=HEADERS)
        assert "incomplete_reply" in regen.text
    assert [item["local_date"] for item in captured] == ["2027-01-01","2026-12-31"]
    assert "Friday, 1 January 2027, 00:00" in captured[0]["system_prompt"]
    assert "Thursday, 31 December 2026, 13:30" in captured[1]["system_prompt"]
    for item in captured:
        assert item["messages"] == [{"role":"user","content":item["system_prompt"] + "\n\n" + body["content"]}]
    assert [m["content"] for m in (await client.get(url,headers=HEADERS)).json()["messages"]] == [body["content"], "Good"]
