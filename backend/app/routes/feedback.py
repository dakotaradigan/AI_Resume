"""User feedback: thumbs up/down, and presses of the Stop button."""

from __future__ import annotations

import asyncio
import logging
from datetime import date

from analytics.analytics import anonymize_session_id, log_feedback
from fastapi import APIRouter, HTTPException, Request

from app.dependencies import app_settings
from app.identity import get_client_ip
from app.schemas import FeedbackRequest, StopEventRequest
from app.session_store import get_session_store
from app.telemetry import record_stop_event

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

# Accepted feedback entries per client IP per day.
FEEDBACK_PER_DAY = 50


@router.post("/feedback")
async def submit_feedback(payload: FeedbackRequest, request: Request):
    """Log user feedback (thumbs up/down)."""
    settings = app_settings(request)
    store = get_session_store()

    # Rate limit: prevent unbounded writes to the feedback log
    client_ip = get_client_ip(request, settings)
    allowed = await store.check_rate_limit(f"feedback:{client_ip}", max_requests=10, window=60.0)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too much feedback at once. Please wait a moment and try again.",
        )
    # Each entry is kept for 90 days, so one address can only add so many.
    if settings.client_ip_is_visitor and not await store.check_and_increment_scoped_limit(
        client_ip, "feedback", FEEDBACK_PER_DAY, date.today().isoformat()
    ):
        raise HTTPException(
            status_code=429,
            detail="That is a lot of feedback for one day. Thank you! Please come back tomorrow.",
        )

    await asyncio.to_thread(
        log_feedback,
        anonymize_session_id(payload.session_id, settings.session_hash_secret),
        payload.rating,
        payload.comment,
        payload.trigger
    )
    return {"success": True}


@router.post("/stop-event", status_code=204)
async def submit_stop_event(payload: StopEventRequest, request: Request) -> None:
    """Record that the visitor stopped an answer (a trace span and a log line).

    The server alone can't tell Stop from a closed tab or a dropped
    connection, and never sees a stop during the paced reveal, so the
    browser reports it. Counts only; no question or answer text.
    """
    settings = app_settings(request)
    store = get_session_store()
    rate_limit_key = f"stop-event:{get_client_ip(request, settings)}"
    if not await store.check_rate_limit(rate_limit_key, max_requests=20, window=60.0):
        raise HTTPException(status_code=429, detail="Too many requests.")

    logger.info(
        "Visitor stopped a %s answer (phase=%s, shown=%d of %d chars, after %d ms)",
        payload.kind, payload.phase, payload.chars_shown,
        payload.chars_received, payload.elapsed_ms,
    )
    record_stop_event(
        payload.session_id,
        settings,
        kind=payload.kind,
        phase=payload.phase,
        chars_shown=payload.chars_shown,
        chars_received=payload.chars_received,
        elapsed_ms=payload.elapsed_ms,
    )
