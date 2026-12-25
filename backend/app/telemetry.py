"""OpenTelemetry tracing for the resume assistant.

Off unless OTEL_TRACES_EXPORTER is set:
- "console" prints each finished span to stdout (local learning, no account).
- "otlp" sends spans over OTLP/HTTP to the endpoint and headers in the standard
  OTEL_EXPORTER_OTLP_TRACES_ENDPOINT / OTEL_EXPORTER_OTLP_TRACES_HEADERS
  variables (Datadog, an OpenTelemetry Collector, or any OTLP backend).

Automatic spans: FastAPI's built-in telemetry (one server span per request,
FASTAPI_TELEMETRY) and the httpx instrumentation (one client span per outgoing
call: Anthropic, OpenAI, Qdrant and TypeSafe all send over httpx).

Manual spans, named per the OpenTelemetry GenAI semantic conventions, so an
LLM backend (Datadog LLM Observability) can draw one tree per turn:

    invoke_workflow resume-assistant  one chat turn or fit analysis (web routes)
    execute_tool <name>               one MCP tool call (the root for MCP callers)
      retrieval resume                the RAG search: query, documents, scores
      route_model                     which model, and why (APM only; copied to the root)
        text_completion jev-latest    the router's TypeSafe Jev call: tokens, cost
      chat <model>                    one Claude call: tokens, cost, finish reason
      execute_tool calculate_experience  a tool Claude called (chat turns, app/tools.py)
      chat <model>                    the call after the tool, which writes the answer

Still a workflow at the root: code runs the same steps every turn
(retrieve, route, answer), and Claude's only choice is whether to call one
deterministic tool, at most MAX_TOOL_ROUNDS times. The root keeps its name
so trace queries and evals that look for invoke_workflow keep working.

Visitor content (questions, replies, tool arguments and results) is recorded
only when OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true, always
redacted and capped (safe_text). Everything else (models, tokens, timings,
resume source titles, refusals) is recorded whenever tracing is on.

Guardrail signals ride on the spans too: app.refusal.reason on a refused
request, app.guard.injection_* on a turn that matched an injection rule,
app.input_check.* with Jev's scores for the message (input_check.py), and
app.prompt.version on each chat span.

Spans are batched in memory; flush_tracing sends the last of them when the
app shuts down.

Tracing is a side channel: a failure in it may cost an attribute, never the
caller's answer.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any, AsyncIterator, Callable, Iterator, MutableMapping

from analytics.analytics import anonymize_session_id
from fastapi import HTTPException
from opentelemetry import context, trace
from opentelemetry.trace import Span, SpanKind, StatusCode

from app.config import Settings
from app.llm import estimate_cost_usd, estimate_jev_cost_usd, usage_record
from app.logging_setup import redact
from app.reply_checks import CheckResult, run_followup_checks, run_reply_checks

logger = logging.getLogger(__name__)

SERVICE_NAME = "resume-assistant"
WORKFLOW_NAME = "resume-assistant"
EXPORTERS = {"console", "otlp"}

# Longest content string a span may hold. Backends cap span size, and
# get_resume returns the whole resume on every call.
MAX_CONTENT_CHARS = 4_096
TRUNCATION_MARKER = "…[truncated]"

# A proxy until configure_tracing installs a real provider: every span is a
# no-op (is_recording() is False) when tracing is off.
_tracer = trace.get_tracer(__name__)
_provider_installed = False
_capture_content = False

# Live evals: where verdicts go besides span tags. Set by configure_tracing.
EVAL_LABEL_PREFIX = "check_"  # same label prefix as evals/scripts/tool_checks.py
_evals_url = ""
_evals_api_key = ""
# One background worker posts verdicts, so a reply never waits on Datadog.
_evals_executor: ThreadPoolExecutor | None = None


# --- Setup ------------------------------------------------------------------


def _skip_health(scope: MutableMapping[str, Any]) -> bool:
    # Railway and the uptime probe poll /health; those spans are noise.
    return scope.get("path", "").startswith("/health")


# FastAPI's built-in OpenTelemetry support (FastAPI(telemetry=...)). It traces
# each request with whatever provider configure_tracing installs, and stays
# idle while none is installed.
FASTAPI_TELEMETRY: dict[str, Any] = {
    "tracing": True,
    # Off: its log export carries exception messages and stack traces, which
    # can hold credentials. The app's own JSON logs are redacted.
    "logs": False,
    # Off: no metrics pipeline is set up, and Datadog bills OTel metrics as
    # custom metrics. Request timing is already on the server span.
    "metrics": False,
    # Off: dependency and endpoint sub-spans are noise here, and for a
    # streamed reply the endpoint span ends before the stream does.
    "operation_spans": False,
    # Never let FastAPI build its own exporters from env vars; one setup path.
    "auto_configure": False,
    "exclude": _skip_health,
}


def configure_tracing(settings: Settings) -> bool:
    """Install the tracer provider and instrument outgoing httpx calls.

    Returns True when tracing is on. Both are process-global, so they are
    installed once even though the test suite builds many apps. Incoming
    requests are traced by FastAPI itself (FASTAPI_TELEMETRY).
    """
    global _provider_installed, _capture_content, _evals_url, _evals_api_key

    exporter_name = settings.otel_traces_exporter
    if not exporter_name or exporter_name == "none":
        return False
    if exporter_name not in EXPORTERS:
        logger.warning(
            "OTEL_TRACES_EXPORTER=%r is not one of %s; tracing stays off.",
            exporter_name, sorted(EXPORTERS),
        )
        return False

    # Imported here so a box with tracing off never loads the SDK.
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

    if not _provider_installed:
        if exporter_name == "console":
            exporter = ConsoleSpanExporter()
        else:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            # Reads the endpoint and headers from the OTEL_EXPORTER_OTLP_* env vars.
            exporter = OTLPSpanExporter()

        # Resource.create also reads OTEL_RESOURCE_ATTRIBUTES, which is how a
        # backend-specific flag (Datadog's dd_llmobs_enabled) is passed in.
        provider = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": SERVICE_NAME,
                    "deployment.environment.name": settings.environment,
                }
            )
        )
        # Batching: spans queue in memory and a background thread sends them
        # every few seconds, so a request never waits on the backend.
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        HTTPXClientInstrumentor().instrument()
        _provider_installed = True

    _capture_content = settings.otel_capture_content
    _evals_url, _evals_api_key = "", ""
    if settings.llmobs_evals_enabled:
        if settings.dd_api_key:
            _evals_url = f"https://api.{settings.dd_site}/api/intake/llm-obs/v2/eval-metric"
            _evals_api_key = settings.dd_api_key
        else:
            logger.warning("LLMOBS_EVALS_ENABLED is set without DD_API_KEY; verdicts stay span tags only.")
    logger.info(
        "Tracing on: exporter=%s, content capture=%s, eval submission=%s",
        exporter_name, _capture_content, bool(_evals_url),
    )
    return True


def flush_tracing(timeout_millis: int = 2_000) -> None:
    """Send the spans still queued in the batch processor. Call on shutdown.

    The SDK's own flush runs from an atexit hook, which can't be counted on.
    uvicorn re-raises the stop signal once it has shut down. As PID 1 (the
    container) the kernel ignores that signal and atexit runs; anywhere else
    (a local run, a start command that leaves a shell in front of uvicorn)
    the process ends on the signal and the last spans are lost. Where atexit
    does run, its flush may wait up to 30 seconds, past the platform's stop
    window. This flush runs either way and is capped at ``timeout_millis``.
    """
    if _evals_executor is not None:
        # Queued live-eval posts are dropped, not awaited: each can take up
        # to 5 seconds, and the verdicts are on the spans flushed below.
        _evals_executor.shutdown(wait=False, cancel_futures=True)
    provider = trace.get_tracer_provider()
    # Only the SDK provider has force_flush; the no-op proxy used while
    # tracing is off does not, and has nothing queued.
    force_flush = getattr(provider, "force_flush", None)
    if force_flush is None:
        return
    try:
        if not force_flush(timeout_millis):
            logger.warning("Span flush on shutdown timed out after %d ms", timeout_millis)
    except Exception:
        logger.warning("Span flush on shutdown failed", exc_info=True)


# --- Content: what visitor text may leave the app -----------------------------


def safe_text(text: str) -> str:
    """Redact credential shapes, then cap the length.

    The order matters: cutting first can leave a key stub too short for the
    redaction patterns to recognize, and the stub would reach the backend.
    """
    text = redact(text)
    if len(text) > MAX_CONTENT_CHARS:
        text = text[: MAX_CONTENT_CHARS - len(TRUNCATION_MARKER)] + TRUNCATION_MARKER
    return text


def job_description_marker(text: str) -> str:
    """What a span records in place of a pasted job description. The page
    promises that job descriptions are not kept, and traces are kept; the
    length is enough to debug a slow or cut-off analysis."""
    return f"[job description not recorded: {len(text)} characters]"


def _hide_private_fields(value: Any) -> Any:
    """Tool arguments or results without the fields a trace must not keep.

    A session id is a live identifier: record whether one was sent or
    returned, never its value (gen_ai.conversation.id carries the hashed
    form). A job description is replaced by its marker, and the requirement
    map, whose rows quote the description, by its row count.
    """
    if not isinstance(value, dict):
        return value
    hidden = dict(value)
    if hidden.get("session_id"):
        hidden["session_id"] = "<hidden>"
    if isinstance(hidden.get("job_description"), str):
        hidden["job_description"] = job_description_marker(hidden["job_description"])
    if isinstance(hidden.get("requirement_map"), dict):
        rows = hidden["requirement_map"].get("requirements") or []
        hidden["requirement_map"] = f"[{len(rows)} requirements not recorded]"
    return hidden


def content_attribute(value: Any) -> str:
    """Tool arguments or results as redacted, capped JSON text.

    ensure_ascii=False keeps "résumé" readable; default=str turns values JSON
    cannot encode (dates) into text instead of failing.
    """
    return safe_text(json.dumps(value, ensure_ascii=False, default=str))


def _messages_attribute(role: str, text: str, finish_reason: str | None = None) -> str:
    """One message in the GenAI convention's shape. The text is made safe
    before serializing, so a long reply is cut without breaking the JSON."""
    message: dict[str, Any] = {
        "role": role,
        "parts": [{"type": "text", "content": safe_text(text)}],
    }
    if finish_reason:
        message["finish_reason"] = finish_reason
    return json.dumps([message], ensure_ascii=False)


def _set_content(span: Span, key: str, make: Callable[[], str]) -> None:
    """Record visitor content, only when capture is on. ``make`` builds the
    string lazily: with tracing or capture off, nothing is serialized."""
    if not (_capture_content and span.is_recording()):
        return
    try:
        span.set_attribute(key, make())
    except Exception:
        logger.warning("Could not record %s on a span", key, exc_info=True)


def _side_channel(fn: Callable[..., None]) -> Callable[..., None]:
    """Log and swallow any failure in a record_* helper."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> None:
        try:
            fn(*args, **kwargs)
        except Exception:
            logger.warning("Tracing failed in %s", fn.__name__, exc_info=True)

    return wrapper


def _mark_failed(span: Span, exc: BaseException) -> None:
    """Failed status with a low-detail error.type, never the exception text
    (an upstream error message can carry a credential)."""
    if isinstance(exc, HTTPException):
        error_type = str(exc.status_code)
    elif isinstance(exc, (asyncio.CancelledError, GeneratorExit)):
        error_type = "cancelled"  # the visitor hung up mid-stream
    else:
        error_type = type(exc).__name__
    span.set_attribute("error.type", error_type)
    span.set_status(StatusCode.ERROR)


# --- invoke_workflow: one turn of the resume assistant -----------------------


def start_workflow_span(kind: str, question: str) -> Span:
    """Start (not enter) the root span of one turn. ``kind`` is "chat" or
    "fit_analysis"; for a fit analysis, ``question`` must be
    job_description_marker, not the posting. Use workflow_span for a plain
    request, or traced_stream for a streamed one."""
    span = _tracer.start_span(f"invoke_workflow {WORKFLOW_NAME}")
    span.set_attribute("gen_ai.operation.name", "invoke_workflow")
    span.set_attribute("gen_ai.workflow.name", WORKFLOW_NAME)
    span.set_attribute("app.turn.kind", kind)
    _set_content(span, "gen_ai.input.messages", lambda: _messages_attribute("user", question))
    return span


@contextmanager
def workflow_span(kind: str, question: str) -> Iterator[Span]:
    """The turn's root span, current for the block (non-streaming routes)."""
    span = start_workflow_span(kind, question)
    with trace.use_span(
        span, end_on_exit=True, record_exception=False, set_status_on_exception=False
    ):
        try:
            yield span
        except BaseException as exc:
            _mark_failed(span, exc)
            raise


async def traced_stream(span: Span, body: AsyncIterator[str]) -> AsyncIterator[str]:
    """Run a streamed response body with ``span`` as its current span.

    The span is current only while the body runs up to its next chunk, and is
    detached before the chunk goes out: a context held across a yield leaks
    into whatever code runs between chunks. Ends the span when the body
    finishes, fails, or the visitor hangs up.

    A failure after the headers went out reaches the visitor as an ``error``
    event on a 200 response, so that event marks the span failed. Without it
    a failed web turn would count as a good one.
    """
    try:
        while True:
            token = context.attach(trace.set_span_in_context(span))
            try:
                chunk = await anext(body)
            except StopAsyncIteration:
                break
            finally:
                context.detach(token)
            if chunk.startswith("event: error\n"):
                span.set_attribute("error.type", "error_event")
                span.set_status(StatusCode.ERROR)
            yield chunk
    except BaseException as exc:
        _mark_failed(span, exc)
        raise
    finally:
        await body.aclose()
        span.end()


@_side_channel
def record_workflow_output(span: Span, reply: str, followups: list[str] | None = None) -> None:
    _set_content(span, "gen_ai.output.messages", lambda: _messages_attribute("assistant", reply))
    record_reply_checks(span, reply, followups)


# --- Live evals: code checks on every finished reply --------------------------


@_side_channel
def record_reply_checks(span: Span, reply: str, followups: list[str] | None = None) -> None:
    """Grade the finished reply with the code checks (app/reply_checks.py).

    Verdicts become tags on the root span whenever tracing is on: one
    app.eval.<check> = "pass" | "fail" per check, plus app.eval.failed (the
    names that failed) and app.eval.passed_all. Those hold no visitor text,
    so content capture does not gate them. With LLMOBS_EVALS_ENABLED and
    DD_API_KEY, each verdict is also sent to Datadog as an evaluation.

    ``followups`` are the chat turn's suggested chips. They are graded only
    when given: a cached starter reply has none, by design, so it passes None.
    """
    if not span.is_recording():
        return
    # The SDK span still holds the attributes set when it started.
    kind = (getattr(span, "attributes", None) or {}).get("app.turn.kind", "")
    results = run_reply_checks(reply, kind)
    if followups is not None and kind == "chat":
        results.update(run_followup_checks(followups))
    if not results:
        return
    failed = [name for name, result in results.items() if not result.passed]
    for name, result in results.items():
        span.set_attribute(f"app.eval.{name}", "pass" if result.passed else "fail")
    span.set_attribute("app.eval.failed", failed)
    span.set_attribute("app.eval.passed_all", not failed)
    if _evals_url:
        _submit_evals(span, results)


def _eval_metrics(span: Span, results: dict[str, CheckResult]) -> list[dict[str, Any]]:
    """The verdicts in the Evaluations API's shape.

    Datadog joins an evaluation to an OpenTelemetry span by its ids, sent as
    decimal strings. We hold the live span, so the ids come straight from it.
    """
    span_context = span.get_span_context()
    join_on = {"span": {
        "span_id": str(span_context.span_id),
        "trace_id": str(span_context.trace_id),
    }}
    now_ms = int(time.time() * 1000)
    return [
        {
            "eval_scope": "span",
            "join_on": join_on,
            "ml_app": WORKFLOW_NAME,
            "timestamp_ms": now_ms,
            "metric_type": "categorical",
            "label": EVAL_LABEL_PREFIX + name,
            "categorical_value": "pass" if result.passed else "fail",
            "assessment": "pass" if result.passed else "fail",
            "reasoning": result.reason[:1000],
            "tags": ["source:otel", "evaluator:code_check", "run:live"],
        }
        for name, result in results.items()
    ]


def _submit_evals(span: Span, results: dict[str, CheckResult]) -> None:
    global _evals_executor
    metrics = _eval_metrics(span, results)
    if _evals_executor is None:
        _evals_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="llmobs-evals")
    _evals_executor.submit(_post_evals, metrics)


def _post_evals(metrics: list[dict[str, Any]]) -> None:
    """Runs on the background worker. A failure costs the verdicts (they are
    still span tags), never a reply. Logs the status only, never the body."""
    import httpx  # the app already depends on it; imported lazily like the SDK
    from opentelemetry.instrumentation.utils import suppress_instrumentation

    body = {"data": {"type": "evaluation_metric", "attributes": {"metrics": metrics}}}
    try:
        # Without this, the httpx instrumentation would trace the POST as a
        # new root trace in APM after every reply.
        with suppress_instrumentation():
            resp = httpx.post(
                _evals_url,
                headers={"DD-API-KEY": _evals_api_key, "Content-Type": "application/json"},
                json=body,
                timeout=5.0,
            )
        if resp.status_code >= 300:
            logger.warning("Datadog rejected live evals: HTTP %s", resp.status_code)
    except Exception as exc:
        logger.warning("Could not send live evals: %s", type(exc).__name__)


@_side_channel
def record_conversation(span: Span, session_id: str, settings: Settings) -> None:
    """Group a visitor's turns. The id is hashed the way the analytics files
    hash it: the live session id never leaves the app."""
    span.set_attribute(
        "gen_ai.conversation.id",
        anonymize_session_id(session_id, settings.session_hash_secret),
    )


@_side_channel
def record_stop_event(
    session_id: str,
    settings: Settings,
    *,
    kind: str,
    phase: str,
    chars_shown: int,
    chars_received: int,
    elapsed_ms: int,
) -> None:
    """One ``visitor_stop`` span per press of the Stop button, under the
    request's server span. Counts only: what share of the answer was shown,
    and how long after sending. The conversation id groups it with the turn
    it stopped."""
    with _tracer.start_as_current_span("visitor_stop") as span:
        record_conversation(span, session_id, settings)
        span.set_attribute("app.stop.kind", kind)
        span.set_attribute("app.stop.phase", phase)
        span.set_attribute("app.stop.chars_shown", chars_shown)
        span.set_attribute("app.stop.chars_received", chars_received)
        span.set_attribute("app.stop.elapsed_ms", elapsed_ms)
        if chars_received:
            span.set_attribute(
                "app.stop.shown_ratio", round(min(chars_shown / chars_received, 1.0), 3)
            )


# --- Guardrail signals ---------------------------------------------------------


@_side_channel
def record_refusal(reason: str) -> None:
    """Tag the current span with why the guardrails refused a request (a
    fixed code from chat_service.log_refusal). For a streamed route that is
    the request's server span; for the JSON route and MCP tools, the turn's
    root."""
    trace.get_current_span().set_attribute("app.refusal.reason", reason)


@_side_channel
def record_injection_signal(rules: tuple[str, ...], span: Span | None = None) -> None:
    """Mark a turn whose input matched a prompt-injection heuristic
    (prompt_injection.py): rule names only, never the text. ``span`` is the
    turn's root; omitted, the current span."""
    if not rules:
        return
    if span is None:
        span = trace.get_current_span()
    span.set_attribute("app.guard.injection_suspected", True)
    span.set_attribute("app.guard.injection_rules", list(rules))


# --- execute_tool: one MCP tool call ------------------------------------------


@contextmanager
def tool_span(name: str, arguments: dict[str, Any]) -> Iterator[Span]:
    """An execute_tool span around one MCP tool call.

    record_exception=False: the default would attach the exception's message
    and traceback, including chained causes, to the span. record_tool_error
    records only the visitor-safe message instead.
    """
    with _tracer.start_as_current_span(
        f"execute_tool {name}",
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        span.set_attribute("gen_ai.operation.name", "execute_tool")
        span.set_attribute("gen_ai.tool.name", name)
        span.set_attribute("gen_ai.tool.type", "function")
        _set_content(
            span,
            "gen_ai.tool.call.arguments",
            lambda: content_attribute(_hide_private_fields(arguments)),
        )
        yield span


@_side_channel
def record_tool_result(span: Span, result: Any) -> None:
    _set_content(
        span, "gen_ai.tool.call.result", lambda: content_attribute(_hide_private_fields(result))
    )


def record_tool_error(span: Span, error_type: str, safe_message: str) -> None:
    """Mark the span failed with the message the caller saw.

    Recorded whether or not content capture is on: refusals (rate limit, quota)
    are the security signal, and the message is visitor-safe by construction.
    """
    span.set_attribute("error.type", error_type)
    span.set_status(StatusCode.ERROR, safe_message)


# --- retrieval and routing ----------------------------------------------------


@contextmanager
def retrieval_span(query: str) -> Iterator[Span]:
    with _tracer.start_as_current_span(
        "retrieval resume", record_exception=False, set_status_on_exception=False
    ) as span:
        span.set_attribute("gen_ai.operation.name", "retrieval")
        span.set_attribute("gen_ai.data_source.id", "resume")
        _set_content(span, "gen_ai.retrieval.query.text", lambda: safe_text(query))
        yield span


@_side_channel
def record_retrieval(span: Span, used_rag: bool, sources: list[dict[str, Any]]) -> None:
    # Resume chunk titles and scores: public data, not visitor content, so
    # recorded whenever tracing is on.
    span.set_attribute("app.retrieval.used_rag", used_rag)
    span.set_attribute(
        "gen_ai.retrieval.documents",
        json.dumps(
            [{"id": s["title"], "score": s["score"]} for s in sources], ensure_ascii=False
        ),
    )


@contextmanager
def route_span() -> Iterator[Span]:
    """The router's decision, timed as its own span (APM shows its latency).

    No gen_ai operation name: the GenAI conventions have none for a routing
    step, and Datadog LLM Observability shows a span with an unknown one as a
    "workflow". Without one, LLM Observability leaves the span out, so the
    decision (every app.route.* attribute) and the input check that
    rides on the same Jev request (app.input_check.*) are also copied onto
    the span that was current when routing started: the turn's root
    (invoke_workflow, or execute_tool for MCP callers), where they show as
    tags.
    """
    parent = trace.get_current_span()
    with _tracer.start_as_current_span(
        "route_model", record_exception=False, set_status_on_exception=False
    ) as span:
        yield span
    _copy_route_attributes(span, parent)


@_side_channel
def _copy_route_attributes(route: Span, parent: Span) -> None:
    # A recording SDK span exposes its attributes, even after it ends; the
    # no-op span used when tracing is off has none, so nothing is copied.
    for key, value in (getattr(route, "attributes", None) or {}).items():
        if key.startswith(("app.route.", "app.input_check.")):
            parent.set_attribute(key, value)


@_side_channel
def record_route(span: Span, model_id: str, reason: str) -> None:
    span.set_attribute("app.route.model", model_id)
    span.set_attribute("app.route.reason", reason)


# --- text_completion: one TypeSafe Jev call -------------------------------------


@contextmanager
def jev_span(purpose: str, model: str, input_text: str) -> Iterator[Span]:
    """An LLM span around one TypeSafe System One request. Pass the parsed
    response body to record_jev_response.

    ``purpose`` says which feature asked: "route" (the model router and the
    log-only input check, one request),
    "answer_check" (the log-only answer review),
    "fit_map" or "fit_matrix" (the JD requirement map and its grid).
    ``input_text`` is the visitor text Jev judged, recorded only with content
    capture on. For a job description, pass job_description_marker instead.

    gen_ai.operation.name is what makes Datadog LLM Observability draw the
    span as an LLM call, and so count it on the cost page. Jev returns typed
    probabilities, not chat, so text_completion is the closest GenAI
    operation; Datadog maps chat, text_completion and generate_content alike.
    """
    with _tracer.start_as_current_span(
        f"text_completion {model}",
        kind=SpanKind.CLIENT,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        span.set_attribute("gen_ai.operation.name", "text_completion")
        span.set_attribute("gen_ai.provider.name", "typesafe")
        span.set_attribute("gen_ai.request.model", model)
        span.set_attribute("app.jev.purpose", purpose)
        _set_content(span, "gen_ai.input.messages", lambda: _messages_attribute("user", input_text))
        try:
            yield span
        except BaseException as exc:
            _mark_failed(span, exc)
            raise


@_side_channel
def record_jev_response(span: Span, body: Any) -> None:
    """Resolved model, tokens, cost and (with capture on) Jev's answers, from
    one /v1/systemone response body.

    The cost goes in gen_ai.usage.cost.amount, which Datadog keeps as the
    span's cost (it has no TypeSafe prices of its own), and in
    app.cost_usd_estimate, as on the chat span.
    """
    if not isinstance(body, dict):
        return
    model = body.get("model")
    if isinstance(model, str):
        span.set_attribute("gen_ai.response.model", model)  # e.g. jev-1.14.0
    usage = body.get("usage")
    if isinstance(usage, dict):
        input_tokens = int(usage.get("input_tokens") or 0)
        span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
        span.set_attribute("gen_ai.usage.output_tokens", int(usage.get("output_tokens") or 0))
        cost = estimate_jev_cost_usd(input_tokens)
        span.set_attribute("gen_ai.usage.cost.amount", cost)
        span.set_attribute("gen_ai.usage.cost.currency", "USD")
        span.set_attribute("app.cost_usd_estimate", cost)
    _set_content(
        span,
        "gen_ai.output.messages",
        lambda: _messages_attribute(
            "assistant", json.dumps(body.get("answers"), ensure_ascii=False, default=str)
        ),
    )


# --- chat: one Claude call ----------------------------------------------------


@contextmanager
def chat_span(
    model: str, max_tokens: int, user_text: str, prompt_version: str = ""
) -> Iterator[Span]:
    """A chat span around one Anthropic messages call. Pass the response to
    record_chat_response.

    Started without becoming the current span: the streaming routes send
    chunks to the visitor inside it, and a current span must not be held
    across a yield. It is still a child of the span current when it starts.
    Only the turn's newest user message is recorded, not the history (earlier
    turns are in their own spans, grouped by gen_ai.conversation.id).
    For a fit analysis, ``user_text`` is JDPrompt.traced_user_text, which has
    no job description in it.
    ``prompt_version`` (llm.prompt_fingerprint) lets a query compare cost and
    quality before and after a prompt edit.
    """
    span = _tracer.start_span(f"chat {model}", kind=SpanKind.CLIENT)
    span.set_attribute("gen_ai.operation.name", "chat")
    span.set_attribute("gen_ai.provider.name", "anthropic")
    span.set_attribute("gen_ai.request.model", model)
    span.set_attribute("gen_ai.request.max_tokens", max_tokens)
    if prompt_version:
        span.set_attribute("app.prompt.version", prompt_version)
    _set_content(span, "gen_ai.input.messages", lambda: _messages_attribute("user", user_text))
    try:
        yield span
    except BaseException as exc:
        _mark_failed(span, exc)
        raise
    finally:
        span.end()


@contextmanager
def record_usage_if_cut_short(span: Span, stream: Any) -> Iterator[None]:
    """Wrap the loop that reads a messages stream (``stream`` is the object
    ``client.messages.stream()`` yields).

    If the loop ends early (the visitor hung up, or the stream failed), the
    tokens used so far are still billed, so record them before the chat span
    ends. Input and cache tokens are exact: the stream's first event reports
    them. Output tokens are a floor: Anthropic sends the final output count
    only at the end of the stream. ``app.usage.partial`` marks the span, so a
    cost query can tell a floor from a full count.
    """
    try:
        yield
    except BaseException:  # includes CancelledError and GeneratorExit
        _record_partial_chat_response(span, stream)
        raise


@_side_channel
def _record_partial_chat_response(span: Span, stream: Any) -> None:
    try:
        # The SDK builds this snapshot from the stream's events; reading it
        # before the first event arrives raises.
        snapshot = stream.current_message_snapshot
    except Exception:
        return  # no event yet: no usage reported, nothing to record
    record_chat_response(span, snapshot)
    span.set_attribute("app.usage.partial", True)


@_side_channel
def record_chat_response(span: Span, message: Any) -> None:
    """Model, finish reason, tokens, estimated cost, and (with capture on)
    the reply text, from one messages response.

    The reply is recorded as the model wrote it, FOLLOWUPS line included:
    this span is the model's raw output, which is what a prompt-format bug
    shows up in. The turn's root span records the cleaned reply the visitor
    saw."""
    model = getattr(message, "model", None)
    if isinstance(model, str):
        span.set_attribute("gen_ai.response.model", model)
    response_id = getattr(message, "id", None)
    if isinstance(response_id, str):
        span.set_attribute("gen_ai.response.id", response_id)
    stop_reason = getattr(message, "stop_reason", None)
    if not isinstance(stop_reason, str):
        stop_reason = None
    if stop_reason:
        span.set_attribute("gen_ai.response.finish_reasons", [stop_reason])

    usage = usage_record(message)
    if usage:
        cache_read = usage["cache_read_input_tokens"]
        cache_write = usage["cache_creation_input_tokens"]
        # Anthropic's input_tokens excludes cached tokens; the GenAI convention
        # counts all input, with the cached parts also broken out.
        span.set_attribute(
            "gen_ai.usage.input_tokens", usage["input_tokens"] + cache_read + cache_write
        )
        span.set_attribute("gen_ai.usage.output_tokens", usage["output_tokens"])
        span.set_attribute("gen_ai.usage.cache_read.input_tokens", cache_read)
        span.set_attribute("gen_ai.usage.cache_creation.input_tokens", cache_write)
        # The same list-price estimate the analytics files store, to compare
        # with the backend's own estimate.
        cost = estimate_cost_usd(model, usage) if isinstance(model, str) else None
        if cost is not None:
            span.set_attribute("app.cost_usd_estimate", cost)

    reply = "".join(
        getattr(block, "text", "")
        for block in getattr(message, "content", None) or []
        if getattr(block, "type", None) == "text"
    )
    _set_content(
        span,
        "gen_ai.output.messages",
        lambda: _messages_attribute("assistant", reply, stop_reason),
    )
