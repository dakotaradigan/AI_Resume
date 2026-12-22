"""One traced request to TypeSafe's /v1/systemone endpoint (Jev).

The model router, the JD requirement map and its grid all send their
questions through post_systemone, so each Jev call is one LLM span in the
trace (tokens, cost, latency) instead of a bare HTTP request.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import Settings
from app.telemetry import jev_span, record_jev_response


async def post_systemone(
    http: httpx.AsyncClient,
    settings: Settings,
    payload: dict[str, Any],
    *,
    purpose: str,
    input_text: str,
    timeout: float,
) -> dict[str, Any]:
    """POST ``payload`` and return the parsed response body.

    Raises on transport errors and non-2xx responses, as a bare ``http.post``
    plus ``raise_for_status`` would; the span is marked failed first.
    ``purpose`` and ``input_text`` are passed to jev_span: ``input_text`` goes
    on a trace, so it must not be a job description.
    """
    with jev_span(purpose, settings.typesafe_model, input_text) as span:
        response = await http.post(
            f"{settings.typesafe_base_url.rstrip('/')}/v1/systemone",
            json=payload,
            headers={"Authorization": f"Bearer {settings.typesafe_api_key}"},
            timeout=timeout,
        )
        response.raise_for_status()
        body = response.json()
        record_jev_response(span, body)
    return body
