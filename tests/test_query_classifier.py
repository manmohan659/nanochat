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
