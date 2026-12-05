"""Admin authentication for operator endpoints."""

from __future__ import annotations

import hmac
import logging

from fastapi import HTTPException, Request

from app.config import Settings
from app.identity import get_client_ip, is_loopback_host

logger = logging.getLogger(__name__)


def require_admin(request: Request, x_admin_token: str | None, settings: Settings) -> None:
    """Authorize an admin request or raise.

    With ADMIN_TOKEN configured, requires a matching X-Admin-Token header
    (constant-time compare). Without it, only loopback requests in local
    development are allowed; everywhere else the endpoint fails closed.

    Every call is audited: one line per call, granted at INFO and denied at
    WARNING, with the method, path and client address. Never the token.
    """
    if settings.admin_token:
        # Compared as bytes: compare_digest raises TypeError for a str with
        # non-ASCII characters, which turned a wrong token into a 500.
        if not hmac.compare_digest(
            (x_admin_token or "").encode("utf-8"), settings.admin_token.encode("utf-8")
        ):
            _log_denied(request, settings, 401, token_sent=bool(x_admin_token))
            raise HTTPException(status_code=401, detail="Unauthorized.")
        _log_granted(request, settings)
        return
    client_host = request.client.host if request.client else ""
    if settings.environment != "development" or not is_loopback_host(client_host):
        _log_denied(request, settings, 503, token_sent=bool(x_admin_token))
        raise HTTPException(
            status_code=503,
            detail="Admin endpoint disabled (ADMIN_TOKEN not configured).",
        )
    _log_granted(request, settings)


# The client address is logged as is here, unlike visitor ids, which are
# hashed: an audit trail has to say where an admin call, or a guess at the
# token, came from. get_client_ip returns a validated address or the socket
# peer, so the value can't carry text a caller wrote.


def _log_granted(request: Request, settings: Settings) -> None:
    logger.info(
        "Admin access granted: %s %s client_ip=%s",
        request.method, request.url.path, get_client_ip(request, settings),
    )


def _log_denied(
    request: Request, settings: Settings, status_code: int, *, token_sent: bool
) -> None:
    # token_sent tells a scan with no header from a wrong guess at the token.
    logger.warning(
        "Admin access denied: %s %s status=%d token_sent=%s client_ip=%s",
        request.method, request.url.path, status_code, token_sent,
        get_client_ip(request, settings),
    )
