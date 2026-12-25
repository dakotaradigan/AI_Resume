from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)


# Repository root (this file lives at backend/app/config.py).
BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = BASE_DIR / "data"

EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    anthropic_model: str
    anthropic_max_tokens: int
    environment: str
    data_dir: Path

    # Model routing: simple factual queries go to a faster/cheaper model,
    # everything else stays on anthropic_model. The router itself uses a
    # small classifier model.
    anthropic_model_simple: str = "claude-sonnet-5"
    anthropic_router_model: str = "claude-haiku-4-5-20251001"
    # output_config.effort for answers and fit analyses; "" = model default.
    anthropic_effort: str = ""

    # TypeSafe Jev router: when typesafe_api_key is set, the tier decision is a
    # typed Choice classification (no text generation to parse) instead of the
    # Claude classifier above. Unset key = keep the Claude classifier.
    typesafe_api_key: str = ""
    typesafe_model: str = "jev-latest"
    typesafe_base_url: str = "https://api.typesafe.ai"

    # Scalability settings (configurable via environment variables)
    rate_limit_requests_per_minute: int = 30  # Max requests per session per minute
    session_max_age_seconds: int = 3600  # 1 hour - sessions older than this are cleaned up
    api_timeout_seconds: float = 30.0  # Anthropic API timeout in seconds
    max_user_message_chars: int = 2000  # Prevent token exhaustion / abuse
    admin_token: str = ""  # Protect admin endpoints when set (recommended in prod)
    redis_url: str = ""  # Shared session store for multi-instance deployments
    trust_proxy_headers: bool = False  # Read the client IP from client_ip_header
    # The header the proxy in front sets to the visitor's address, replacing
    # whatever the caller sent. "x-forwarded-for" reads its right-most entry;
    # any other name ("x-real-ip") is read as one address. Platforms differ,
    # so measure with GET /admin/client-ip before changing it. On Railway the
    # default is "x-real-ip" (get_settings).
    client_ip_header: str = "x-forwarded-for"
    # The explicit override for a production box that faces clients with no
    # proxy in front (the socket peer is the visitor). Never true on Railway.
    allow_untrusted_client_ips: bool = False

    # Chat limit protection
    chat_password: str = ""  # Password to unlock unlimited chat access
    free_chat_limit: int = 20  # Number of exchanges before requiring password
    daily_conversation_limit: int = 1000  # Global model-call budget per day (all visitors)
    # Hard per-client-IP daily cap on token-spending requests (chat + JD).
    # Survives cookie rotation, so no single IP can drain the global budget;
    # password-unlocked visitors get their own, higher cap. Only enforced when
    # trust_proxy_headers is true (else every visitor shares the proxy IP).
    # 0 disables.
    per_ip_daily_limit: int = 150
    # The same cap for password-unlocked visitors. It leaves room for a full
    # eval run, and keeps one unlocked IP under a third of the global budget.
    per_ip_unlocked_daily_limit: int = 300

    # JD fit analysis ("Paste a job description")
    max_jd_chars: int = 15000  # Job descriptions are much longer than chat messages
    jd_daily_limit: int = 3  # Free analyses per visitor per day; password unlocks more
    # Free analyses per client IP per day. The limit above follows the cookie,
    # so a caller that drops it is a new visitor each time; without this one, a
    # single address could use most of the site-wide cap below. Room for an
    # office that shares an address. Needs trust_proxy_headers, like the per-IP
    # caps above, and the password lifts it. 0 disables.
    jd_per_ip_daily_limit: int = 20
    # Burst cap per client IP on the token-heavy fit endpoint, password or not.
    jd_rate_limit_per_10min: int = 10
    # Site-wide cap on fit analyses and briefs per day, for every visitor,
    # password or not. Analyses are the most expensive call (Claude plus two Jev
    # requests), so they get their own ceiling inside the global daily
    # budget: a flood of them can never use up the budget chat needs.
    # 0 disables.
    jd_global_daily_limit: int = 200
    # Where each requirement's evidence sits: a second Jev request per
    # analysis (one question per requirement line and resume part). False
    # keeps the requirement map and drops the parts, and their cost.
    fit_matrix_enabled: bool = True
    # The fit graph and its link (app/fit_graph.py): two or three more Jev
    # requests per analysis. False drops the link, and its cost.
    fit_graph_enabled: bool = True
    # Log-only Jev review of each fresh chat answer (app/answer_check.py).
    # Needs TYPESAFE_API_KEY; False switches it off.
    answer_check_enabled: bool = True
    # Jev review of each incoming chat message (app/input_check.py), on the
    # router's request. Needs TYPESAFE_API_KEY; False switches it off.
    input_check_enabled: bool = True
    # Stop a clearly bad message before Claude sees it; False only logs it.
    input_check_blocks: bool = True
    # Blocked messages one client IP may send per day. After that the chat is
    # paused there for the day, so nobody can keep trying new wordings until
    # one gets through. Needs trust_proxy_headers, like the caps above, and
    # does not apply to password-unlocked visitors. 0 disables.
    blocked_message_daily_limit: int = 10

    # Server-owned visitor identity (quota/unlock key; session_id is history-only)
    visitor_cookie_name: str = "resume_assistant_visitor_id"
    visitor_ttl_seconds: int = 2592000  # 30 days
    session_hash_secret: str = ""  # HMAC key for the visitor cookie and analytics ids
    # Entries older than this are pruned from the analytics logs at startup
    # and once a day; 0 keeps everything.
    analytics_retention_days: int = 90
    session_hash_secret_generated: bool = False  # True when no SESSION_HASH_SECRET was set

    # OpenTelemetry tracing (app/telemetry.py). Standard OTel env var names.
    otel_traces_exporter: str = ""  # "console" or "otlp"; empty = tracing off
    # Record MCP tool arguments and results on spans. That is visitor content
    # leaving the app for the tracing backend, so it is off by default.
    otel_capture_content: bool = False
    # Live evals (app/telemetry.py, app/reply_checks.py). The checks always run
    # and tag the turn's span when tracing is on; this flag also sends each
    # verdict to Datadog LLM Observability as an evaluation. Needs DD_API_KEY.
    llmobs_evals_enabled: bool = False
    dd_api_key: str = ""
    dd_site: str = "datadoghq.com"
    # MCP caller telemetry (app/mcp_telemetry.py). Each empty value leaves its
    # span attribute out.
    mcp_caller_hash_secret: str = ""  # HMAC key for the caller's IP; rotate monthly
    mcp_owner_token: str = ""  # X-Auth-Token value that marks the owner's own calls

    # RAG settings (Phase 3)
    openai_api_key: str = ""  # For embeddings
    qdrant_url: str | None = None  # Required when USE_RAG=true
    qdrant_api_key: str = ""  # Qdrant Cloud API key (optional, depending on cluster)
    use_rag: bool = True  # Enable RAG retrieval (vs static context)
    eval_qdrant_url: str | None = None  # Dedicated non-production retrieval-eval cluster
    eval_qdrant_api_key: str = ""


def _to_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _to_int(value: str | None, default: int) -> int:
    """Parse int from env var with fallback to default on invalid input."""
    if value is None:
        return default
    try:
        return int(value.strip())
    except ValueError:
        logger.warning(f"Invalid int value '{value}', using default: {default}")
        return default


def _to_float(value: str | None, default: float) -> float:
    """Parse float from env var with fallback to default on invalid input."""
    if value is None:
        return default
    try:
        return float(value.strip())
    except ValueError:
        logger.warning(f"Invalid float value '{value}', using default: {default}")
        return default


def _to_effort(value: str | None) -> str:
    """An effort level the Messages API knows, else "" (the model default):
    a typo here would otherwise fail every chat request with a 400."""
    effort = (value or "").strip().lower()
    if effort and effort not in EFFORT_LEVELS:
        logger.warning(f"Invalid ANTHROPIC_EFFORT '{value}', using the model default")
        return ""
    return effort


def _default_client_ip_header() -> str:
    """Railway documents X-Real-IP as the visitor's address and replaces a
    value the caller sends (measured 2026-12-25). It sets the variable below
    on every deployment."""
    return "x-real-ip" if os.getenv("RAILWAY_ENVIRONMENT_NAME") else "x-forwarded-for"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv()
    data_dir = Path(
        os.getenv(
            "DATA_DIR",
            DEFAULT_DATA_DIR,
        )
    )
    return Settings(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        anthropic_model=os.getenv(
            "ANTHROPIC_MODEL",
            "claude-opus-4-8",
        ),
        anthropic_max_tokens=_to_int(os.getenv("ANTHROPIC_MAX_TOKENS"), 1024),
        anthropic_model_simple=os.getenv(
            "ANTHROPIC_MODEL_SIMPLE",
            "claude-sonnet-5",
        ),
        anthropic_router_model=os.getenv(
            "ANTHROPIC_ROUTER_MODEL",
            "claude-haiku-4-5-20251001",
        ),
        anthropic_effort=_to_effort(os.getenv("ANTHROPIC_EFFORT")),
        typesafe_api_key=os.getenv("TYPESAFE_API_KEY", ""),
        typesafe_model=os.getenv("TYPESAFE_MODEL", "jev-latest"),
        typesafe_base_url=os.getenv("TYPESAFE_BASE_URL", "https://api.typesafe.ai"),
        environment=os.getenv("ENVIRONMENT", "development"),
        data_dir=data_dir,
        # Scalability settings (use defaults if not set)
        rate_limit_requests_per_minute=_to_int(
            os.getenv("RATE_LIMIT_REQUESTS_PER_MINUTE"), 30
        ),
        session_max_age_seconds=_to_int(os.getenv("SESSION_MAX_AGE_SECONDS"), 3600),
        api_timeout_seconds=_to_float(os.getenv("API_TIMEOUT_SECONDS"), 30.0),
        max_user_message_chars=_to_int(os.getenv("MAX_USER_MESSAGE_CHARS"), 2000),
        admin_token=os.getenv("ADMIN_TOKEN", ""),
        redis_url=os.getenv("REDIS_URL", ""),
        trust_proxy_headers=_to_bool(os.getenv("TRUST_PROXY_HEADERS"), default=False),
        client_ip_header=(
            os.getenv("CLIENT_IP_HEADER") or _default_client_ip_header()
        ).strip().lower(),
        allow_untrusted_client_ips=_to_bool(
            os.getenv("ALLOW_UNTRUSTED_CLIENT_IPS"), default=False
        ),
        # Chat limit protection
        chat_password=os.getenv("CHAT_PASSWORD", ""),
        free_chat_limit=_to_int(os.getenv("FREE_CHAT_LIMIT"), 20),
        daily_conversation_limit=_to_int(os.getenv("DAILY_CONVERSATION_LIMIT"), 1000),
        per_ip_daily_limit=_to_int(os.getenv("PER_IP_DAILY_LIMIT"), 150),
        per_ip_unlocked_daily_limit=_to_int(os.getenv("PER_IP_UNLOCKED_DAILY_LIMIT"), 300),
        max_jd_chars=_to_int(os.getenv("MAX_JD_CHARS"), 15000),
        jd_daily_limit=_to_int(os.getenv("JD_DAILY_LIMIT"), 3),
        jd_per_ip_daily_limit=_to_int(os.getenv("JD_PER_IP_DAILY_LIMIT"), 20),
        jd_rate_limit_per_10min=_to_int(os.getenv("JD_RATE_LIMIT_PER_10MIN"), 10),
        jd_global_daily_limit=_to_int(os.getenv("JD_GLOBAL_DAILY_LIMIT"), 200),
        fit_matrix_enabled=_to_bool(os.getenv("FIT_MATRIX_ENABLED"), default=True),
        fit_graph_enabled=_to_bool(os.getenv("FIT_GRAPH_ENABLED"), default=True),
        answer_check_enabled=_to_bool(os.getenv("ANSWER_CHECK_ENABLED"), default=True),
        input_check_enabled=_to_bool(os.getenv("INPUT_CHECK_ENABLED"), default=True),
        input_check_blocks=_to_bool(os.getenv("INPUT_CHECK_BLOCKS"), default=True),
        blocked_message_daily_limit=_to_int(os.getenv("BLOCKED_MESSAGE_DAILY_LIMIT"), 10),
        visitor_cookie_name=os.getenv("VISITOR_COOKIE_NAME", "resume_assistant_visitor_id"),
        visitor_ttl_seconds=_to_int(os.getenv("VISITOR_TTL_SECONDS"), 2592000),
        # Unset, a random per-process secret still signs cookies and keeps raw
        # session ids out of logs, but every restart (or a second instance)
        # invalidates all visitor cookies: quotas and unlocks reset, and
        # analytics ids stop correlating. Production should set a stable value.
        session_hash_secret=os.getenv("SESSION_HASH_SECRET") or secrets.token_hex(16),
        session_hash_secret_generated=not os.getenv("SESSION_HASH_SECRET"),
        analytics_retention_days=_to_int(os.getenv("ANALYTICS_RETENTION_DAYS"), 90),
        otel_traces_exporter=(os.getenv("OTEL_TRACES_EXPORTER") or "").strip().lower(),
        otel_capture_content=_to_bool(
            os.getenv("OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"), default=False
        ),
        llmobs_evals_enabled=_to_bool(os.getenv("LLMOBS_EVALS_ENABLED"), default=False),
        dd_api_key=os.getenv("DD_API_KEY", ""),
        dd_site=(os.getenv("DD_SITE") or "datadoghq.com").strip(),
        mcp_caller_hash_secret=os.getenv("MCP_CALLER_HASH_SECRET", "").strip(),
        mcp_owner_token=os.getenv("MCP_OWNER_TOKEN", "").strip(),
        # RAG settings
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        qdrant_url=os.getenv("QDRANT_URL"),
        qdrant_api_key=os.getenv("QDRANT_API_KEY", ""),
        use_rag=_to_bool(os.getenv("USE_RAG", "true"), default=True),
        eval_qdrant_url=os.getenv("EVAL_QDRANT_URL"),
        eval_qdrant_api_key=os.getenv("EVAL_QDRANT_API_KEY", ""),
    )
