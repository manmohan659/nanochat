"""The main chat route: send a message and stream an assistant response."""
from __future__ import annotations

import json
import uuid
from typing import Annotated, AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sse_starlette.sse import EventSourceResponse

from ..config import Settings, get_settings
from ..database import get_session_factory
from ..logging_setup import get_logger
from ..middleware.auth_guard import AuthenticatedUser, require_user
from ..models import Conversation
from ..services import conversation_service, usage_limits
from ..services.festivals import INDIA, add_festival_note, festival_note
from ..services.local_clock import Clock, depends_on_now, resolve
from ..services.inference_client import InferenceClient
from ..services.stream_proxy import StreamResult, proxy_inference_stream

logger = get_logger(__name__)

router = APIRouter(prefix="/api/conversations", tags=["messages"])


class ClockPreferences(BaseModel):
    time_zone: str | None = Field(default=None, max_length=100)
    locale: str | None = Field(default=None, max_length=50)


class SendMessageRequest(ClockPreferences):
    create_if_missing: bool = False
    message_id: uuid.UUID | None = None
    content: str = Field(..., min_length=1, max_length=8000)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=4096)
    top_k: int | None = Field(default=None, ge=0, le=200)
    thinking_mode: bool = Field(default=False)
    force_web_search: bool = Field(default=False)


class RegenerateRequest(ClockPreferences):
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=4096)
    top_k: int | None = Field(default=None, ge=0, le=200)
    thinking_mode: bool = Field(default=False)
    force_web_search: bool = Field(default=False)


# System prompts: tools are always implicitly available via the model's SFT training.
# The toggle only affects whether the model is nudged into <think>...</think> mode.
_SYS_DEFAULT = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. Otherwise answer directly and concisely."
)
_SYS_THINK = (
    "You are samosaChaat, a helpful AI assistant created by Manmohan Sharma. "
    "You have access to tools: use web_search for facts that may change over time or "
    "require current information, and use calculator for arithmetic. "
    "Think step by step inside <think>...</think> tags, then give your final answer after the closing tag."
)


def _system_prompt(thinking_mode: bool, clock: Clock | None = None, question: str = "") -> str:
    prompt = _SYS_THINK if thinking_mode else _SYS_DEFAULT
    return f"{prompt} {clock.context}" if clock and depends_on_now(question) else prompt


def _last_question(history: list[dict[str, str]]) -> str:
    return next((m["content"] for m in reversed(history) if m["role"] == "user"), "")


def _inject_system_prompt(
    history: list[dict[str, str]], thinking_mode: bool, clock: Clock | None = None, question: str = ""
) -> list[dict[str, str]]:
    """Merge a system prompt into the first user message. Upstream Modal serve
    ignores role='system', so we prepend the system prompt inline to the first
    user turn — mirroring nanochat's tokenizer convention."""
    if not history:
        return history
    sys_prompt = _system_prompt(thinking_mode, clock, question)
    out = [dict(m) for m in history]
    for m in out:
        if m.get("role") == "user":
            m["content"] = sys_prompt + "\n\n" + m.get("content", "")
            break
    return out


def _prepare_history(
    history: list[dict[str, str]], *, thinking_mode: bool, force_web_search: bool, clock: Clock | None = None
) -> tuple[list[dict[str, str]], bool]:
    """What the model gets, and whether the model server may force a tool call."""
    question = _last_question(history)
    note = festival_note(question, clock.now.astimezone(INDIA).date() if clock else None)
    prepared = _inject_system_prompt(add_festival_note(history, note), thinking_mode, clock, question)
    # A forced search result would replace the checked date, unless the user asked for a search
    tool_classifier = force_web_search or note is None or not note.answers_date
    return prepared, tool_classifier


def _parse_uuid(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=404, detail="conversation not found") from exc


async def _ensure_ownership(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
):
    convo = await conversation_service.get_user_conversation(
        session, user_id=user_id, conversation_id=conversation_id
    )
    if convo is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    return convo


async def _stream_and_persist(
    *,
    request: Request,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    history: list[dict[str, str]],
    temperature: float | None,
    max_tokens: int | None,
    top_k: int | None,
    model_tag: str,
    replace_id: uuid.UUID | None,
    settings: Settings,
    force_web_search: bool = False,
    thinking_mode: bool = False,
    tool_classifier: bool = True,
    clock: Clock | None = None,
    question: str = "",
    direct: str | None = None,
) -> AsyncIterator[dict]:
    """Generator that streams inference SSE events to the client and, after the
    stream closes, persists the full assistant message in a fresh DB session.
    """
    http_client = getattr(request.app.state, "inference_http_client", None)
    inference = InferenceClient(settings=settings, http_client=http_client)

    accumulated: dict[str, StreamResult] = {}
    terminal = {"data": json.dumps({"done": True})}

    def _capture(result: StreamResult) -> None:
        accumulated["result"] = result

    try:
        if direct:
            _capture(StreamResult(direct, 0, 0, True))
            yield {"data": json.dumps({"token": direct})}
        else:
            async with inference.stream_generate(
                messages=history,
                temperature=temperature,
                max_tokens=max_tokens,
                top_k=top_k,
                force_web_search=force_web_search,
                thinking_mode=thinking_mode,
                system_prompt=_system_prompt(thinking_mode, clock, question),
                local_date=clock.now.date().isoformat() if clock else None,
                tool_classifier=tool_classifier,
            ) as response:
                async for event in proxy_inference_stream(response, on_complete=_capture):
                    # A browser can disconnect immediately after done. Commit first.
                    if json.loads(event["data"]).get("done"):
                        terminal = event
                    else:
                        yield event
    except Exception as exc:  # pragma: no cover - defensive path
        logger.error(
            "inference_stream_failed",
            conversation_id=str(conversation_id),
            error=str(exc),
        )
        yield {"data": '{"error":"inference_stream_failed"}'}
        yield {"data": '{"done":true}'}
        return

    result = accumulated.get("result")
    if result is None or not result.completed or not result.content.strip():
        logger.warning(
            "assistant_message_not_persisted",
            conversation_id=str(conversation_id),
            completed=bool(result and result.completed),
            content_len=len(result.content) if result else 0,
        )
        yield {"data": '{"error":"incomplete_reply"}'}
        yield terminal
        return

    factory: async_sessionmaker[AsyncSession] = get_session_factory()
    try:
        async with factory() as persist_session:
            await conversation_service.append_message(
                persist_session,
                conversation_id=conversation_id,
                role="assistant",
                content=result.content,
                token_count=result.token_count,
                model_tag=model_tag,
                inference_time_ms=result.inference_time_ms,
                replace_id=replace_id,
            )
        logger.info(
            "assistant_message_persisted",
            conversation_id=str(conversation_id),
            token_count=result.token_count,
            inference_time_ms=result.inference_time_ms,
        )
    except Exception as exc:  # pragma: no cover - defensive path
        logger.error(
            "assistant_message_persist_failed",
            conversation_id=str(conversation_id),
            error=str(exc),
        )
        yield {"data": '{"error":"reply_not_saved"}'}
    yield terminal


@router.post("/{conversation_id}/messages")
async def send_message(
    conversation_id: str,
    body: SendMessageRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(require_user)],
    reply_slot: Annotated[usage_limits.ReplySlot, Depends(usage_limits.reply_slot)],
    settings: Annotated[Settings, Depends(get_settings)] = None,  # type: ignore[assignment]
):
    # We own our DB sessions explicitly here so the background task that
    # persists the streamed assistant response can open its own session once
    # the request scope has already closed.
    conv_uuid = _parse_uuid(conversation_id)
    user_uuid = uuid.UUID(user.id)
    session_factory = get_session_factory()

    async with session_factory() as db_session:
        convo = await conversation_service.get_user_conversation(
            db_session, user_id=user_uuid, conversation_id=conv_uuid
        )
        creating = convo is None
        if creating:
            if not body.create_if_missing or conv_uuid.version != 4:
                raise HTTPException(status_code=404, detail="conversation not found")
            await usage_limits.charge_conversation(db_session, user_uuid)
        model_tag = "default" if creating else convo.model_tag or "default"
        await usage_limits.charge_message(
            db_session, user_uuid, force_web_search=body.force_web_search
        )
        previous, reply = (None, None) if creating else await conversation_service.latest_turn(db_session, conv_uuid)
        retry = previous is not None and body.message_id == previous.id
        if retry and previous.content != body.content:
            raise HTTPException(status_code=409, detail="message changed")
        try:
            if creating:
                db_session.add(Conversation(id=conv_uuid, user_id=user_uuid, title=body.content[:80], model_tag=model_tag))
                await db_session.flush()
            if not retry:
                await conversation_service.append_message(
                    db_session, conversation_id=conv_uuid, role="user", content=body.content,
                    model_tag=model_tag, message_id=body.message_id,
                    title=body.content[:80] if not previous and not creating else None,
                )
        except IntegrityError as exc:
            await db_session.rollback()
            raise HTTPException(status_code=404, detail="conversation not found") from exc
        replace_id = reply.id if retry and reply else None
        history = ([{"role": "user", "content": body.content}] if creating else
                   await conversation_service.build_history_for_inference(
                       db_session, conversation_id=conv_uuid, exclude=replace_id
                   ))

    local = resolve(body.time_zone, body.locale)
    clock = local if body.time_zone or body.locale else None
    question = _last_question(history)
    prepared, tool_classifier = _prepare_history(
        history, thinking_mode=body.thinking_mode, force_web_search=body.force_web_search, clock=clock
    )

    logger.info(
        "send_message",
        conversation_id=str(conv_uuid),
        history_len=len(history),
        model_tag=model_tag,
        thinking_mode=body.thinking_mode,
    )

    generator = _stream_and_persist(
        request=request,
        user_id=user_uuid,
        conversation_id=conv_uuid,
        history=prepared,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        top_k=body.top_k,
        model_tag=model_tag,
        replace_id=replace_id,
        settings=settings,
        force_web_search=body.force_web_search,
        thinking_mode=body.thinking_mode,
        tool_classifier=tool_classifier,
        clock=clock,
        question=question,
        direct=None if body.force_web_search else local.direct(question),
    )
    return EventSourceResponse(
        usage_limits.release_when_done(generator, reply_slot), media_type="text/event-stream"
    )


@router.post("/{conversation_id}/regenerate")
async def regenerate(
    conversation_id: str,
    body: RegenerateRequest,
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(require_user)],
    reply_slot: Annotated[usage_limits.ReplySlot, Depends(usage_limits.reply_slot)],
    settings: Annotated[Settings, Depends(get_settings)] = None,  # type: ignore[assignment]
):
    conv_uuid = _parse_uuid(conversation_id)
    user_uuid = uuid.UUID(user.id)
    session_factory = get_session_factory()

    async with session_factory() as db_session:
        convo = await _ensure_ownership(
            db_session, user_id=user_uuid, conversation_id=conv_uuid
        )
        model_tag = convo.model_tag or "default"
        await usage_limits.charge_message(
            db_session, user_uuid, force_web_search=body.force_web_search
        )
        _, reply = await conversation_service.latest_turn(db_session, conv_uuid)
        replace_id = reply.id if reply else None
        history = await conversation_service.build_history_for_inference(
            db_session, conversation_id=conv_uuid, exclude=replace_id
        )

    if not history:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="conversation has no user messages to regenerate from",
        )

    local = resolve(body.time_zone, body.locale)
    clock = local if body.time_zone or body.locale else None
    question = _last_question(history)
    prepared, tool_classifier = _prepare_history(
        history, thinking_mode=body.thinking_mode, force_web_search=body.force_web_search, clock=clock
    )

    logger.info(
        "regenerate_message",
        conversation_id=str(conv_uuid),
        history_len=len(history),
        thinking_mode=body.thinking_mode,
    )

    generator = _stream_and_persist(
        request=request,
        user_id=user_uuid,
        conversation_id=conv_uuid,
        history=prepared,
        temperature=body.temperature,
        max_tokens=body.max_tokens,
        top_k=body.top_k,
        model_tag=model_tag,
        replace_id=replace_id,
        settings=settings,
        force_web_search=body.force_web_search,
        thinking_mode=body.thinking_mode,
        tool_classifier=tool_classifier,
        clock=clock,
        question=question,
        direct=None if body.force_web_search else local.direct(question),
    )
    return EventSourceResponse(
        usage_limits.release_when_done(generator, reply_slot), media_type="text/event-stream"
    )
