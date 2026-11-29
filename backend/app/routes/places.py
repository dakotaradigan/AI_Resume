"""Bounded place lookup, independently testable with the existing Railway key."""

from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.identity import get_client_ip
from app.places_service import PlacesLookupError, find_landmark
from app.session_store import get_session_store

router = APIRouter(prefix="/api/places")
logger = logging.getLogger(__name__)


class LandmarkRequest(BaseModel):
    location: str = Field(min_length=2, max_length=160)


@router.get("/status")
async def status(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    settings = request.app.state.settings
    return {"lookup_available": bool(settings.google_maps_api_key and settings.places_daily_limit > 0)}


@router.post("/landmark")
async def landmark(payload: LandmarkRequest, request: Request, response: Response):
    settings = request.app.state.settings
    if not settings.google_maps_api_key or settings.places_daily_limit <= 0:
        raise HTTPException(503, "Google landmark lookup is not configured.")
    query = " ".join(payload.location.split())
    if len(query) < 2:
        raise HTTPException(422, "Enter a city, US ZIP or specific place.")
    ip = get_client_ip(request, settings)
    owner = hmac.new(settings.session_hash_secret.encode(), ip.encode(), hashlib.sha256).hexdigest()
    store = get_session_store()
    if not await store.check_rate_limit(f"places:{owner}", 5):
        raise HTTPException(429, "Please wait a minute before looking up another place.")
    # Separate namespace: place requests cannot consume the chat's daily budget.
    day = datetime.now(timezone.utc).date().isoformat()
    if not await store.reserve_daily_conversation(f"{day}:places", settings.places_daily_limit):
        raise HTTPException(429, "Today’s landmark lookup limit has been reached.")
    response.headers["Cache-Control"] = "no-store"
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as http:
            return await find_landmark(query, settings.google_maps_api_key, http)
    except PlacesLookupError as exc:
        raise HTTPException(exc.status_code, str(exc)) from None
    except Exception as exc:
        # Never log upstream exception text or URLs: they can contain the key.
        logger.warning("Google landmark lookup failed (%s)", type(exc).__name__)
        raise HTTPException(502, "Google landmark lookup is temporarily unavailable.") from None
    # Lookup attempts stay counted, including errors/disconnects: requests may
    # already be billed and invalid inputs must not bypass the Maps spending cap.
