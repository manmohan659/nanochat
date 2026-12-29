"""Resolve device preferences against one trusted instant, never a client timestamp."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_PLACES = {
    "india": "Asia/Kolkata", "delhi": "Asia/Kolkata", "mumbai": "Asia/Kolkata",
    "kolkata": "Asia/Kolkata", "bengaluru": "Asia/Kolkata", "new york": "America/New_York",
    "los angeles": "America/Los_Angeles", "san francisco": "America/Los_Angeles",
    "london": "Europe/London", "tokyo": "Asia/Tokyo", "utc": "UTC",
}
_CLOCK = re.compile(
    r"(?:what(?:'s| is) (?:the |my )?(?:current |local )?(?:time|date|day|date and time|time and date)"
    r"|what (?:day|time|date) is it|what(?:'s| is) today(?:'s date)?|today's date|current (?:time|date)"
    r"|what (?:day|date) (?:was yesterday|is tomorrow|will it be tomorrow))"
    r"(?: (?:today|right now|now|here))?(?: in ([a-z ]+))?[?.!]*", re.I)

# The model copies the clock text into replies that have nothing to do with time (9 of 10
# sums on the live checkpoint), so only questions that depend on the date get to see it.
_RELATIVE = re.compile(
    r"\b(?:today|tonight|tomorrow|yesterday|now|nowadays|currently|current|ago|until|till|how old"
    r"|(?:this|next|last|coming|past) (?:week|weekend|month|year|morning|afternoon|evening|night|quarter|decade"
    r"|mon|tues|wednes|thurs|fri|satur|sun)(?:day)?s?"
    r"|(?:what|which) (?:day|date|time|month|year)|(?:days|weeks|months|years) (?:left|since|from|to|before))\b", re.I)


def depends_on_now(question: str) -> bool:
    return _RELATIVE.search(question) is not None


@dataclass(frozen=True)
class Clock:
    now: datetime
    locale: str

    @property
    def context(self) -> str:
        # Plain words: the live checkpoint copies time stamps and zone names into its replies
        return f"For the user it is now {self.now:%A}, {self.now.day} {self.now:%B %Y}, {self.now:%H:%M}."

    def direct(self, question: str) -> str | None:
        query = " ".join(question.lower().replace("’", "'").split())
        match = _CLOCK.fullmatch(query)
        if not match:
            return None
        local = self.now
        if place := match.group(1):
            if place not in _PLACES:
                return None
            local = local.astimezone(ZoneInfo(_PLACES[place]))
        if "tomorrow" in query or "yesterday" in query:
            day = local.date() + timedelta(days=1 if "tomorrow" in query else -1)
            return f"{day:%A, %d %B %Y} ({local.tzinfo})."
        fmt = "%I:%M %p" if self.locale.lower() in {"en-us", "en-in"} else "%H:%M"
        return f"{local:%A, %d %B %Y}, {local.strftime(fmt)} ({local.tzinfo}, UTC{local.isoformat()[-6:]})."


def resolve(zone: str | None, locale: str | None, instant: datetime | None = None) -> Clock:
    try:
        tz = ZoneInfo(zone or "UTC")
    except (ZoneInfoNotFoundError, ValueError, OSError):
        tz = timezone.utc
    lang = locale if re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8}){0,3}", locale or "") else "en"
    return Clock((instant or datetime.now(timezone.utc)).astimezone(tz), lang)
