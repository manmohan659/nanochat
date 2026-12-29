"""The server must not force a web search when the message already holds the data."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "modal"))
from _query_classifier import needs_web_search, needs_web_search_contextual  # noqa: E402


@pytest.mark.parametrize("text", [
    "Plot snacks sold today: samosa 40, dosa 22, idli 31",
    "Bird counts from this morning: sparrow 31, crow 12, myna 24, kite 3. A bar graph would help.",
    "I'd love a picture of my savings growth: 2021 1500, 2022 2300, 2023 2100, 2024 3900",
    "Can you visualise monthly rainfall? Feb was 216, Mar was 250 and Apr was 28",
    "Month,Cairo,Oslo\nMay,29,33\nJun,-9,12",
    "Turn this into a card. Asha works in sales in Osaka, joined in 2026 and is on extension 399.",
])
def test_own_data_is_not_searched(text):
    assert needs_web_search(text)[0] is False


@pytest.mark.parametrize("text", [
    "What's the weather in Mumbai today?",
    "who is the current president of France",
    "population of India in 2022, 2023 and 2024",
    "Who won the World Cup in 2010, the Euros in 2012 and the Olympics in 2016?",
    "Summarise this week's news from Delhi",
    "Make a chart of the gold price this year",
    "bitcoin price today",
    "What is the latest iPhone 17 price in India and the US right now?",
])
def test_live_questions_are_still_searched(text):
    assert needs_web_search(text)[0] is True


def test_contextual_path_uses_the_same_rule():
    text = "Compare temperature today: Oslo -3, Cairo 31, Lima 19"
    assert needs_web_search_contextual([{"role": "user", "content": text}])[0] is False


@pytest.mark.parametrize("query, day", [
    ("News yesterday", "2026-12-30"),
    ("News today", "2026-12-31"),
    ("News tomorrow", "2027-01-01"),
    ("News tonight", "2026-12-31"),
])
def test_relative_queries_use_reader_date(query, day):
    from datetime import date
    assert needs_web_search(query, today=date(2026, 12, 31)) == (True, f"{query} ({day})")


@pytest.mark.parametrize("query", [
    "weather in Delhi today", "Mumbai weather tomorrow", "weather Sydney today", "headlines in Japan yesterday",
    "FIFA World Cup 1998", "weather on January 2", "prices on 30 May", "concert on 01/02/2020", "news 2024-12-20",
])
def test_explicit_place_or_date_is_not_rewritten_in_a_different_zone(query):
    from datetime import date
    from _query_classifier import anchor_query
    assert anchor_query(query, date(2026, 12, 31)) == query


def test_independent_news_question_after_greeting_and_identity_followup():
    from datetime import date
    today = date(2026, 12, 31)
    def ask(prior, text):
        return needs_web_search_contextual([{"role": "user", "content": prior},
                                            {"role": "assistant", "content": "Manmohan Sharma."},
                                            {"role": "user", "content": text}], today=today)
    assert ask("Hi", "Weather in Tokyo today?") == (True, "Weather in Tokyo today")
    assert ask("Hi", "News this week?") == (True, "News this week 2026")
    assert ask("Who made you?", "Tell me more about him") == (False, "")
    assert ask("Who made you?", "What time is it in Seoul?")[0]


@pytest.mark.parametrize("text", [
    "What does the idiom ‘here today, gone tomorrow’ mean?",
    "Explain the expression \"the time is now\".",
    "What does 'the present' mean?",
    "What’s the meaning of the phrase “yesterday’s news”?",
    "In English grammar, how do the simple past and present perfect differ?",
    "Explain the present continuous tense.",
    "Write a four-line poem about the queen of the bees.",
    "Write me a short story about tomorrow.",
])
def test_language_and_creative_requests_stay_local(text):
    assert not needs_web_search_contextual([{"role": "user", "content": text}])[0]


@pytest.mark.parametrize("text", [
    "What does the current president of India do?",
    "What is the weather in Delhi today?",
    "What does the new forecast mean for Mumbai tomorrow?",
    "What does 'yesterday' mean? What is today's gold price?",
    "Search online for the phrase 'now or never'.",
    "Who is the present prime minister of India?",
    "What is the latest release of the book 'Tomorrow'?",
])
def test_language_disambiguation_preserves_live_questions(text):
    assert needs_web_search(text)[0]
