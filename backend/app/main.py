"""Application factory and ASGI entrypoint (``uvicorn app.main:app``)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import pwd
from pathlib import Path

from analytics.analytics import prune_analytics
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.routing import Route as StarletteRoute
from starlette.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.llm import warn_on_suspicious_model_ids
from app.logging_setup import configure_logging
from app.mcp_server import McpOrBrowser, build_mcp_http_app, build_mcp_server
from app.mcp_telemetry import McpTelemetryMiddleware
from app.middleware import install_middleware
from app.request_context import RequestContextMiddleware
from app.retrieval import initialize_rag
from app.routes import admin, chat, feedback, fit_graph, health, jd_match, resume
from app.session_store import get_session_store
from app.telemetry import FASTAPI_TELEMETRY, configure_tracing, flush_tracing

logger = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
RETENTION_INTERVAL_SECONDS = 24 * 60 * 60


async def _retention_loop(retention_days: int) -> None:
    """Prune the analytics logs at startup, then once a day. 0 disables.
    A task in the lifespan is the whole scheduler: one instance is the
    supported topology, and two at once (during a deploy) prune the same
    entries, which is harmless."""
    if retention_days <= 0:
        return
    while True:
        try:
            dropped = await asyncio.to_thread(prune_analytics, retention_days)
        except Exception as exc:  # Redis or the disk; tomorrow's run catches up
            logger.warning("Analytics retention failed: %s", exc)
        else:
            if any(dropped.values()):
                logger.info("Analytics retention (%d days): dropped %s", retention_days, dropped)
        await asyncio.sleep(RETENTION_INTERVAL_SECONDS)


def _log_process_user() -> None:
    """Log which user the app runs as, and warn when that is root.

    The image's entrypoint (docker-entrypoint.sh) drops to appuser before the
    app starts. A Railway Custom Start Command replaces that entrypoint, and
    the app then runs as root without saying so; this line makes it visible
    in the deploy logs. (POSIX only, like the fcntl locks in analytics.)
    """
    uid = os.geteuid()
    try:
        user = pwd.getpwuid(uid).pw_name
    except KeyError:  # a uid with no passwd entry, e.g. docker run --user 4242
        user = "unknown"
    logger.info("Running as user %s (uid %d)", user, uid)
    if uid == 0:
        logger.warning(
            "Running as root. The image's entrypoint drops to appuser, so "
            "something replaced it: on Railway, clear Settings > Deploy > "
            "Custom Start Command."
        )


def _log_startup_warnings(settings: Settings) -> None:
    warn_on_suspicious_model_ids(settings)

    if settings.environment not in {"development", "test", "staging", "production"}:
        # The exact string "production" is load-bearing: it gates the cookie
        # Secure flag, CORS credentialed origins, and the admin loopback fallback.
        # An unrecognized value (e.g. a "prod" typo meant to be production)
        # silently downgrades all three to their non-prod (less safe) behavior,
        # so surface it loudly at startup.
        logger.warning(
            "ENVIRONMENT=%r is not a recognized value (development, test, "
            "staging, production); the Secure cookie flag, CORS credentials, and "
            "admin loopback fallback all key off the exact value 'production'.",
            settings.environment,
        )

    if settings.session_hash_secret_generated and settings.environment == "production":
        logger.warning(
            "SESSION_HASH_SECRET is unset: visitor cookies are signed with a "
            "per-process secret, so every restart or second instance ends "
            "open conversations and breaks analytics-id correlation. Set a "
            "stable value."
        )

    if settings.per_ip_daily_limit > 0 and not settings.client_ip_is_visitor:
        # The per-IP daily cap needs the real client IP; without a trusted proxy
        # header every visitor collapses to the proxy IP, so the cap fails open
        # (disabled) rather than locking out the whole site. Behind Railway, set
        # TRUST_PROXY_HEADERS=true to activate it.
        logger.warning(
            "PER_IP_DAILY_LIMIT=%d is set but TRUST_PROXY_HEADERS is off, so the "
            "per-IP cap is INACTIVE (no reliable client IP behind a proxy). Set "
            "TRUST_PROXY_HEADERS=true to enforce it.",
            settings.per_ip_daily_limit,
        )


def _check_boot_requirements(settings: Settings) -> None:
    """Refuse to serve a production box whose client IPs would be wrong.

    Behind Railway every request arrives from the proxy. With proxy headers
    untrusted, the per-minute rate limit keys every visitor to that one
    address (one bucket for the whole site, failing closed for everyone)
    and the per-IP daily cap is silently off. A box that faces clients
    directly says so with ALLOW_UNTRUSTED_CLIENT_IPS=true. Railway only
    switches traffic to a deployment that answers /health (railway.json),
    so a refusal here keeps the previous build serving.
    """
    if (
        settings.environment == "production"
        and not settings.client_ip_is_visitor
    ):
        raise RuntimeError(
            "Refusing to start: ENVIRONMENT=production with TRUST_PROXY_HEADERS "
            "unset. Behind a proxy every visitor shares one rate-limit bucket "
            "and the per-IP daily cap is off. Set TRUST_PROXY_HEADERS=true "
            "(Railway, Cloudflare) or ALLOW_UNTRUSTED_CLIENT_IPS=true for a box "
            "with no proxy in front."
        )


async def _invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """422 without the input. FastAPI's own handler sends the input back, and
    fails with a 500 when JSON can't hold it (NaN, half an emoji)."""
    errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


def build_app() -> FastAPI:
    configure_logging()
    mcp_server = build_mcp_server()
    mcp_asgi_app = build_mcp_http_app(mcp_server)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        # The MCP session manager requires a running lifespan; the retention
        # task and the session store are stopped on shutdown.
        _log_process_user()
        retention = asyncio.create_task(_retention_loop(settings.analytics_retention_days))
        async with mcp_server.session_manager.run():
            yield
        try:
            retention.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await retention
            await get_session_store().close()
        finally:
            # Last, so the spans of the final requests are all queued. The
            # SDK's exit-time flush is skipped when uvicorn isn't PID 1, and
            # has no short cap when it does run (flush_tracing says why).
            flush_tracing()

    app = FastAPI(
        title="Resume Assistant",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
        telemetry=FASTAPI_TELEMETRY,
        exception_handlers={RequestValidationError: _invalid_request},
    )
    settings = get_settings()
    _check_boot_requirements(settings)
    _log_startup_warnings(settings)

    # Snapshot of settings for route handlers (see app.dependencies).
    app.state.settings = settings
    app.state.reindex_status = {
        "running": False,
        "started_at": None,
        "finished_at": None,
        "last_result": None,
        "last_error": None,
    }
    # Before RAG starts, so its first embedding and Qdrant calls are traced.
    configure_tracing(settings)

    # Initialize RAG pipeline on startup and store in app.state
    app.state.rag_pipeline = initialize_rag(settings)

    install_middleware(app, settings)
    app.add_middleware(McpTelemetryMiddleware)
    # Added last, so it is outermost: the request id exists before any other
    # middleware logs, and lands on every response, streamed ones included.
    app.add_middleware(RequestContextMiddleware)

    app.include_router(health.router)
    app.include_router(admin.router)
    app.include_router(chat.router)
    app.include_router(jd_match.router)
    app.include_router(fit_graph.router)
    app.include_router(resume.router)
    app.include_router(feedback.router)

    # MCP endpoint (streamable HTTP), registered before the "/" static
    # catch-all. The SDK's Starlette sub-app holds a single ASGI route;
    # re-root it at /mcp directly — a Mount would 405 bare `POST /mcp`
    # (empty-remainder mounts can only slash-redirect GETs). Data-only —
    # see app.mcp_server.
    app.router.routes.append(
        StarletteRoute(
            "/mcp",
            endpoint=McpOrBrowser(mcp_asgi_app.routes[0].endpoint),
            name="mcp",
        )
    )

    # Serve the frontend files
    if FRONTEND_DIR.exists():
        app.mount(
            "/",
            StaticFiles(directory=FRONTEND_DIR, html=True),
            name="frontend",
        )

    return app


app = build_app()
