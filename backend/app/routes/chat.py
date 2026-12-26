"""Chat endpoints: JSON (/api/chat) and SSE streaming (/api/chat/stream)."""

from __future__ import annotations

import asyncio
import logging
from datetime import date
from typing import AsyncIterator

from anthropic import AnthropicError, RateLimitError
from fastapi import APIRouter, Request, Response
from fastapi.responses import StreamingResponse

from app import chat_service
from app.chat_service import (
    EMPTY_REPLY_FALLBACK,
    UNEXPECTED_ERROR_MESSAGE,
    finish_blocked_turn,
    persist_cached_reply,
    persist_chat,
    prepare_generation,
    run_chat_guardrails,
    run_json_chat_turn,
    split_followups,
    sse,
    starter_cache_key,
)
from app.constants import BLOCKED_REPLY, BUSY_MESSAGE, GENERIC_CHAT_ERROR
from app.dependencies import app_settings, rag_pipeline
from app.identity import set_visitor_cookie
from app.llm import (
    BLOCKED_ROUTE,
    build_api_messages,
    effort_kwargs,
    make_anthropic_client,
    message_stream,
    model_short_label,
    prompt_fingerprint,
    reply_is_complete,
    router_short_label,
    usage_record,
)
from app.schemas import ChatRequest, ChatResponse
from app.session_store import get_session_store
from app.telemetry import (
    chat_span,
    record_chat_response,
    record_conversation,
    record_injection_signal,
    record_usage_if_cut_short,
    record_workflow_output,
    start_workflow_span,
    traced_stream,
    workflow_span,
)
from app.tools import MAX_TOOL_ROUNDS, add_usage, run_tool_calls, tool_round_kwargs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

@router.post("/chat")
async def chat(payload: ChatRequest, request: Request, response: Response) -> ChatResponse:
    """Non-streaming chat. The turn itself lives in chat_service so the MCP
    ``ask`` tool runs the identical pipeline."""
    settings = app_settings(request)
    with workflow_span("chat", payload.message) as span:
        result = await run_json_chat_turn(
            payload, request, get_session_store(), settings, rag_pipeline(request)
        )
        record_conversation(span, result.session_id, settings)
        record_workflow_output(span, result.reply)
    set_visitor_cookie(response, result.visitor_id, settings)
    return ChatResponse(
        reply=result.reply, session_id=result.session_id,
        sources=[s["title"] for s in result.sources], used_rag=result.used_rag,
    )


@router.post("/chat/stream")
async def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    """SSE chat: real pipeline events (retrieval, routing) then token deltas.

    All guardrails raise plain HTTPExceptions BEFORE the stream starts, so
    the frontend's 403-unlock and error handling work exactly as for
    /api/chat. Only failures after headers are sent become `error` events.
    """
    settings = app_settings(request)
    store = get_session_store()
    ctx = await run_chat_guardrails(payload, request, store, settings)
    session_id, message = ctx.session_id, ctx.message
    today = date.today().isoformat()

    cache_key = starter_cache_key(message)
    history = await store.get_history(ctx.conversation_key)
    cached_reply = chat_service.get_cached_starter(cache_key) if not history else None
    quota_remaining = await store.get_remaining_quota(
        ctx.visitor_id, settings.free_chat_limit
    )
    pipeline = rag_pipeline(request)

    async def _refund_on_error() -> None:
        # Streamed an error, not an answer: return the reserved daily budget
        # unit AND the chat-quota unit consumed in the guardrails. (Client
        # disconnects keep the turn — they may have received partial content.)
        await store.release_daily_conversation(today)
        await store.release_chat_limit(ctx.visitor_id)

    async def event_gen() -> AsyncIterator[str]:
        yield sse("session", {"session_id": session_id})

        if cached_reply is not None:
            # Cache hit makes no model call, so return the daily unit
            # reserved in the guardrails — a free response must not consume
            # the model budget.
            await store.release_daily_conversation(today)
            yield sse("status", {"stage": "cached", "state": "done"})
            yield sse("delta", {"text": cached_reply})
            await persist_cached_reply(
                store, settings, ctx.conversation_key, message, cached_reply
            )
            record_workflow_output(turn_span, cached_reply)
            yield sse("done", {
                "reply": cached_reply, "used_rag": False, "sources": [],
                "session_id": session_id, "model": "", "followups": [],
                "quota_remaining": quota_remaining,
            })
            return

        yield sse("status", {"stage": "rag_search", "state": "start"})
        client = make_anthropic_client(settings)
        try:
            system, used_rag, sources, model_id, route_reason = (
                await prepare_generation(message, pipeline, client, settings)
            )
        except RuntimeError:
            logger.exception("Failed to load prompt or resume data")
            await _refund_on_error()
            yield sse("error", {"detail": GENERIC_CHAT_ERROR})
            return
        if route_reason == BLOCKED_ROUTE:
            await finish_blocked_turn(store, settings, request, ctx)
            yield sse("status", {"stage": "blocked", "state": "done"})
            yield sse("delta", {"text": BLOCKED_REPLY})
            record_workflow_output(turn_span, BLOCKED_REPLY)
            yield sse("done", {
                "reply": BLOCKED_REPLY, "used_rag": False, "sources": [],
                "session_id": session_id, "model": "", "followups": [],
                "blocked": True, "quota_remaining": quota_remaining,
            })
            return
        # The first system block is the instruction prompt (system_blocks).
        prompt_version = prompt_fingerprint(system[0]["text"])
        yield sse("status", {
            "stage": "rag_search", "state": "done",
            "used_rag": used_rag, "sources": sources,
        })
        yield sse("status", {
            "stage": "routing", "state": "done",
            "model": model_short_label(model_id), "reason": route_reason,
            "router": router_short_label(route_reason, settings),
        })
        yield sse("status", {"stage": "generation", "state": "start"})

        # Resilience: if the routed (cheaper) model fails — e.g. the org's
        # API key lacks access to it — retry once on the primary model,
        # which is the known-good pre-router path. Only retry when no
        # tokens have streamed yet, so text is never duplicated.
        candidate_models = [model_id]
        if model_id != settings.anthropic_model:
            candidate_models.append(settings.anthropic_model)

        try:
            used_model = model_id
            for attempt_index, attempt_model in enumerate(candidate_models):
                streamed_any = False
                texts: list[str] = []
                usage = None
                messages = build_api_messages(history, message)
                try:
                    # The manual tool-use loop: each request is one chat span.
                    # When Claude stops to call a tool, run it (an execute_tool
                    # span, between chunks so the turn's root is its parent),
                    # send the result back, and stream the next request.
                    for round_index in range(MAX_TOOL_ROUNDS + 1):
                        round_text = ""
                        with chat_span(
                            attempt_model, settings.anthropic_max_tokens, message,
                            prompt_version,
                        ) as span:
                            async with message_stream(
                                client,
                                model=attempt_model,
                                max_tokens=settings.anthropic_max_tokens,
                                **effort_kwargs(settings),
                                **tool_round_kwargs(round_index),
                                system=system,
                                messages=messages,
                            ) as stream:
                                with record_usage_if_cut_short(span, stream):
                                    async for text in stream.text_stream:
                                        if not round_text and texts:
                                            # New round after earlier text:
                                            # keep the two apart on screen.
                                            yield sse("delta", {"text": "\n\n"})
                                        streamed_any = True
                                        round_text += text
                                        yield sse("delta", {"text": text})
                                final = await stream.get_final_message()
                            record_chat_response(span, final)
                        usage = add_usage(usage, usage_record(final))
                        final_text = "".join(
                            b.text for b in final.content if b.type == "text"
                        )
                        if final_text:
                            texts.append(final_text)
                        if getattr(final, "stop_reason", None) != "tool_use":
                            break
                        messages.append({"role": "assistant", "content": final.content})
                        messages.append(
                            {"role": "user", "content": run_tool_calls(final.content)}
                        )
                    complete = reply_is_complete(final, attempt_model)
                    used_model = attempt_model
                    break
                except AnthropicError:
                    is_last = attempt_index + 1 >= len(candidate_models)
                    if is_last or streamed_any:
                        raise
                    logger.warning(
                        "Routed model %s failed; falling back to primary model",
                        attempt_model,
                    )

            reply_text = "\n\n".join(texts)
            had_text = bool(reply_text)
            if not reply_text:
                reply_text = EMPTY_REPLY_FALLBACK
            reply_text, followups = split_followups(reply_text)

            await persist_chat(
                store, settings, ctx.conversation_key, message, reply_text,
                history_was_empty=not history, cache_key=cache_key,
                model_id=used_model, route_reason=route_reason,
                cacheable=had_text and complete, usage=usage,
                prompt_version=prompt_version,
            )
            if had_text:
                chat_service.start_answer_check(
                    message, reply_text, ctx.conversation_key, settings
                )
            record_workflow_output(turn_span, reply_text, followups)
            yield sse("done", {
                "reply": reply_text, "used_rag": used_rag, "sources": sources,
                "session_id": session_id, "model": model_short_label(used_model),
                "router": router_short_label(route_reason, settings),
                "followups": followups, "quota_remaining": quota_remaining,
            })
        except asyncio.CancelledError:
            # The visitor hung up, or a shutdown outlasted its grace period:
            # the async with closes the upstream stream on unwind, and nothing
            # is persisted. The reserved daily unit stays spent. The model call
            # is already billed, and returning the unit let a caller read most
            # of an answer, hang up, and never touch the daily budget.
            logger.info("Stream cancelled mid-answer; skipping persistence")
            raise
        except RateLimitError:
            logger.warning("Anthropic rate limit or spending cap hit")
            await _refund_on_error()
            yield sse("error", {"detail": BUSY_MESSAGE})
        except AnthropicError:
            logger.exception("Anthropic API request failed after retries")
            await _refund_on_error()
            yield sse("error", {"detail": GENERIC_CHAT_ERROR})
        except Exception:  # pragma: no cover - unexpected errors
            logger.exception("Unexpected error during streamed chat")
            await _refund_on_error()
            yield sse("error", {"detail": UNEXPECTED_ERROR_MESSAGE})

    # The turn's root span starts here, after the guardrails passed, and ends
    # with the stream (traced_stream).
    turn_span = start_workflow_span("chat", message)
    record_conversation(turn_span, session_id, settings)
    record_injection_signal(ctx.injection_rules, turn_span)
    streaming_response = StreamingResponse(
        traced_stream(turn_span, event_gen()),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
    set_visitor_cookie(streaming_response, ctx.visitor_id, settings)
    return streaming_response
