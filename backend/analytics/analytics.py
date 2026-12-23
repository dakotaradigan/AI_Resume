"""
Analytics logging for user queries.

With REDIS_URL set, entries live in two Redis sorted sets, scored by time.
Without it, they go to queries.jsonl and feedback.jsonl in ANALYTICS_DIR.

Production uses Redis so that the app needs no disk of its own: a service with
a volume cannot run two deployments at once, so Railway stopped the old one
before the new one was up, and every deploy was a short outage.

PRIVACY NOTE: Both stores hold user questions. The files are gitignored.
"""

import fcntl
import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import redis

logger = logging.getLogger(__name__)


def anonymize_session_id(session_id: str, secret: str) -> str:
    """HMAC-SHA256 of a session id, truncated to 16 hex chars.

    Keeps analytics rows correlatable per session without ever storing the
    live bearer id (see docs/security-assessment SEC-01). Callers pass the
    configured SESSION_HASH_SECRET.
    """
    digest = hmac.new(secret.encode(), session_id.encode(), hashlib.sha256)
    return digest.hexdigest()[:16]

ANALYTICS_DIR = Path(os.getenv("ANALYTICS_DIR", str(Path(__file__).parent)))
ANALYTICS_FILE = ANALYTICS_DIR / "queries.jsonl"
FEEDBACK_FILE = ANALYTICS_DIR / "feedback.jsonl"


@lru_cache(maxsize=1)
def _redis_client(url: str) -> redis.Redis:
    # Short timeouts: a chat turn waits for its log line.
    return redis.Redis.from_url(
        url,
        decode_responses=True,
        health_check_interval=30,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def _redis() -> redis.Redis | None:
    """The log store in production; None (no REDIS_URL) means the files."""
    url = os.getenv("REDIS_URL", "").strip()
    return _redis_client(url) if url else None


def _redis_key(path: Path) -> str:
    """The sorted set that stands in for a log file, named after it."""
    return f"resume-assistant:analytics:{path.stem}"


def _append(path: Path, entry: dict) -> None:
    line = json.dumps(entry)
    client = _redis()
    if client is not None:
        client.zadd(_redis_key(path), {line: datetime.fromisoformat(entry["timestamp"]).timestamp()})
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.write(line + "\n")
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def read_log(path: Path) -> str:
    """The whole log as JSONL, oldest entry first."""
    client = _redis()
    if client is not None:
        return "".join(f"{line}\n" for line in client.zrange(_redis_key(path), 0, -1))
    return path.read_text(encoding="utf-8") if path.exists() else ""


def copy_files_to_redis() -> dict[str, str]:
    """Copy the log files of the old volume into Redis, and check the result.

    Runs at every startup until the volume is gone; then delete it. A second
    run adds nothing, because a sorted set holds each line once. The files are
    left alone. Returns "<in Redis> of <in the file>" per log.
    """
    client = _redis()
    if client is None:
        return {}
    copied = {}
    for path in (ANALYTICS_FILE, FEEDBACK_FILE):
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as f:
            lines = {line.strip() for line in f if line.strip()}
        if not lines:
            continue
        # An undated line gets today's date, so it ages out like the others.
        now = datetime.now(timezone.utc)
        scores = {line: (_entry_timestamp(line) or now).timestamp() for line in lines}
        client.zadd(_redis_key(path), scores, nx=True)
        found = client.zmscore(_redis_key(path), list(lines))
        copied[path.stem] = f"{sum(s is not None for s in found)} of {len(lines)}"
    return copied


def log_query(
    session_id: str,
    query: str,
    response: str = "",
    model: str = "",
    route_reason: str = "",
    usage: dict[str, int] | None = None,
    cost_usd: float | None = None,
    prompt_version: str = "",
) -> None:
    """
    Log a user query for analytics.

    Args:
        session_id: Session identifier (anonymized)
        query: User's question
        response: Full bot response (used by evals judges)
        model: Model that generated the response (router evals)
        route_reason: Why the router picked that model (router evals)
        usage: Token counts for the generation call (input, output, cache
            read, cache write), when the response carried them
        cost_usd: List-price estimate for that call (cost per route evals)
        prompt_version: Fingerprint of the instruction prompt the call sent
            (app.llm.prompt_fingerprint), to compare prompt edits
    """
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "query": query,
        "response": response,
    }
    if model:
        entry["model"] = model
    if route_reason:
        entry["route_reason"] = route_reason
    if usage:
        entry["usage"] = usage
    if cost_usd is not None:
        entry["cost_usd"] = cost_usd
    if prompt_version:
        entry["prompt_version"] = prompt_version

    try:
        _append(ANALYTICS_FILE, entry)
    except Exception as e:
        logger.warning(f"Failed to log query: {e}")


def _entry_timestamp(line: str) -> datetime | None:
    """The entry's timestamp, or None when the line cannot be dated."""
    try:
        stamp = datetime.fromisoformat(json.loads(line)["timestamp"])
    except (ValueError, KeyError, TypeError):
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def prune_old_entries(path: Path, retention_days: int, *, now: datetime | None = None) -> int:
    """Drop entries older than ``retention_days`` from a log.

    Returns the number dropped. 0 days keeps everything. In a file, a line
    that cannot be dated is kept: a malformed line is no reason to lose data.
    The rewrite happens under the same lock the writers take, so an append
    landing during the prune is never lost.
    """
    if retention_days <= 0:
        return 0
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
    client = _redis()
    if client is not None:
        # "(" leaves out the cutoff itself, as the file path does.
        return client.zremrangebyscore(_redis_key(path), "-inf", f"({cutoff.timestamp()}")
    if not path.exists():
        return 0
    dropped = 0
    with open(path, "r+", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            kept: list[str] = []
            for line in f:
                if not line.strip():
                    continue
                stamp = _entry_timestamp(line)
                if stamp is not None and stamp < cutoff:
                    dropped += 1
                else:
                    kept.append(line if line.endswith("\n") else line + "\n")
            if dropped:
                f.seek(0)
                f.truncate()
                f.write("".join(kept))
                f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    return dropped


def prune_analytics(retention_days: int) -> dict[str, int]:
    """Apply the retention window to both logs; counts dropped per log."""
    return {
        "queries": prune_old_entries(ANALYTICS_FILE, retention_days),
        "feedback": prune_old_entries(FEEDBACK_FILE, retention_days),
    }


def log_feedback(session_id: str, rating: str, comment: str = "", trigger: str = "") -> None:
    """
    Log user feedback (thumbs up/down).

    Args:
        session_id: Session identifier
        rating: "up" or "down"
        comment: Optional comment (typically on thumbs down)
        trigger: What triggered the feedback prompt ("first_response" or "password_unlock")
    """
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "rating": rating,
        "comment": comment,
        "trigger": trigger
    }

    try:
        _append(FEEDBACK_FILE, entry)
    except Exception as e:
        logger.warning(f"Failed to log feedback: {e}")
