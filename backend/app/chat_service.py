"""Shared chat-turn logic: guardrails, context building, persistence, SSE.

Used by /api/chat, /api/chat/stream, /api/jd-match and the MCP tools so quota
accounting and error handling stay identical across every entry point.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any, Iterator
from uuid import uuid4

from analytics.analytics import anonymize_session_id, log_query
from anthropic import AnthropicError, AsyncAnthropic, RateLimitError
from fastapi import HTTPException, Request
from rag import RAGPipeline

from app.answer_check import schedule_answer_check
from app.config import Settings
from app.constants import (
    BLOCKED_LIMIT_MESSAGE,
    BLOCKED_REPLY,
    BUSY_MESSAGE,
    GENERIC_CHAT_ERROR,
    IP_DAILY_LIMIT_MESSAGE,
    UNLOCKED_DAILY_LIMIT_MESSAGE,
)
from app.content import load_resume_context, load_system_prompt
from app.identity import get_client_ip, resolve_visitor_id
from app.llm import (
    BLOCKED_ROUTE,
    build_api_messages,
    complete_message,
    effort_kwargs,
    estimate_cost_usd,
    make_anthropic_client,
    prompt_fingerprint,
    reply_is_complete,
    route_model,
    system_blocks,
    usage_record,
)
from app.prompt_injection import detect_injection, strip_invisible_text
from app.retrieval import retrieve_rag_context
from app.schemas import ChatRequest
from app.session_store import SessionStore
from app.telemetry import (
    chat_span,
    record_chat_response,
    record_injection_signal,
    record_refusal,
    record_retrieval,
    record_route,
    retrieval_span,
    route_span,
)
from app.tools import MAX_TOOL_ROUNDS, add_usage, run_tool_calls, tool_round_kwargs

logger = logging.getLogger(__name__)

# Keep context small: compact early and keep fewer turns to reduce memory and token use.
MAX_SESSION_MESSAGES = 24
COMPACT_AFTER = 12
COMPACT_KEEP_RECENT = 10
COMPACT_CHAR_LIMIT = 800

# The system prompt asks the model to end replies with a machine-readable
# follow-up line: "FOLLOWUPS: q1 | q2 | q3". It is stripped from every stored,
# cached, and returned reply; the parsed questions ride on the SSE done event.
FOLLOWUPS_MARKER = "FOLLOWUPS:"

EMPTY_REPLY_FALLBACK = (
    "I couldn't generate a response just now. "
    "Please try asking in a different way."
)
UNEXPECTED_ERROR_MESSAGE = "An unexpected error occurred. Please try again."

# Pre-cached responses for starter suggestion chips (populated lazily on first hit).
# Key = lowercased/stripped question text, Value = cached reply string.
_starter_cache: dict[str, str] = {}
# Entries must end with "?" to match starter_cache_key's normalization.
STARTER_QUESTIONS = frozenset({
    "what's dakota's background?",
    "tell me about dakota's ai projects?",
    "what can dakota do for my company?",
    "how was this site built?",
})


def split_followups(reply_text: str) -> tuple[str, list[str]]:
    """Split the trailing FOLLOWUPS marker line off a model reply."""
    lines = reply_text.rstrip().split("\n")
    if lines and lines[-1].strip().startswith(FOLLOWUPS_MARKER):
        raw = lines[-1].strip()[len(FOLLOWUPS_MARKER):]
        followups = [q.strip() for q in raw.split("|") if q.strip()][:3]
        return "\n".join(lines[:-1]).rstrip(), followups
    return reply_text, []


def starter_cache_key(message: str) -> str:
    return message.lower().strip().rstrip("?") + "?"


def get_cached_starter(cache_key: str) -> str | None:
    return _starter_cache.get(cache_key)


def cache_starter_reply(cache_key: str, reply_text: str) -> None:
    if cache_key in STARTER_QUESTIONS:
        _starter_cache[cache_key] = reply_text


def clear_starter_cache() -> None:
    _starter_cache.clear()


def sse(event: str, data: dict[str, Any]) -> str:
    """Format one SSE frame. json.dumps guarantees single-line data."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def visitor_session_key(visitor_id: str, session_id: str) -> str:
    """The store key for one conversation: the visitor identity plus the
    session id the client sent.

    A session id alone used to be enough to read a conversation (SEC-01),
    and the client chooses it: two callers that both picked "session-1"
    shared one history. Bound to the visitor, an id only ever reaches that
    visitor's own conversations. A caller with no stable identity (a client
    that keeps no cookie, or an MCP caller with no trustworthy client IP)
    is a new visitor on every request, so it has no conversation memory.
    """
    return f"{visitor_id}:{session_id}"


@dataclass(frozen=True)
class ChatTurnContext:
    """Validated identity + input for one chat turn. ``session_id`` is what
    the client sent and gets back; ``conversation_key`` is where the turn's
    history and per-conversation flags are stored."""

    session_id: str
    visitor_id: str
    message: str
    conversation_key: str
    # Prompt-injection rules the message matched (log-only, never blocks).
    injection_rules: tuple[str, ...] = ()


def log_refusal(
    reason: str, status_code: int, request: Request, settings: Settings, visitor_id: str
) -> None:
    """Log one refused request as an event, and tag the current span.

    ``reason`` is a fixed code, never visitor text, so a log query can count
    refusals by kind: rate_limited, daily_budget, empty_message,
    message_too_long, not_configured, free_limit, ip_daily_cap,
    ip_unlocked_daily_cap, blocked_too_often, for fit analyses jd_rate_limited,
    brief_without_analysis, jd_daily_limit, and for the password form
    unlock_wrong_password, unlock_rate_limited, unlock_daily_cap. The other
    two daily fit caps log jd_ip_daily_limit and jd_global_daily_limit. The
    visitor id is hashed the way the analytics files hash ids; the live id
    is what the visitor's cookie carries, so it never reaches the logs.
    """
    logger.info(
        "Request refused: reason=%s status=%d path=%s visitor=%s",
        reason, status_code, request.url.path,
        anonymize_session_id(visitor_id, settings.session_hash_secret),
    )
    record_refusal(reason)


async def run_chat_guardrails(
    payload: ChatRequest,
    request: Request,
    store: SessionStore,
    settings: Settings,
    *,
    max_chars: int | None = None,
    consume_quota: bool = True,
    visitor_id: str | None = None,
) -> ChatTurnContext:
    """Run every pre-generation guardrail. Raises HTTPException before any
    stream starts, so error handling is identical for both chat endpoints.

    ``visitor_id`` overrides the cookie identity for callers that hold no
    cookies (the MCP tools derive one from the client IP)."""
    session_id = payload.session_id or str(uuid4())
    if visitor_id is None:
        visitor_id, _ = resolve_visitor_id(request, settings)

    # Session cleanup: remove old sessions periodically
    expired_count = await store.cleanup_expired(settings.session_max_age_seconds)
    if expired_count > 0:
        logger.info(f"Cleaned up {expired_count} expired sessions")
    await store.cleanup_stale_rate_limits()

    # Rate limiting: prevent abuse (default key = client IP)
    rate_limit_key = get_client_ip(request, settings)
    allowed = await store.check_rate_limit(
        rate_limit_key,
        max_requests=settings.rate_limit_requests_per_minute
    )
    if not allowed:
        log_refusal("rate_limited", 429, request, settings, visitor_id)
        raise HTTPException(
            status_code=429,
            detail=(
                "Rate limit exceeded. Please wait a moment before sending "
                "another message. This helps ensure fair access for all visitors."
            ),
        )

    # Daily conversation budget: atomically reserve BEFORE the model call.
    # Endpoints release the unit when generation fails on our side. A client
    # disconnect keeps it spent: the model call is already billed.
    # The limit is env-tunable (DAILY_CONVERSATION_LIMIT on Railway).
    today = date.today().isoformat()
    if not await store.reserve_daily_conversation(today, settings.daily_conversation_limit):
        log_refusal("daily_budget", 503, request, settings, visitor_id)
        raise HTTPException(status_code=503, detail=BUSY_MESSAGE)

    # Input bounds (before consuming chat quota). Any rejection below returns
    # the reserved daily unit — client errors must not consume budget.
    async def _reject(reason: str, exc: HTTPException) -> None:
        await store.release_daily_conversation(today)
        log_refusal(reason, exc.status_code, request, settings, visitor_id)
        raise exc

    # The length cap applies to the raw text, so invisible padding cannot
    # smuggle a longer input past it, and it bounds the injection scan below.
    raw_message = (payload.message or "").strip()
    limit_chars = max_chars or settings.max_user_message_chars
    if len(raw_message) > limit_chars:
        await _reject("message_too_long", HTTPException(
            status_code=413,
            detail=f"Message too long (max {limit_chars} characters).",
        ))
    # The model only ever sees the visible text (prompt_injection.py).
    message = strip_invisible_text(raw_message).strip()
    if not message:
        await _reject(
            "empty_message", HTTPException(status_code=400, detail="Message cannot be empty.")
        )

    if not settings.anthropic_api_key:
        await _reject("not_configured", HTTPException(
            status_code=503,
            detail="Anthropic API key not configured. Set ANTHROPIC_API_KEY.",
        ))

    # Identity rows are written only now, for a request that passed the rate
    # limit, the daily reservation and the input bounds. A refused request
    # leaves nothing behind, so a client cannot grow the store by sending
    # requests that will never be answered (two rows per request used to be
    # written before any check ran). The visitor row must be refreshed before
    # the quota check below reads it: its metadata carries quota/unlock state,
    # and without a fresh last_access, cleanup_expired would wipe it and reset
    # the quota.
    conversation_key = visitor_session_key(visitor_id, session_id)
    await store.update_metadata(conversation_key)
    await store.update_metadata(visitor_id)

    # Chat limit protection: free users limited to N exchanges (atomic
    # check+increment), keyed to the visitor id. JD analyses skip this — they
    # draw from their own daily budget so the recruiter happy path never
    # dead-ends on chat quota.
    if consume_quota:
        allowed, reason = await store.check_and_increment_limit(
            visitor_id, settings.free_chat_limit
        )
        if not allowed:
            await _reject("free_limit", HTTPException(status_code=403, detail=reason))

    # Hard per-IP daily cap on token-spending requests. Keyed to the client IP,
    # so it survives dropping/rotating the visitor cookie: no single IP can
    # drain the global daily budget. Password-unlocked (unlimited) visitors have
    # a higher cap with its own counter, so they never use up the free visitors'
    # share on the same network. Only enforced when the real client IP is
    # trusted (trust_proxy_headers); otherwise every visitor collapses to the
    # proxy IP and the cap would lock out the whole site, so it fails open.
    if settings.trust_proxy_headers:
        unlocked = (
            await store.get_remaining_quota(visitor_id, settings.free_chat_limit)
            is None
        )
        scope, ip_cap = (
            ("ip_unlocked", settings.per_ip_unlocked_daily_limit)
            if unlocked
            else ("ip", settings.per_ip_daily_limit)
        )
        # Too many messages the input check stopped (finish_blocked_turn).
        blocked_cap = 0 if unlocked else settings.blocked_message_daily_limit
        if blocked_cap > 0 and (
            await store.get_scoped_count(rate_limit_key, "blocked", today) >= blocked_cap
        ):
            if consume_quota:
                await store.release_chat_limit(visitor_id)
            await _reject(
                "blocked_too_often",
                HTTPException(status_code=403, detail=BLOCKED_LIMIT_MESSAGE),
            )
        if ip_cap > 0 and not await store.check_and_increment_scoped_limit(
            rate_limit_key, scope, ip_cap, today
        ):
            # Refund the chat unit just consumed so an IP-capped request
            # charges neither the visitor's free quota nor the daily budget.
            if consume_quota:
                await store.release_chat_limit(visitor_id)
            if unlocked:
                await _reject(
                    "ip_unlocked_daily_cap",
                    HTTPException(status_code=429, detail=UNLOCKED_DAILY_LIMIT_MESSAGE),
                )
            await _reject(
                "ip_daily_cap",
                HTTPException(status_code=403, detail=IP_DAILY_LIMIT_MESSAGE),
            )

    # Log-only: a match never blocks or changes the turn (prompt_injection.py).
    # The scan runs after the length check, so its input is bounded. The
    # conversation hash is the one the analytics row carries, so an operator
    # can find the attempt in the export; the text itself is never logged.
    injection_rules = detect_injection(raw_message)
    if injection_rules:
        logger.warning(
            "Possible prompt injection (logged, not blocked): rules=%s path=%s "
            "conversation=%s",
            ",".join(injection_rules), request.url.path,
            anonymize_session_id(conversation_key, settings.session_hash_secret),
        )

    return ChatTurnContext(
        session_id=session_id, visitor_id=visitor_id, message=message,
        conversation_key=conversation_key, injection_rules=injection_rules,
    )


def start_answer_check(
    message: str, reply_text: str, conversation_key: str, settings: Settings
) -> None:
    """Hand a fresh answer to the log-only Jev review (app/answer_check.py).
    Runs in the background; the visitor never waits on it."""
    schedule_answer_check(
        message, reply_text, settings,
        conversation=anonymize_session_id(conversation_key, settings.session_hash_secret),
    )


async def compact_session_history(conversation_key: str, store: SessionStore) -> None:
    """Compact session history to prevent unbounded growth."""
    history = await store.get_history(conversation_key)
    if len(history) <= COMPACT_AFTER:
        return

    early = history[:-COMPACT_KEEP_RECENT]
    recent = history[-COMPACT_KEEP_RECENT:]

    def _extract_text(msg: dict) -> str:
        parts = []
        for block in msg.get("content", []):
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return " ".join(parts).strip()

    summary_lines: list[str] = []
    for msg in early:
        role = msg.get("role", "unknown")
        text = _extract_text(msg)
        if text:
            summary_lines.append(f"{role.capitalize()}: {text}")

    summary_text = "\n".join(summary_lines)[:COMPACT_CHAR_LIMIT]
    # Anthropic's Messages API only accepts "user"/"assistant" roles in `messages`,
    # so the compacted summary must be a user turn.
    summary_message = {
        "role": "user",
        "content": [
            {
                "type": "text",
                "text": (
                    "Earlier conversation summary (compacted for context):\n"
                    f"{summary_text}"
                ),
            }
        ],
    }

    new_history = [summary_message, *recent]
    if len(new_history) > MAX_SESSION_MESSAGES:
        new_history = new_history[-MAX_SESSION_MESSAGES:]

    await store.set_history(conversation_key, new_history)


def build_chat_context(
    message: str,
    rag_pipeline: RAGPipeline | None,
    settings: Settings,
) -> tuple[list[dict[str, Any]], bool, list[dict[str, Any]]]:
    """Build the system blocks (prompt, then resume context) for one turn.

    Blocking (RAG embed + search); call via asyncio.to_thread.
    """
    system_prompt = load_system_prompt()
    if settings.use_rag and rag_pipeline is not None:
        with retrieval_span(message) as span:
            resume_context, used_rag, sources = retrieve_rag_context(
                rag_pipeline, message, 4, 0.30
            )
            record_retrieval(span, used_rag, sources)
        context_label = "RETRIEVED CONTEXT" if used_rag else "RESUME DATA"
    else:
        resume_context = load_resume_context()
        context_label = "RESUME DATA"
        used_rag = False
        sources = []
    context = f"[{context_label}]\n{resume_context}"
    return system_blocks(system_prompt, context, context_is_static=not used_rag), used_rag, sources


async def prepare_generation(
    message: str,
    rag_pipeline: RAGPipeline | None,
    client: AsyncAnthropic,
    settings: Settings,
) -> tuple[list[dict[str, Any]], bool, list[dict[str, Any]], str, str]:
    """Run context retrieval and model routing concurrently (routing must not
    add serial time-to-first-token). A route_reason of BLOCKED_ROUTE means the
    input check stopped the message: do not generate, finish_blocked_turn."""
    (system, used_rag, sources), (model_id, route_reason) = await asyncio.gather(
        asyncio.to_thread(build_chat_context, message, rag_pipeline, settings),
        _traced_route(message, client, settings),
    )
    return system, used_rag, sources, model_id, route_reason


async def _traced_route(
    message: str, client: AsyncAnthropic, settings: Settings
) -> tuple[str, str]:
    # Its own coroutine so the route span opens inside the task gather
    # starts for it, beside the retrieval span rather than around it.
    with route_span() as span:
        model_id, route_reason = await route_model(message, client, settings)
        record_route(span, model_id, route_reason)
    return model_id, route_reason


@contextmanager
def keep_finished_answer() -> Iterator[None]:
    """Log a storage failure instead of raising it. By the time a turn is
    saved the visitor has the answer on screen, and an error event would make
    the page replace it with an apology. They lose only the memory of the turn."""
    try:
        yield
    except Exception:
        logger.exception("Could not save a finished turn; the visitor keeps the answer")


async def persist_chat(
    store: SessionStore,
    settings: Settings,
    conversation_key: str,
    message: str,
    reply_text: str,
    *,
    history_was_empty: bool,
    cache_key: str,
    model_id: str = "",
    route_reason: str = "",
    cacheable: bool = True,
    usage: dict[str, int] | None = None,
    prompt_version: str = "",
) -> None:
    """Post-generation bookkeeping. reply_text must already be FOLLOWUPS-stripped.
    (The daily budget was reserved up front in the guardrails.)"""
    # Cache response for starter questions (populate lazily on first real answer).
    # cacheable is False when reply_text was cut short or is a canned fallback,
    # so a transient blip on the first click never latches as the chip's answer.
    if cacheable and history_was_empty:
        cache_starter_reply(cache_key, reply_text)

    with keep_finished_answer():
        await store.append_message(conversation_key, "user", message)
        await store.append_message(conversation_key, "assistant", reply_text)
        await compact_session_history(conversation_key, store)

    cost_usd = estimate_cost_usd(model_id, usage) if usage and model_id else None
    if usage:
        logger.info(
            "Model usage: model=%s route=%s prompt=%s input=%d cache_read=%d "
            "cache_write=%d output=%d est_cost_usd=%s",
            model_id, route_reason, prompt_version or "-", usage["input_tokens"],
            usage["cache_read_input_tokens"], usage["cache_creation_input_tokens"],
            usage["output_tokens"], cost_usd,
        )

    # Log query for analytics (gitignored files; a hash of the conversation
    # key, never the live visitor or session id)
    await asyncio.to_thread(
        log_query,
        anonymize_session_id(conversation_key, settings.session_hash_secret),
        message,
        reply_text,
        model_id,
        route_reason,
        usage=usage,
        cost_usd=cost_usd,
        prompt_version=prompt_version,
    )


async def finish_blocked_turn(
    store: SessionStore, settings: Settings, request: Request, ctx: ChatTurnContext
) -> None:
    """Bookkeeping for a message the input check stopped (app/input_check.py).

    No model ran, so the site-wide daily unit goes back: a flood of blocked
    messages must not use up the budget other visitors need. The visitor's
    own units stay spent, and the message counts toward the blocked-message
    limit of their IP, unless they hold the password. It never enters the
    conversation history, so it cannot steer a later answer."""
    today = date.today().isoformat()
    await store.release_daily_conversation(today)
    unlocked = (
        await store.get_remaining_quota(ctx.visitor_id, settings.free_chat_limit) is None
    )
    if settings.trust_proxy_headers and not unlocked:
        await store.check_and_increment_scoped_limit(
            get_client_ip(request, settings), "blocked",
            settings.blocked_message_daily_limit, today,
        )
    await asyncio.to_thread(
        log_query,
        anonymize_session_id(ctx.conversation_key, settings.session_hash_secret),
        ctx.message,
        BLOCKED_REPLY,
        "",
        BLOCKED_ROUTE,
    )


async def persist_cached_reply(
    store: SessionStore,
    settings: Settings,
    conversation_key: str,
    message: str,
    reply_text: str,
) -> None:
    """Persist a starter-cache hit: history plus analytics, no model metadata."""
    with keep_finished_answer():
        await store.append_message(conversation_key, "user", message)
        await store.append_message(conversation_key, "assistant", reply_text)
    await asyncio.to_thread(
        log_query,
        anonymize_session_id(conversation_key, settings.session_hash_secret),
        message,
        reply_text,
    )



async def create_with_tools(
    client: AsyncAnthropic,
    model: str,
    system: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    user_text: str,
    settings: Settings,
    *,
    prompt_version: str = "",
) -> tuple[str, dict[str, int] | None, bool]:
    """A non-streaming answer with the manual tool-use loop.

    Each request is one chat span. When Claude stops to call a tool, the
    tool runs (an execute_tool span), its result goes back as a user turn,
    and Claude is asked again. Returns the reply text from every round, the
    summed token usage, and whether the reply is complete. The tool exchange
    stays inside this turn: only the final reply is saved to the conversation
    history.
    """
    messages = list(messages)
    texts: list[str] = []
    usage: dict[str, int] | None = None
    for round_index in range(MAX_TOOL_ROUNDS + 1):
        with chat_span(
            model, settings.anthropic_max_tokens, user_text, prompt_version
        ) as span:
            response = await complete_message(
                client,
                model=model,
                max_tokens=settings.anthropic_max_tokens,
                **effort_kwargs(settings),
                **tool_round_kwargs(round_index),
                system=system,
                messages=messages,
            )
            record_chat_response(span, response)
        usage = add_usage(usage, usage_record(response))
        text = "".join(b.text for b in response.content if b.type == "text")
        if text:
            texts.append(text)
        if getattr(response, "stop_reason", None) != "tool_use":
            break
        # Send back the whole assistant message (tool_use blocks, and any
        # thinking blocks, unchanged), then the results in one user message.
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": run_tool_calls(response.content)})
    return "\n\n".join(texts), usage, reply_is_complete(response, model)


@dataclass(frozen=True)
class JsonChatResult:
    reply: str
    session_id: str
    visitor_id: str
    sources: list[dict[str, Any]]
    used_rag: bool


async def run_json_chat_turn(
    payload: ChatRequest,
    request: Request,
    store: SessionStore,
    settings: Settings,
    pipeline: RAGPipeline | None,
    *,
    visitor_id: str | None = None,
) -> JsonChatResult:
    """One complete non-streaming chat turn: guardrails, starter cache,
    retrieval plus routing, generation with the primary-model fallback,
    refunds on failure, persistence.

    Shared by POST /api/chat and the MCP ``ask`` tool, so quota accounting is
    identical by construction. Raises HTTPException with the same statuses
    and visitor-facing messages as the route."""
    ctx = await run_chat_guardrails(payload, request, store, settings, visitor_id=visitor_id)
    session_id, message = ctx.session_id, ctx.message
    today = date.today().isoformat()
    # The caller's span (the route's invoke_workflow, or the MCP tool's
    # execute_tool) is the turn's root here.
    record_injection_signal(ctx.injection_rules)

    async def _refund_on_error() -> None:
        # The visitor got an error, not an answer: return the reserved daily
        # budget unit AND the chat-quota unit consumed in the guardrails, so
        # an upstream 5xx never burns one of their few free exchanges.
        await store.release_daily_conversation(today)
        await store.release_chat_limit(ctx.visitor_id)

    # Starter question cache: instant responses for suggestion chips.
    # Only used when it's the first message in a session (no history yet).
    cache_key = starter_cache_key(message)
    history = await store.get_history(ctx.conversation_key)
    cached_reply = get_cached_starter(cache_key) if not history else None
    if cached_reply is not None:
        # Cache hit makes no model call, so return the daily unit reserved in
        # the guardrails: a free response must not consume the model budget.
        await store.release_daily_conversation(today)
        await persist_cached_reply(
            store, settings, ctx.conversation_key, message, cached_reply
        )
        return JsonChatResult(
            reply=cached_reply, session_id=session_id, visitor_id=ctx.visitor_id,
            sources=[], used_rag=False,
        )

    client = make_anthropic_client(settings)
    try:
        system, used_rag, sources, model_id, route_reason = (
            await prepare_generation(message, pipeline, client, settings)
        )
    except RuntimeError as exc:
        logger.exception("Failed to load prompt or resume data")
        await _refund_on_error()
        raise HTTPException(status_code=500, detail=GENERIC_CHAT_ERROR) from exc
    if route_reason == BLOCKED_ROUTE:
        await finish_blocked_turn(store, settings, request, ctx)
        return JsonChatResult(
            reply=BLOCKED_REPLY, session_id=session_id, visitor_id=ctx.visitor_id,
            sources=[], used_rag=False,
        )
    # The first system block is the instruction prompt (system_blocks).
    prompt_version = prompt_fingerprint(system[0]["text"])

    # Same routed-model fallback as the streaming path: a failure on the
    # cheaper model retries once on the known-good primary model.
    candidate_models = [model_id]
    if model_id != settings.anthropic_model:
        candidate_models.append(settings.anthropic_model)

    try:
        reply_text, usage, complete = None, None, False
        for attempt_index, attempt_model in enumerate(candidate_models):
            try:
                reply_text, usage, complete = await create_with_tools(
                    client, attempt_model, system,
                    build_api_messages(history, message), message, settings,
                    prompt_version=prompt_version,
                )
                model_id = attempt_model
                break
            except AnthropicError:
                if attempt_index + 1 >= len(candidate_models):
                    raise
                logger.warning(
                    "Routed model %s failed; falling back to primary model",
                    attempt_model,
                )
    except RateLimitError as exc:
        logger.warning("Anthropic rate limit or spending cap hit")
        await _refund_on_error()
        raise HTTPException(status_code=503, detail=BUSY_MESSAGE) from exc
    except AnthropicError as exc:
        logger.exception("Anthropic API request failed after retries")
        await _refund_on_error()
        raise HTTPException(status_code=502, detail=GENERIC_CHAT_ERROR) from exc
    except Exception as exc:  # pragma: no cover - unexpected errors
        logger.exception("Unexpected error during chat request")
        await _refund_on_error()
        raise HTTPException(status_code=500, detail=UNEXPECTED_ERROR_MESSAGE) from exc

    had_text = bool(reply_text)
    if not reply_text:
        reply_text = EMPTY_REPLY_FALLBACK
    reply_text, _ = split_followups(reply_text)

    await persist_chat(
        store, settings, ctx.conversation_key, message, reply_text,
        history_was_empty=not history, cache_key=cache_key,
        model_id=model_id, route_reason=route_reason,
        cacheable=had_text and complete, usage=usage,
        prompt_version=prompt_version,
    )
    if had_text:
        start_answer_check(message, reply_text, ctx.conversation_key, settings)
    return JsonChatResult(
        reply=reply_text, session_id=session_id, visitor_id=ctx.visitor_id,
        sources=sources, used_rag=used_rag,
    )
