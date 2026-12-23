"""Caller telemetry for /mcp: which client calls, what it calls, and why a
request is refused.

Attributes go on FastAPI's server span for the request ("POST /mcp"). The
middleware only watches the messages go by; it never changes one, and a
failure in here costs the attributes, never the caller's answer.

No visitor content: tool arguments, the raw client IP and the raw session id
stay out. A caller controls its own name, version, User-Agent, method and
tool name, so those are cleaned and capped first.

The server is stateless (build_mcp_server), so it keeps no session to tie a
later request to its initialize: the client's name is on initialize, and on
any request that carries it in _meta, as MCP 2026-07-28 clients do.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
from typing import Any

from analytics.analytics import anonymize_session_id
from opentelemetry import trace
from opentelemetry.trace import Span
from starlette.requests import Request

from app.dependencies import app_settings
from app.identity import get_client_ip
from app.telemetry import safe_text

logger = logging.getLogger(__name__)

MCP_PATH = "/mcp"
# Marks the owner's own test traffic. This name because claude.ai only lets a
# connector send header names from its approved list, and this one is on it.
OWNER_HEADER = "x-auth-token"
CLIENT_INFO_META_KEY = "io.modelcontextprotocol/clientInfo"
MAX_CLIENT_TEXT_CHARS = 100

# The shape of an MCP method or tool name. A sentence never matches, so text
# sent in the wrong field can't reach a span.
_IDENTIFIER_RE = re.compile(r"[A-Za-z0-9_./-]{1,100}")

# Fixed codes only. The SDK's own message can quote the request back, so it
# is matched here and never recorded.
_BAD_REQUEST_REASONS = (
    ("Parse error", "invalid_json"),
    ("Validation error", "invalid_jsonrpc"),
    ("Bad Request: Unsupported protocol version", "unsupported_protocol_version"),
    ("Bad Request: Missing session ID", "missing_session"),
    ("Invalid Content-Type header", "unsupported_media_type"),
)
_STATUS_REASONS = {
    403: "origin_not_allowed",
    404: "session_not_found",
    405: "method_not_allowed",
    406: "not_acceptable",
    413: "body_too_large",
    415: "unsupported_media_type",
}


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _json_object(raw: bytes) -> dict[str, Any]:
    try:
        return _as_dict(json.loads(raw))
    except ValueError:
        return {}


def _clean_text(value: Any) -> str:
    """Untrusted text without control or invisible characters, credentials
    redacted, cut to MAX_CLIENT_TEXT_CHARS. "" for anything but a string."""
    if not isinstance(value, str):
        return ""
    printable = "".join(ch for ch in value if ch.isprintable())
    return safe_text(printable)[:MAX_CLIENT_TEXT_CHARS]


def _identifier(value: Any) -> str:
    """A method or tool name as sent, or "_OTHER" when it isn't shaped like
    one (OpenTelemetry's placeholder for an unknown value)."""
    if isinstance(value, str) and _IDENTIFIER_RE.fullmatch(value):
        return value
    return "_OTHER"


def _error_reason(status: int, response_body: bytes) -> str:
    if status == 400:
        error = _as_dict(_json_object(response_body).get("error"))
        # One of the SDK's checks answers in plain text, the rest in JSON-RPC.
        message = str(error.get("message") or response_body.decode("utf-8", "replace"))
        for prefix, reason in _BAD_REQUEST_REASONS:
            if message.startswith(prefix):
                return reason
    return _STATUS_REASONS.get(status, f"http_{status}")


def _record_request(
    span: Span, scope: dict, request_body: bytes, status: int, response_body: bytes
) -> None:
    request = Request(scope)
    settings = app_settings(request)
    message = _json_object(request_body)
    params = _as_dict(message.get("params"))
    method = message.get("method")

    if method is not None:
        span.set_attribute("mcp.method.name", _identifier(method))
    if method == "tools/call":
        # Not gen_ai.tool.name: Datadog turns any span with a gen_ai.*
        # attribute into an LLM Observability span, which would show every
        # tool call twice (execute_tool, under this span, already has it).
        span.set_attribute("app.mcp.tool_name", _identifier(params.get("name")))

    client = _as_dict(
        params.get("clientInfo")
        if method == "initialize"
        else _as_dict(params.get("_meta")).get(CLIENT_INFO_META_KEY)
    )
    for key, value in (
        ("app.mcp.client_name", client.get("name")),
        ("app.mcp.client_version", client.get("version")),
        ("user_agent.original", request.headers.get("user-agent")),
    ):
        if text := _clean_text(value):
            span.set_attribute(key, text)

    if session_id := request.headers.get("mcp-session-id"):
        span.set_attribute(
            "app.mcp.session_hash",
            anonymize_session_id(session_id, settings.session_hash_secret),
        )
    if settings.mcp_caller_hash_secret:
        # The same keyed hash (HMAC-SHA256, 16 hex characters), with its own
        # key so it can be rotated without resetting visitor cookies.
        span.set_attribute(
            "app.mcp.caller_hash",
            anonymize_session_id(
                get_client_ip(request, settings), settings.mcp_caller_hash_secret
            ),
        )
    if settings.mcp_owner_token and hmac.compare_digest(
        request.headers.get(OWNER_HEADER, "").encode("utf-8"),
        settings.mcp_owner_token.encode("utf-8"),
    ):
        span.set_attribute("app.mcp.is_owner", True)

    if 400 <= status < 500:
        span.set_attribute("app.mcp.error_reason", _error_reason(status, response_body))


class McpTelemetryMiddleware:
    """Outside the body cap and the MCP endpoint, so it sees every refusal.
    Pure ASGI, so streamed replies pass through as they are sent."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        span = trace.get_current_span()
        if scope["type"] != "http" or scope["path"] != MCP_PATH or not span.is_recording():
            await self.app(scope, receive, send)
            return

        request_body = bytearray()  # bounded by BodySizeLimitMiddleware
        response_body = bytearray()  # 4xx only
        status = 0
        recorded = False

        def record_once() -> None:
            nonlocal recorded
            if recorded:
                return
            recorded = True
            try:
                _record_request(span, scope, bytes(request_body), status, bytes(response_body))
            except Exception:
                logger.warning("Could not record MCP caller telemetry", exc_info=True)

        async def watched_receive() -> dict:
            message = await receive()
            if message["type"] == "http.request":
                request_body.extend(message.get("body", b""))
            return message

        async def watched_send(message: dict) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            elif message["type"] == "http.response.body":
                if 400 <= status < 500:
                    response_body.extend(message.get("body", b""))
                if not message.get("more_body", False):
                    # Before the send: FastAPI ends the span on this message.
                    record_once()
            await send(message)

        try:
            await self.app(scope, watched_receive, watched_send)
        finally:
            # A caller that hung up never got a last message.
            record_once()
