"""Password unlock: grants unlimited access to the visitor identity."""

from __future__ import annotations

import hmac
from datetime import date

from fastapi import APIRouter, Request, Response

from app.chat_service import log_refusal
from app.dependencies import app_settings
from app.identity import get_client_ip, resolve_visitor_id, set_visitor_cookie
from app.schemas import UnlockRequest, UnlockResponse
from app.session_store import get_session_store

router = APIRouter(prefix="/api")

# Wrong passwords allowed per client IP per day. Generous for a visitor who
# mistypes; the right password never uses one up.
WRONG_PASSWORDS_PER_DAY = 20


@router.post("/unlock")
async def unlock_chat(
    payload: UnlockRequest, request: Request, response: Response
) -> UnlockResponse:
    """
    Unlock unlimited chat access with password.
    Dakota shares the password; the public resume PDF does not carry it.

    Unlock is granted to the server-minted visitor identity, so it
    survives cleared localStorage and new session ids. This may be the
    visitor's first request — the cookie is minted and set here too.
    """
    settings = app_settings(request)
    store = get_session_store()
    visitor_id, _ = resolve_visitor_id(request, settings)
    set_visitor_cookie(response, visitor_id, settings)

    # Rate limit brute-force attempts per IP AND per visitor identity
    # (5 per minute each).
    client_ip = get_client_ip(request, settings)
    ip_allowed = await store.check_rate_limit(
        f"unlock:{client_ip}", max_requests=5, window=60.0
    )
    visitor_allowed = await store.check_rate_limit(
        f"unlock:visitor:{visitor_id}", max_requests=5, window=60.0
    )
    if not (ip_allowed and visitor_allowed):
        log_refusal("unlock_rate_limited", 200, request, settings, visitor_id)
        return UnlockResponse(
            success=False,
            message="Too many attempts. Please wait a moment and try again."
        )

    # Check if password is configured
    if not settings.chat_password:
        return UnlockResponse(
            success=False,
            message="Chat password not configured."
        )

    # A daily unit is taken before the comparison and given back when the
    # password is right, so parallel requests cannot pass the cap. Like the
    # daily chat cap, it needs a trusted client IP: without one, every visitor
    # would share a single counter.
    today = date.today().isoformat()
    if settings.trust_proxy_headers and not await store.check_and_increment_scoped_limit(
        client_ip, "unlock", WRONG_PASSWORDS_PER_DAY, today
    ):
        log_refusal("unlock_daily_cap", 200, request, settings, visitor_id)
        return UnlockResponse(
            success=False,
            message="Too many attempts today. Please try again tomorrow."
        )

    # Verify password (case-insensitive, constant-time comparison). Compared
    # as bytes: compare_digest raises TypeError for a str with non-ASCII
    # characters, which turned a wrong password into a 500.
    provided = payload.password.strip().lower()
    if not provided or not hmac.compare_digest(
        provided.encode("utf-8"), settings.chat_password.lower().encode("utf-8")
    ):
        log_refusal("unlock_wrong_password", 200, request, settings, visitor_id)
        return UnlockResponse(
            success=False,
            message="Incorrect password. Email dakotaradigan@gmail.com to get it."
        )
    if settings.trust_proxy_headers:
        await store.release_scoped_limit(client_ip, "unlock", today)

    # Grant unlimited access to the visitor identity
    await store.update_metadata(visitor_id)
    await store.set_unlimited(visitor_id, True)

    return UnlockResponse(
        success=True,
        message="Unlimited chat access granted! Continue the conversation."
    )
