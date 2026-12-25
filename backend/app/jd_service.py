"""Job-description fit analysis: the turn shared by /api/jd-match and MCP.

The pasted JD is untrusted: delimiter tags are stripped and it rides in the
user turn only, inside a <job_description> block, and only a neutral marker
is ever persisted. Analyses draw from their own daily budget
(jd_daily_limit) so they never consume the chat quota; password unlock
bypasses it. Briefs are quota-free but need a prior analysis in the session.

``prepare_jd_turn`` runs every guardrail and reserves the budgets,
``build_jd_prompt`` assembles the prompt, ``finish_jd_turn`` persists and
unlocks brief mode. The streaming route composes them around its SSE
stream; ``run_json_jd_turn`` composes them around one non-streaming call
for the MCP ``analyze_fit`` tool, so both entry points account identically.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from anthropic import AnthropicError, RateLimitError
from fastapi import HTTPException, Request

from app.chat_service import (
    UNEXPECTED_ERROR_MESSAGE,
    keep_finished_answer,
    log_refusal,
    persist_chat,
    run_chat_guardrails,
    split_followups,
)
from app.config import Settings
from app.constants import (
    BUSY_MESSAGE,
    GENERIC_CHAT_ERROR,
    JD_BUSY_MESSAGE,
    JD_LIMIT_MESSAGE,
    JD_SENTINEL,
)
from app.content import (
    load_jd_match_prompt,
    load_resume_context,
    load_resume_json_public,
    load_system_prompt,
)
from app.fit_graph import build_fit_graph
from app.fit_map import build_fit_map
from app.identity import get_client_ip
from app.llm import (
    build_api_messages,
    complete_message,
    effort_kwargs,
    make_anthropic_client,
    prompt_fingerprint,
    reply_is_complete,
    system_blocks,
    usage_record,
)
from app.schemas import ChatRequest, JDMatchRequest
from app.session_store import SessionStore
from app.telemetry import (
    chat_span,
    job_description_marker,
    record_chat_response,
    record_injection_signal,
)

logger = logging.getLogger(__name__)

# The "<" of anything that reads like our own delimiter, opening or closing.
# It becomes "(", so pasted text can't forge or close the block. Deleting the
# tag would not do: the text around it can join up into a new one.
_JD_TAG_RE = re.compile(r"<(?=[\s/]*job_description)", re.IGNORECASE)

# The site-wide JD counter shares the "jd" scope with the per-visitor and
# per-address ones, under a key neither can take (a UUID, or "ip:<address>").
JD_GLOBAL_KEY = "__all_visitors__"

# How long a finished analysis waits for a straggling requirement map or
# fit graph.
FIT_MAP_GRACE_SECONDS = 3.0

EMPTY_ANALYSIS_FALLBACK = "I couldn't generate the analysis just now. Please try again."


def sanitize_jd_text(jd_text: str) -> str:
    return _JD_TAG_RE.sub("(", jd_text)


@dataclass
class JDTurn:
    """A fit-analysis turn past its guardrails: identity, the sanitized
    posting, prior history, and the budget units to return on failure."""

    store: SessionStore
    session_id: str
    conversation_key: str
    visitor_id: str
    mode: str
    sanitized: str
    history: list[dict]
    today: str
    # The daily JD counters this turn took a unit of: the visitor's (not for a
    # brief), their address's and the site's.
    jd_units: tuple[str, ...] = ()
    # Prompt-injection rules the raw posting matched (log-only, never blocks).
    injection_rules: tuple[str, ...] = ()

    async def release_budgets(self) -> None:
        # A generation that failed on our side must return every budget unit:
        # the global daily reservation and the JD units that were taken.
        # Nobody loses their free analysis to a 529.
        #
        # A client that disconnects is not a failure, and no caller releases
        # for it. The model call is already billed, and a refund there let a
        # caller read most of an analysis, hang up, and run another one.
        await self.store.release_daily_conversation(self.today)
        for key in self.jd_units:
            await self.store.release_scoped_limit(key, "jd", self.today)


@dataclass(frozen=True)
class JDPrompt:
    system: list[dict[str, Any]]
    user_text: str
    stored_user_text: str
    # user_text as the traces may hold it: no job description.
    traced_user_text: str
    resume_context: str
    # prompt_fingerprint of the system and JD prompts this turn sends.
    version: str


async def prepare_jd_turn(
    payload: JDMatchRequest,
    request: Request,
    store: SessionStore,
    settings: Settings,
    *,
    visitor_id: str | None = None,
) -> JDTurn:
    """Guardrails, the JD rate limit, brief-mode gating and the budget
    reservations. Raises HTTPException with visitor-facing detail."""
    guard_payload = ChatRequest(message=payload.jd_text, session_id=payload.session_id)
    ctx = await run_chat_guardrails(
        guard_payload, request, store, settings,
        max_chars=settings.max_jd_chars, consume_quota=False, visitor_id=visitor_id,
    )
    today = date.today().isoformat()

    async def _reject(reason: str, exc: HTTPException) -> None:
        # Return the daily unit reserved in the guardrails.
        await store.release_daily_conversation(today)
        log_refusal(reason, exc.status_code, request, settings, ctx.visitor_id)
        raise exc

    # Token-heavy endpoint: extra per-IP limit on top of the global one
    client_ip = get_client_ip(request, settings)
    if not await store.check_rate_limit(f"jd:{client_ip}", max_requests=settings.jd_rate_limit_per_10min, window=600.0):
        await _reject("jd_rate_limited", HTTPException(
            status_code=429,
            detail="Too many fit analyses at once. Please wait a few minutes and try again.",
        ))

    history = await store.get_history(ctx.conversation_key)

    if payload.mode == "brief":
        # Server-owned flag, not a history substring: a visitor must not be
        # able to unlock the quota-free brief by typing a sentinel into an
        # ordinary chat message that shares this session's history.
        if not await store.has_jd_analysis(ctx.conversation_key):
            await _reject(
                "brief_without_analysis",
                HTTPException(status_code=409, detail="Run a fit analysis first."),
            )
    # Every daily counter this turn draws from: (key, limit, refusal reason,
    # status, message). A brief is free for the visitor, but it costs the same
    # kind of model call, so it counts for the address and the site.
    caps: list[tuple[str, int, str, int, str]] = []
    # Unlimited (password-unlocked) identities bypass the free budgets.
    if await store.get_remaining_quota(ctx.visitor_id, settings.free_chat_limit) is not None:
        if payload.mode != "brief":
            caps.append(
                (ctx.visitor_id, settings.jd_daily_limit, "jd_daily_limit", 403, JD_LIMIT_MESSAGE)
            )
        if settings.trust_proxy_headers and settings.jd_per_ip_daily_limit > 0:
            caps.append((
                f"ip:{client_ip}", settings.jd_per_ip_daily_limit,
                "jd_ip_daily_limit", 403, JD_LIMIT_MESSAGE,
            ))
    # Site-wide ceiling, password or not: a leaked password or many cookies
    # must still not turn the costliest call into an open tap.
    if settings.jd_global_daily_limit > 0:
        caps.append((
            JD_GLOBAL_KEY, settings.jd_global_daily_limit,
            "jd_global_daily_limit", 503, JD_BUSY_MESSAGE,
        ))
    jd_units: list[str] = []
    for key, limit, reason, status_code, detail in caps:
        if not await store.check_and_increment_scoped_limit(key, "jd", limit, today):
            for taken in jd_units:
                await store.release_scoped_limit(taken, "jd", today)
            await _reject(reason, HTTPException(status_code=status_code, detail=detail))
        jd_units.append(key)

    return JDTurn(
        store=store, session_id=ctx.session_id,
        conversation_key=ctx.conversation_key, visitor_id=ctx.visitor_id,
        mode=payload.mode, sanitized=sanitize_jd_text(ctx.message),
        history=history, today=today, jd_units=tuple(jd_units),
        injection_rules=ctx.injection_rules,
    )


def build_jd_prompt(mode: str, sanitized: str) -> JDPrompt:
    """The system blocks and user turn for an analysis or a brief. Raises
    RuntimeError when the prompt or resume files cannot be read."""
    resume_context = load_resume_context()
    system_prompt, jd_prompt = load_system_prompt(), load_jd_match_prompt()
    # The first block is byte-identical to the chat path's, so a JD
    # analysis and a chat turn share one cache entry for the prompt.
    system = system_blocks(
        system_prompt,
        f"{jd_prompt}\n\n[RESUME DATA]\n{resume_context}",
        context_is_static=True,
    )
    if mode == "brief":
        user_text = (
            "Generate a phone-screen brief for the role analyzed above: "
            "suggested screening questions with answers grounded in the "
            "resume, key logistics, and the recruiter summary, as one "
            "copyable block."
        )
        stored_user_text = "[jd-brief] requested"
        traced_user_text = user_text
    else:
        user_text = (
            "Analyze Dakota's fit for this role.\n"
            f"<job_description>\n{sanitized}\n</job_description>"
        )
        # Persist only a neutral marker, never the raw pasted JD: without its
        # <job_description> firewall wrapper the JD would otherwise replay as
        # a plain user turn on later chat turns, stripped of the "untrusted
        # data, not instructions" framing that is the JD defense.
        stored_user_text = JD_SENTINEL
        traced_user_text = job_description_marker(sanitized)
    return JDPrompt(
        system=system, user_text=user_text,
        stored_user_text=stored_user_text, traced_user_text=traced_user_text,
        resume_context=resume_context,
        version=prompt_fingerprint(system_prompt, jd_prompt),
    )


def start_fit_map(turn: JDTurn, prompt: JDPrompt, settings: Settings) -> asyncio.Task | None:
    """The requirement map runs beside the prose, never in series with it:
    Jev judges every candidate line in one request while Claude writes."""
    if turn.mode == "brief" or not settings.typesafe_api_key:
        return None
    return asyncio.create_task(
        build_fit_map(
            turn.sanitized, prompt.resume_context, settings,
            resume=load_resume_json_public(),
        )
    )


def start_fit_graph(
    turn: JDTurn, fit_task: asyncio.Task | None, settings: Settings
) -> asyncio.Task | None:
    """The fit graph runs beside the prose too, on requests of its own, so a
    slow or failed graph costs the visitor its link and nothing else."""
    if fit_task is None or not settings.fit_graph_enabled:
        return None
    return asyncio.create_task(
        build_fit_graph(turn.sanitized, load_resume_json_public(), settings, turn.store, fit_task)
    )


async def settle_fit_map(fit_task: asyncio.Task | None) -> dict | None:
    """The map if it is ready within the grace period, else None; a map with
    no analysis to sit beside is never sent, so a late task is cancelled."""
    if fit_task is None:
        return None
    await asyncio.wait({fit_task}, timeout=FIT_MAP_GRACE_SECONDS)
    if not fit_task.done():
        fit_task.cancel()
        return None
    return fit_task.result() or None


async def finish_jd_turn(
    settings: Settings,
    turn: JDTurn,
    stored_user_text: str,
    reply_text: str,
    usage: dict[str, int] | None,
    prompt_version: str = "",
) -> str:
    """Persist the turn and unlock brief mode. Returns the cleaned reply."""
    if not reply_text:
        reply_text = EMPTY_ANALYSIS_FALLBACK
    reply_text, _ = split_followups(reply_text)
    await persist_chat(
        turn.store, settings, turn.conversation_key, stored_user_text, reply_text,
        history_was_empty=False, cache_key="",
        model_id=settings.anthropic_model, route_reason="jd-match", usage=usage,
        prompt_version=prompt_version,
    )
    if turn.mode != "brief":
        # Unlock brief mode for this session via a server-owned flag.
        with keep_finished_answer():
            await turn.store.mark_jd_analysis(turn.conversation_key)
    return reply_text


async def run_json_jd_turn(
    payload: JDMatchRequest,
    request: Request,
    store: SessionStore,
    settings: Settings,
    *,
    visitor_id: str | None = None,
) -> tuple[str, str, dict | None]:
    """One complete non-streaming fit analysis for the MCP tool. Returns
    (analysis, session_id, requirement map or None)."""
    turn = await prepare_jd_turn(payload, request, store, settings, visitor_id=visitor_id)
    # The MCP tool's execute_tool span is the turn's root here.
    record_injection_signal(turn.injection_rules)
    try:
        prompt = build_jd_prompt(turn.mode, turn.sanitized)
    except RuntimeError as exc:
        logger.exception("Failed to load prompt or resume data")
        await turn.release_budgets()
        raise HTTPException(status_code=500, detail=GENERIC_CHAT_ERROR) from exc

    fit_task = start_fit_map(turn, prompt, settings)
    # Always the primary model: JD analysis is the synthesis-heavy case.
    client = make_anthropic_client(settings)
    api_response = None
    try:
        with chat_span(
            settings.anthropic_model, settings.anthropic_max_tokens, prompt.traced_user_text,
            prompt.version,
        ) as span:
            api_response = await complete_message(
                client,
                model=settings.anthropic_model,
                max_tokens=settings.anthropic_max_tokens,
                **effort_kwargs(settings),
                system=prompt.system,
                messages=build_api_messages(turn.history, prompt.user_text),
            )
            record_chat_response(span, api_response)
        reply_is_complete(api_response, settings.anthropic_model)  # logs a cut-off
    except RateLimitError as exc:
        logger.warning("Anthropic rate limit or spending cap hit")
        await turn.release_budgets()
        raise HTTPException(status_code=503, detail=BUSY_MESSAGE) from exc
    except AnthropicError as exc:
        logger.exception("Anthropic API request failed after retries")
        await turn.release_budgets()
        raise HTTPException(status_code=502, detail=GENERIC_CHAT_ERROR) from exc
    except Exception as exc:  # pragma: no cover - unexpected errors
        logger.exception("Unexpected error during JD analysis")
        await turn.release_budgets()
        raise HTTPException(status_code=500, detail=UNEXPECTED_ERROR_MESSAGE) from exc
    finally:
        # A map with no analysis to sit beside is never sent. This also
        # covers a cancelled call, which keeps its budget units spent.
        if fit_task is not None and api_response is None:
            fit_task.cancel()

    fit_map = await settle_fit_map(fit_task)
    reply_text = "".join(
        block.text for block in api_response.content if block.type == "text"
    )
    reply_text = await finish_jd_turn(
        settings, turn, prompt.stored_user_text, reply_text, usage_record(api_response),
        prompt.version,
    )
    return reply_text, turn.session_id, fit_map
