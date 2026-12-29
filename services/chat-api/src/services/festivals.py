"""Checked facts about Indian festivals, added in front of a question about them.

The model is small and does not know today's date, so for a message that names a
festival, or asks what is being celebrated now, it gets the date in India and facts
from the calendar that the frontend also uses. All other messages stay unchanged.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from ..logging_setup import get_logger

logger = get_logger(__name__)

INDIA = timezone(timedelta(hours=5, minutes=30))
MAX_NAMED = 2

_HERE = Path(__file__).resolve()
_CALENDAR_PATHS = (
    _HERE.parents[2] / "seasons" / "calendar.json",  # in the image: /app/seasons
    _HERE.parents[3] / "frontend" / "seasons" / "calendar.json",  # in the repository
)

_NOW = r"(?:today|today's|tonight|now|currently|current|this week|this month|these days|coming up|upcoming|next)"
# Only general words may stand before "festival", so film or music festivals do not match
_ANY_FESTIVAL = (
    r"(?:^|\b(?:what|which|what's|any|about|is there an?|are there)\s+)"
    r"(?:(?:is|are|the|a|indian|hindu|regional|big|major|other|next|upcoming|current|today's)\s+)*festivals?\b"
)
_ASKS_NOW = re.compile(
    rf"(?=.*\b{_NOW}\b).*{_ANY_FESTIVAL}"
    r"|\bwhat(?:'s| is) being celebrated\b"
    r"|\bwhat (?:are|do) (?:we|people|indians) celebrat(?:e|ing)\b",
    re.IGNORECASE | re.DOTALL,
)
# A plain question about the date of a festival, whose name is replaced by "@" first.
# Anything else in it ("the Diwali sale") may need a web search.
_ASKS_DATE = re.compile(
    r"(?:when(?:'s| is| does| will)|(?:what|which) (?:date|day) (?:is|does|will)|is (?:it|today))\s+(?:the\s+|next\s+)*@"
    r"(?:\W+(?:this|next|year|in|on|be|india|celebrated|observed|held|start|begin|fall|today|now|festival|20\d\d))*\W*$",
    re.IGNORECASE,
)
_ASKS_NEXT = re.compile(r"\b(?:next|upcoming|coming)\b", re.IGNORECASE)
_YEAR = re.compile(r"\b(?:1\d{3}|20\d\d|21\d\d)\b")
# A broad "today" question may refer to somewhere other than India or
# include a second question. Only a simple calendar request can skip search.
_CALENDAR_WORDS = frozenset(
    "what which is are the a an any about there festival festivals do we people indians "
    "india indian in across hindu regional big major other being celebrate celebrating celebrated "
    "today tonight now currently current this week month these days coming up upcoming next "
    "please tell me happening on it right s".split()
)
_OTHER_PLACE = re.compile(
    r"\b(?:in|across|near|outside|around|from)\s+(?!(?:india|this|next|the\s+year|\d{4})\b)\w+", re.I,
)


@dataclass(frozen=True)
class FestivalNote:
    text: str
    # The note answers a question that the model server would otherwise search the web for
    answers_date: bool


@dataclass(frozen=True)
class _Occasion:
    start: date
    main: date
    end: date
    provisional: bool


def today_in_india() -> date:
    return datetime.now(INDIA).date()


@lru_cache
def load_moments() -> tuple[dict, ...]:
    for path in _CALENDAR_PATHS:
        if path.is_file():
            return tuple(json.loads(path.read_text(encoding="utf-8"))["moments"])
    logger.warning("festival_calendar_missing")
    return ()


def _in_year(moment: dict, year: int) -> _Occasion | None:
    if entry := moment.get("dates", {}).get(str(year)):
        prefix = ""
    elif entry := moment.get("yearly"):
        prefix = f"{year}-"
    else:
        return None

    def day(value: str) -> date:
        if prefix and value == "02-29":  # the last day of February in any year
            return date(year, 3, 1) - timedelta(days=1)
        return date.fromisoformat(prefix + value)

    start = day(entry["start"])
    return _Occasion(
        start, day(entry["main"]) if "main" in entry else start, day(entry["end"]), entry.get("provisional", False)
    )


def _next(moment: dict, today: date) -> _Occasion | None:
    """The occasion that is running today, or else the next one with a known date."""
    for year in (today.year, today.year + 1):
        occasion = _in_year(moment, year)
        if occasion and occasion.end >= today:
            return occasion
    return None


def _names(moment: dict) -> list[str]:
    return [moment["name"], *moment["names"]]


def _mentions(text: str, name: str) -> bool:
    if name.isascii():
        return re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE) is not None
    return name in text  # \b does not work with vowel signs in Indian scripts


def _asked_years(message: str, today: date) -> set[int]:
    years = {int(year) for year in _YEAR.findall(message)}
    if re.search(r"\bthis year\b", message, re.IGNORECASE):
        years.add(today.year)
    if re.search(r"\bnext year\b", message, re.IGNORECASE):
        years.add(today.year + 1)
    return years


def _asks_only_the_date(message: str, named: list[dict]) -> bool:
    for name in sorted((name for m in named for name in _names(m)), key=len, reverse=True):
        message = re.sub(re.escape(name), "@", message, flags=re.IGNORECASE)
    return _ASKS_DATE.search(message) is not None


def _day(value: date) -> str:
    return f"{value.day} {value:%B %Y}"


def _when(occasion: _Occasion, today: date) -> str:
    if occasion.start == occasion.end:
        text = f"It is on {_day(occasion.start)}"
    else:
        text = f"It runs from {_day(occasion.start)} to {_day(occasion.end)}"
        if occasion.main != occasion.start:
            text += f", and the main day is {_day(occasion.main)}"
    if occasion.provisional:
        text += " (expected date, it may move by a day)"
    if occasion.start <= today <= occasion.end:
        text += ". It is being celebrated today"
    return text + "."


def _describe(moment: dict, occasion: _Occasion | None, today: date) -> str:
    parts = [f"{moment['name']} ({moment['region']}):"]
    if moment["kind"] == "festival" and occasion:
        parts.append(_when(occasion, today))
    parts.extend(fact["text"] for fact in moment["facts"])
    return " ".join(parts)


def festival_note(message: str, today: date | None = None) -> FestivalNote | None:
    """Facts for one user message, or None when it is not about a festival."""
    today = today or today_in_india()
    moments = load_moments()
    named = [m for m in moments if any(_mentions(message, name) for name in _names(m))]
    if named and _OTHER_PLACE.search(message):
        # A celebration in another place may observe a different date.
        return None
    asks_now = (not named and len(message) <= 200
                and all(word in _CALENDAR_WORDS for word in re.findall(r"\w+", message.lower()))
                and _ASKS_NOW.search(message) is not None)
    if not named and not asks_now:
        return None

    years = _asked_years(message, today)
    lines: list[str] = []
    answers_date = False
    if named:
        # "Bihu" names two festivals: put the one that comes first in front
        dated = [(m, _in_year(m, min(years)) if years else _next(m, today)) for m in named]
        dated.sort(key=lambda pair: pair[1].start if pair[1] else date.max)
        dated = dated[:MAX_NAMED]
        lines = [_describe(m, occasion, today) for m, occasion in dated]
        answers_date = (
            _asks_only_the_date(message, named)
            and len(years) <= 1
            and all(m["kind"] == "festival" and occasion for m, occasion in dated)
        )
    elif not years:
        festivals = [(m, _next(m, today)) for m in moments if m["kind"] == "festival"]
        festivals = sorted(((m, o) for m, o in festivals if o), key=lambda pair: (pair[1].start, -pair[0]["priority"]))
        running = [(m, o) for m, o in festivals if o.start <= today]
        coming = [(m, o) for m, o in festivals if o.start > today]
        lines = [_describe(m, o, today) for m, o in running]
        if not running:
            lines.append("None of the festivals in our calendar is on today.")
        if coming:
            moment, occasion = coming[0]
            lines.append(f"The next one is {moment['name']} ({moment['region']}). {_when(occasion, today)}")
        # Next to the date of a coming festival the model mixes the month's craft into it
        for moment in [] if _ASKS_NEXT.search(message) else moments:
            month = _next(moment, today) if moment["kind"] == "month" else None
            if month and month.start <= today:
                lines.append(f"This month samosaChaat celebrates {_describe(moment, None, today)}")
        answers_date = bool(running or coming)
    if not lines:
        return None

    # Keep this prefix and its single-paragraph form in sync with modal/serve.py.
    text = f"Facts to use in your answer. Today is {today:%A}, {_day(today)} in India. " + " ".join(lines)
    return FestivalNote(text=text, answers_date=answers_date)


def add_festival_note(history: list[dict[str, str]], note: FestivalNote | None) -> list[dict[str, str]]:
    """Put the note in front of the last user message. The saved message is not changed."""
    if note is None:
        return history
    out = [dict(m) for m in history]
    for message in reversed(out):
        if message.get("role") == "user":
            message["content"] = f"{note.text}\n\n{message.get('content', '')}"
            break
    return out
