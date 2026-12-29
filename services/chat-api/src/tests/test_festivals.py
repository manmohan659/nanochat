"""Festival facts added to what the model gets."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
import respx

from src.routes import messages
from src.routes.messages import _SYS_DEFAULT
from src.services import festivals
from src.services.festivals import festival_note

from .test_reply_limits import _send

QUIET_DAY = date(2026, 12, 29)
GANGAUR = date(2027, 4, 9)


def _note(message: str, today: date = QUIET_DAY) -> str:
    note = festival_note(message, today)
    assert note is not None, message
    return note.text


@pytest.mark.parametrize(
    "message",
    [
        "hi",
        "What is 45 * 12?",
        "Write a poem about rain",
        "What is the best film festival right now?",
        "When is the next Sundance festival?",
        "Plan my birthday party for today",
        "What is happening in the news today?",
        "Explain Pythagoras",
    ],
)
def test_ordinary_messages_get_no_note(message):
    assert festival_note(message, GANGAUR) is None


def test_every_festival_and_craft_is_found_by_its_names_and_its_suggestion():
    moments = festivals.load_moments()
    assert len(moments) == 26
    for moment in moments:
        for message in [moment["ask"], *(f"Tell me about {name}" for name in [moment["name"], *moment["names"]])]:
            text = _note(message)
            assert moment["facts"][0]["text"] in text, message
            assert "\n" not in text


def test_a_named_festival_brings_its_facts_and_next_date():
    text = _note("what is gangor?")
    assert text.startswith("Facts to use in your answer. Today is Tuesday, 29 December 2026 in India.")
    assert "Gangaur (Rajasthan): It runs from 9 April 2027 to 11 April 2027." in text
    assert "celebrated today" not in text


@pytest.mark.parametrize(
    "message",
    ["What festival is being celebrated today?", "which festival is it now", "Is there a festival today?", "What are we celebrating?"],
)
def test_asking_what_is_celebrated_now(message):
    note = festival_note(message, GANGAUR)
    assert note.answers_date
    assert "Gangaur (Rajasthan)" in note.text and "It is being celebrated today." in note.text
    assert "The next one is Rongali Bihu (Assam). It runs from 14 April 2027" in note.text


def test_a_day_without_a_festival_says_so_and_names_the_craft_of_the_month():
    text = _note("What festival is it today?")
    assert "None of the festivals in our calendar is on today." in text
    assert "The next one is Makar Sankranti (Across India). It is on 14 January 2027." in text
    assert "This month samosaChaat celebrates Naga shawls (Nagaland):" in text


def test_the_next_festival_comes_without_the_craft_of_the_month():
    text = _note("What is the next festival?")
    assert "The next one is Makar Sankranti (Across India). It is on 14 January 2027." in text
    assert "Naga" not in text


def test_two_festivals_on_one_day_are_both_named():
    text = _note("What festival is it today?", date(2027, 1, 15))
    assert "Pongal (Tamil Nadu)" in text and "Magh Bihu (Assam)" in text


def test_bihu_gives_the_one_that_comes_first():
    assert _note("What is Bihu?", date(2027, 1, 20)).index("Rongali Bihu") > 0
    text = _note("What is Bihu?", QUIET_DAY)
    assert text.index("Magh Bihu") < text.index("Rongali Bihu")


@pytest.mark.parametrize(
    ("message", "answers_date"),
    [
        ("When is Pongal 2027?", True),
        ("When is Diwali next year?", True),
        ("is it Holi today", True),
        ("When is Pongal 2031?", False),
        ("When is Diwali this year?", False),
        ("When is the Diwali sale on Amazon?", False),
        ("Is it safe to fly on Diwali today?", False),
        ("How is Holi celebrated?", False),
        ("What is phulkari?", False),
    ],
)
def test_the_web_search_is_only_turned_off_when_the_date_is_known(message, answers_date):
    assert festival_note(message, QUIET_DAY).answers_date is answers_date


def test_an_asked_year_without_a_known_date_gets_no_other_date():
    assert not re.search(r"It (is on|runs from)", _note("When is Gangaur 2028?"))


def test_dates_that_may_move_are_marked():
    assert "10 March 2027 (expected date, it may move by a day)" in _note("When is Eid?")


@pytest.mark.parametrize(
    ("today", "expected"),
    [(date(2027, 2, 28), "Kutch embroidery"), (date(2028, 2, 29), "Kutch embroidery"), (date(2027, 3, 1), "Phulkari")],
)
def test_the_last_day_of_february(today, expected):
    assert f"This month samosaChaat celebrates {expected}" in _note("What is the current festival?", today)


def test_the_image_gets_the_calendar_of_the_frontend():
    root = Path(__file__).resolve().parents[4]
    dockerfile = (root / "services/chat-api/Dockerfile").read_text()
    assert "COPY services/frontend/seasons/calendar.json /app/seasons/calendar.json" in dockerfile
    assert (root / "services/frontend/seasons/calendar.json").is_file()


def test_a_missing_calendar_does_not_break_the_chat(monkeypatch):
    festivals.load_moments.cache_clear()
    monkeypatch.setattr(festivals, "_CALENDAR_PATHS", ())
    try:
        assert festival_note("What is Holi?") is None
    finally:
        festivals.load_moments.cache_clear()


@pytest.mark.asyncio
@respx.mock
async def test_the_facts_come_before_the_question_and_stop_a_forced_search(app, client, seeded_user, monkeypatch):
    monkeypatch.setattr(festivals, "today_in_india", lambda: GANGAUR)
    question = "What festival is being celebrated today?"
    payload = await _send(app, client, seeded_user, {"content": question})
    system, facts, asked = payload["messages"][-1]["content"].split("\n\n")
    assert (system, asked) == (_SYS_DEFAULT, question)
    assert "Gangaur (Rajasthan)" in facts
    assert payload["system_prompt"] == _SYS_DEFAULT
    assert payload["tool_classifier"] is False

    # The saved message is what the user wrote
    headers = {"Authorization": "Bearer valid-token"}
    convo_id = (await client.get("/api/conversations", headers=headers)).json()
    convo_id = (convo_id if isinstance(convo_id, list) else next(iter(convo_id.values())))[0]["id"]
    saved = (await client.get(f"/api/conversations/{convo_id}", headers=headers)).json()["messages"]
    assert saved[0]["content"] == question


@pytest.mark.asyncio
@respx.mock
async def test_the_web_search_toggle_still_works(app, client, seeded_user):
    payload = await _send(app, client, seeded_user, {"content": "When is Holi 2027?", "force_web_search": True})
    assert payload["force_web_search"] is True
    assert "tool_classifier" not in payload


@pytest.mark.asyncio
@respx.mock
async def test_an_ordinary_message_is_sent_as_before(app, client, seeded_user):
    payload = await _send(app, client, seeded_user, {"content": "What is 45 * 12?"})
    assert payload["messages"] == [{"role": "user", "content": f"{_SYS_DEFAULT}\n\nWhat is 45 * 12?"}]
    assert "tool_classifier" not in payload


def test_only_the_last_user_message_gets_the_facts():
    history = [
        {"role": "user", "content": "What is Onam?"},
        {"role": "assistant", "content": "A festival."},
        {"role": "user", "content": "What is Holi?"},
    ]
    prepared, tool_classifier = messages._prepare_history(history, thinking_mode=False, force_web_search=False)
    assert prepared[0]["content"] == f"{_SYS_DEFAULT}\n\nWhat is Onam?"
    assert prepared[2]["content"].startswith("Facts to use") and prepared[2]["content"].endswith("\n\nWhat is Holi?")
    assert tool_classifier is True
    assert history[2]["content"] == "What is Holi?"


@pytest.mark.parametrize("question", [
    "What festival is being celebrated in Japan today?",
    "What festival is it today in New York?",
    "Tokyo: what's being celebrated today?",
    "When is Diwali in London?",
    "What's being celebrated on 10 January?",
    "Which festival is on today and what is the weather?",
])
def test_indian_calendar_cannot_replace_other_local_dates_or_extra_questions(question):
    assert festival_note(question, GANGAUR) is None


def test_explicit_india_uses_its_own_festival_date():
    note = festival_note("Which festival is being celebrated in India today?", GANGAUR)
    assert note.answers_date
    assert "Gangaur" in note.text


def test_calendar_and_reader_can_have_different_dates_at_one_instant():
    from datetime import datetime, timezone
    from src.services.local_clock import resolve

    clock = resolve("America/Los_Angeles", "en-US", datetime(2027, 4, 8, 18, 30, tzinfo=timezone.utc))
    history = [{"role": "user", "content": "What festival is it today in India?"}]
    prepared, classify = messages._prepare_history(history, thinking_mode=False, force_web_search=False, clock=clock)
    system, facts, question = prepared[0]["content"].split("\n\n")
    assert "Thursday, 8 April 2027" in system
    assert "9 April 2027 in India" in facts and "Gangaur" in facts
    assert not classify and question == history[0]["content"]
