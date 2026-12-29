"""Usage limits that bound what one account, or all accounts together, can spend.

Counts live in the database, so they hold across replicas, restarts and deleted
conversations. The number of replies in progress is tracked per replica.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Annotated, AsyncIterator

import sqlalchemy as sa
from fastapi import Depends, HTTPException
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings, get_settings
from ..logging_setup import get_logger
from ..middleware.auth_guard import AuthenticatedUser, require_user
from ..models import UsageCounter

logger = get_logger(__name__)

MINUTE = 60
DAY = 86400
# A slot is normally released when its reply ends. This frees one whose response
# never started, for example because the client had already gone away.
SLOT_MAX_SECONDS = 900


@dataclass(frozen=True)
class Limit:
    name: str
    bucket: str
    window: int
    maximum: int
    message: str


def _rejection(message: str, retry_after: int) -> HTTPException:
    return HTTPException(status_code=429, detail=message, headers={"Retry-After": str(retry_after)})


async def _charge(session: AsyncSession, limits: list[Limit]) -> None:
    """Count one use against every limit, or raise 429 and count none of them."""
    now = int(time.time())
    insert = postgresql.insert if session.get_bind().dialect.name == "postgresql" else sqlite.insert
    for limit in limits:
        window_start = now - now % limit.window
        count = None
        if limit.maximum > 0:
            stmt = insert(UsageCounter).values(bucket=limit.bucket, window_start=window_start, count=1)
            # One atomic statement, so parallel requests cannot slip past the limit.
            stmt = stmt.on_conflict_do_update(
                index_elements=[UsageCounter.bucket, UsageCounter.window_start],
                set_={"count": UsageCounter.count + 1},
                where=UsageCounter.count < limit.maximum,
            ).returning(UsageCounter.count)
            count = (await session.execute(stmt)).scalar_one_or_none()
        if count is None:
            await session.rollback()
            logger.warning("usage_limit_reached", limit=limit.name)
            raise _rejection(limit.message, window_start + limit.window - now)
        if limit.name == "messages_per_day_total" and count == 1:
            await session.execute(sa.delete(UsageCounter).where(UsageCounter.window_start < now - 2 * DAY))
    await session.commit()


async def charge_message(session: AsyncSession, user_id: uuid.UUID, *, force_web_search: bool) -> None:
    settings = get_settings()
    user = f"user:{user_id}"
    limits = [
        Limit("messages_per_minute", f"{user}:messages:minute", MINUTE, settings.usage_messages_per_minute,
              "You are sending messages too quickly. Please wait a minute and try again."),
        Limit("messages_per_day", f"{user}:messages:day", DAY, settings.usage_messages_per_day,
              "You have reached today's message limit. It resets at midnight UTC."),
    ]
    if force_web_search:
        limits.append(
            Limit("forced_searches_per_day", f"{user}:searches:day", DAY, settings.usage_forced_searches_per_day,
                  "You have reached today's web search limit. Turn web search off to keep chatting.")
        )
    # Last, so that the row every user shares is locked for the shortest time.
    limits.append(
        Limit("messages_per_day_total", "all:messages:day", DAY, settings.usage_messages_per_day_total,
              "samosaChaat has reached its message limit for today. It resets at midnight UTC.")
    )
    await _charge(session, limits)


async def charge_conversation(session: AsyncSession, user_id: uuid.UUID) -> None:
    await _charge(session, [
        Limit("new_conversations_per_minute", f"user:{user_id}:conversations:minute", MINUTE,
              get_settings().usage_new_conversations_per_minute,
              "You are creating conversations too quickly. Please wait a minute and try again."),
    ])


_slots: dict[str, dict[object, float]] = {}


class ReplySlot:
    """One of the user's places for a reply in progress."""

    def __init__(self, user_id: str, maximum: int) -> None:
        self._user_id = user_id
        self.handed_over = False
        now = time.monotonic()
        active = {slot: t for slot, t in _slots.get(user_id, {}).items() if now - t < SLOT_MAX_SECONDS}
        if len(active) >= maximum:
            _slots[user_id] = active
            logger.warning("usage_limit_reached", limit="concurrent_replies")
            raise _rejection("Please wait for your other replies to finish.", 5)
        active[self] = now
        _slots[user_id] = active

    def release(self) -> None:
        active = _slots.get(self._user_id, {})
        active.pop(self, None)
        if not active:
            _slots.pop(self._user_id, None)


async def reply_slot(
    user: Annotated[AuthenticatedUser, Depends(require_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[ReplySlot]:
    slot = ReplySlot(user.id, settings.usage_concurrent_replies)
    try:
        yield slot
    finally:
        # Once streaming is set up, the stream releases the slot instead.
        if not slot.handed_over:
            slot.release()


def release_when_done(events: AsyncIterator[dict], slot: ReplySlot) -> AsyncIterator[dict]:
    slot.handed_over = True

    async def stream() -> AsyncIterator[dict]:
        try:
            async for event in events:
                yield event
        finally:
            slot.release()
            await events.aclose()

    return stream()


def reset_slots() -> None:
    """Testing hook."""
    _slots.clear()
