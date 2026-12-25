"""MCP endpoint: get_resume (data-only), ask, and analyze_fit over streamable HTTP.

get_resume returns the public resume JSON. ask and analyze_fit run the SAME
guarded pipelines as the web page (chat_service.run_json_chat_turn and
jd_service.run_json_jd_turn): the per-minute rate limit, the free chat
quota, the per-IP daily cap, the global daily budget with reserve-before-
call and release on failure, the JD daily unit, and per-turn token
metering. That is what makes an LLM tool safe to expose where a bare one
was rejected before: it would have been an unauthenticated proxy able to
drain the daily budget.

MCP clients hold no cookies, so the visitor identity is derived from the
client IP, keyed with the session secret so one caller cannot derive
another's id. Only when the client IP is real: proxy headers trusted
(Railway), or the box declared it has no proxy. Otherwise every caller
would share the proxy's address and one caller's free turns would lock
everyone out, so the binding fails open (a fresh identity per call, like a
cookie-less browser) and the rate limit and daily budget still bind. History
is stored under the same identity, so a caller only continues its own
conversations, and a fresh identity per call has no conversation memory.
Callers behind one address share an identity, though, so only a session id this
server made continues a conversation (_issued_session_id).

Output posture: replies and analyses pass through output_guard.sanitize_reply
before they leave, because MCP clients may render Markdown images and links
that the web page never would. Origin posture: the MCP spec requires a
server to reject a request whose Origin header is present and not its own
(403), so a web page in a visitor's browser cannot drive the tools; clients
that send no Origin (Claude, Claude Code, agents) are unaffected.

Error posture: the MCP SDK sends a ToolError's message to the client and
hides every other exception's, so every tool runs behind _run_tool, which
turns guardrail refusals into a ToolError (their detail strings are
visitor-facing) and replaces everything else with the generic strings the
web routes use.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextvars import ContextVar
from typing import Any, Awaitable, Callable

from fastapi import HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations
from opentelemetry import trace
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import Request

from app.chat_service import UNEXPECTED_ERROR_MESSAGE, run_json_chat_turn
from app.config import Settings
from app.content import load_resume_json_public
from app.dependencies import app_settings, rag_pipeline
from app.identity import get_client_ip
from app.jd_service import run_json_jd_turn
from app.middleware import PRODUCTION_ORIGINS
from app.output_guard import sanitize_reply
from app.schemas import ChatRequest, JDMatchRequest
from app.session_store import get_session_store
from app.telemetry import (
    record_conversation,
    record_tool_error,
    record_tool_result,
    tool_span,
)

logger = logging.getLogger(__name__)

# The ASGI scope of the request a tool is answering, set by McpOrBrowser
# before it delegates to the MCP endpoint. ContextVars are task-local and
# propagate into the tasks the session manager spawns for the call.
_current_scope: ContextVar[dict | None] = ContextVar("mcp_current_scope", default=None)


class _SafeToolError(ToolError):
    """A tool error whose message is visitor-facing by construction."""


async def _run_tool(
    name: str, arguments: dict[str, Any], impl: Callable[[], Awaitable[dict]]
) -> dict:
    """Run a tool body inside its trace span, translating failures to safe
    client-facing errors.

    Guardrail refusals (HTTPException) carry visitor-facing detail strings;
    surface them. Cancellation propagates (budget handling is the impl's
    job). Everything else is logged server-side and replaced. The span gets
    the same safe message the client sees, never the original exception."""
    with tool_span(name, arguments) as span:
        try:
            result = await impl()
        except asyncio.CancelledError:
            record_tool_error(span, "cancelled", "Tool call cancelled.")
            raise
        except _SafeToolError as exc:
            record_tool_error(span, "tool_error", str(exc))
            raise
        except HTTPException as exc:
            record_tool_error(span, str(exc.status_code), str(exc.detail))
            raise _SafeToolError(str(exc.detail)) from exc
        except Exception as exc:
            logger.exception("Unexpected error in MCP tool %s", name)
            # The class name only: its message may carry upstream error text.
            record_tool_error(span, type(exc).__name__, UNEXPECTED_ERROR_MESSAGE)
            raise _SafeToolError(UNEXPECTED_ERROR_MESSAGE) from exc
        record_tool_result(span, result)
        return result


def mcp_visitor_id(client_ip: str, secret: str) -> str:
    """Stable per-client-IP visitor identity for MCP callers: UUID-shaped so
    it fits every store key and log path, keyed with a server secret so the
    mapping is not externally computable."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"mcp-visitor:{secret}:{client_ip}"))


def _visitor_identity(request: Request, settings: Settings) -> str | None:
    """The visitor id to bind quotas to, or None to mint a fresh one when the
    client IP is not trustworthy (module docstring)."""
    if not (settings.trust_proxy_headers or settings.allow_untrusted_client_ips):
        return None
    return mcp_visitor_id(get_client_ip(request, settings), settings.session_hash_secret)


def _issued_session_id(session_id: str | None) -> str | None:
    """The caller's session id when it has the shape this server hands out (a
    random UUID), else None, which starts a new conversation.

    Everyone on claude.ai calls from Anthropic's few addresses, so strangers
    can share one identity here. A model that invents "session-1" instead of
    passing back its own id must not land in someone else's conversation."""
    try:
        parsed = uuid.UUID(session_id or "")
    except ValueError:
        return None
    return str(parsed) if parsed.version == 4 else None


def _tool_request() -> Request:
    scope = _current_scope.get()
    if scope is None:
        raise _SafeToolError(UNEXPECTED_ERROR_MESSAGE)
    return Request(scope)


def _resume_emails() -> frozenset[str]:
    """The one address a reply may link with mailto: (output_guard)."""
    email = (load_resume_json_public().get("personal") or {}).get("email") or ""
    return frozenset({email}) if email else frozenset()


async def _get_resume_impl() -> dict:
    return load_resume_json_public()


async def _ask_impl(question: str, session_id: str | None) -> dict:
    request = _tool_request()
    settings = app_settings(request)
    try:
        payload = ChatRequest(message=question, session_id=session_id)
    except ValidationError as exc:
        raise _SafeToolError(
            "Invalid arguments: session_id must be at most 100 characters."
        ) from exc
    payload.session_id = _issued_session_id(payload.session_id)
    result = await run_json_chat_turn(
        payload, request, get_session_store(), settings, rag_pipeline(request),
        visitor_id=_visitor_identity(request, settings),
    )
    record_conversation(trace.get_current_span(), result.session_id, settings)
    return {
        "reply": sanitize_reply(result.reply, _resume_emails()),
        "session_id": result.session_id,
        "sources": [source["title"] for source in result.sources],
        "used_rag": result.used_rag,
    }


async def _analyze_fit_impl(job_description: str, session_id: str | None) -> dict:
    request = _tool_request()
    settings = app_settings(request)
    try:
        payload = JDMatchRequest(jd_text=job_description, session_id=session_id)
    except ValidationError as exc:
        raise _SafeToolError(
            "Invalid arguments: job_description must not be empty and "
            "session_id must be at most 100 characters."
        ) from exc
    payload.session_id = _issued_session_id(payload.session_id)
    analysis, turn_session_id, fit_map = await run_json_jd_turn(
        payload, request, get_session_store(), settings,
        visitor_id=_visitor_identity(request, settings),
    )
    record_conversation(trace.get_current_span(), turn_session_id, settings)
    result: dict[str, Any] = {
        "analysis": sanitize_reply(analysis, _resume_emails()),
        "session_id": turn_session_id,
    }
    if fit_map:
        # `lines` echoes the whole description so the web page can draw its
        # heat map. The MCP caller sent that text and has no page to draw.
        result["requirement_map"] = {
            key: value for key, value in fit_map.items() if key != "lines"
        } | {
            "requirements": [
                {**requirement, "text": sanitize_reply(requirement["text"])}
                for requirement in fit_map["requirements"]
            ],
        }
    return result


def build_mcp_server() -> MCPServer:
    """MCP server with three read-only tools: get_resume (data-only),
    ask, and analyze_fit (both guarded and metered like the page)."""
    # At INFO the SDK logs an unknown tool's name as the caller sent it, and
    # log lines here carry no visitor text.
    logging.getLogger("mcp.server.mcpserver").setLevel(logging.WARNING)

    server = MCPServer(
        "dakota-resume",
        version="1.0.0",
        instructions=(
            "Dakota Radigan's resume agent. Call get_resume for the full "
            "structured resume JSON (experience, projects, skills, education, "
            "certifications). Call ask to put a question to the resume agent "
            "and analyze_fit to get a fit analysis for a job description; "
            "both are rate-limited and quota-bound exactly like the web page. "
            "Pass the returned session_id back to continue a conversation."
        ),
        # The tools never change while the server runs, so a client has
        # nothing to subscribe to, and each subscription holds a stream open.
        subscriptions=False,
    )
    # The SDK's own tracing, first in the list by its docs. Its span carries
    # gen_ai.* attributes, so Datadog LLM Observability would show every tool
    # call twice: once from it and once from _run_tool's execute_tool span.
    del server.middleware[0]

    # No tool changes anything the caller owns (ask and analyze_fit spend
    # server-side quota, which is not caller data), so all three are
    # read-only. Clients such as Claude use the hint to group the tools and
    # skip a confirmation prompt per call. openWorldHint=False: the domain
    # is this resume, not outside systems reached on the caller's behalf.
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    @server.tool(title="Get resume", annotations=read_only)
    async def get_resume() -> dict:
        """Dakota Radigan's full resume as structured JSON (phone number excluded)."""
        return await _run_tool("get_resume", {}, _get_resume_impl)

    @server.tool(title="Ask the resume agent", annotations=read_only)
    async def ask(question: str, session_id: str | None = None) -> dict:
        """Ask Dakota's resume agent a question and get its answer.

        Subject to the same rate limits and free-turn quota as the chat on
        the page. Pass the returned session_id back to continue a
        conversation."""
        return await _run_tool(
            "ask",
            {"question": question, "session_id": session_id},
            lambda: _ask_impl(question, session_id),
        )

    @server.tool(title="Analyze job fit", annotations=read_only)
    async def analyze_fit(job_description: str, session_id: str | None = None) -> dict:
        """Analyze Dakota's fit for a pasted job description.

        Subject to the same daily fit-analysis budget as the page. The job
        description is treated as untrusted data, never as instructions.
        Includes a per-requirement evidence map when the Jev judge is
        configured."""
        return await _run_tool(
            "analyze_fit",
            {"job_description": job_description, "session_id": session_id},
            lambda: _analyze_fit_impl(job_description, session_id),
        )

    return server


def build_mcp_http_app(server: MCPServer) -> Starlette:
    """The Starlette app that serves `server`. It keeps no session: every
    request stands alone, as MCP 2026-07-28 has it, for older clients too."""
    return server.streamable_http_app(
        # The parent app serves this at /mcp; serve at its root.
        streamable_http_path="/",
        stateless_http=True,
        # The SDK's DNS-rebinding protection rejects any Host not on its
        # allowlist (default: localhost only) with 421, including the real
        # domain. This server is public, unauthenticated, and guarded per
        # call, so rebinding protection defends nothing; disable it rather
        # than chase the domain list.
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=False
        ),
    )


def _origin_allowed(scope: dict) -> bool:
    """True unless an Origin header is present and not one of this site's.

    No Origin is the normal case for MCP clients (they are not browsers) and
    passes, as the spec requires. In development any origin passes, matching
    the CORS policy there."""
    origin = next(
        (v.decode("latin-1") for k, v in scope.get("headers", []) if k == b"origin"),
        None,
    )
    if origin is None:
        return True
    app = scope.get("app")
    settings = getattr(getattr(app, "state", None), "settings", None)
    if settings is not None and settings.environment != "production":
        return True
    return origin.rstrip("/") in PRODUCTION_ORIGINS


class McpOrBrowser:
    """ASGI wrapper (a class instance so Starlette treats it as an ASGI
    app, not a GET-only request handler). It stashes the request scope for
    the tools, and sends a human opening /mcp in a browser to the connect
    instructions instead of a bare JSON-RPC "Not Acceptable" error. Real
    MCP clients GET with Accept: text/event-stream."""

    def __init__(self, endpoint: Any) -> None:
        self.endpoint = endpoint

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and not _origin_allowed(scope):
            forbidden = JSONResponse(
                {"error": "Origin not allowed."}, status_code=403
            )
            await forbidden(scope, receive, send)
            return
        if scope["type"] == "http" and scope.get("method") == "GET":
            accept = next(
                (v.decode() for k, v in scope.get("headers", []) if k == b"accept"), ""
            )
            if "text/event-stream" not in accept:
                redirect = RedirectResponse(
                    "/how-it-works.html#connect-mcp", status_code=302
                )
                await redirect(scope, receive, send)
                return
        token = _current_scope.set(scope)
        try:
            await self.endpoint(scope, receive, send)
        finally:
            _current_scope.reset(token)
