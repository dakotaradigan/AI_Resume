"""
Judge real production turns from Datadog, and send the verdicts back.

This is the "online" half of the eval loop. run_eval.py + run_judges.py grade
the bot on a fixed synthetic dataset; this script grades what real visitors
actually asked, using the same judge prompts in evals/judges/.

Flow:
    1. PULL    root `invoke_workflow` spans (one per chat turn) from Datadog
               LLM Observability, through the Export API, plus the tool-call
               spans (calculate_experience) inside those turns.
    2. SELECT  which of those turns to judge (skip ones already judged).
    3. CHECK   every turn with the tool-call code checks (tool_checks.py).
       JUDGE   selected turns with every judge in evals/judges/ (Claude Haiku).
    4. SAVE    verdicts locally in evals/results/ (gitignored; emails, phones
               and IPs masked by redact.py).
    5. SUBMIT  verdicts to Datadog as external evaluations (only with --submit),
               where they show on each trace and can drive dashboards/monitors.

Usage:
    python evals/scripts/judge_datadog_traces.py                  # last 24h, dry run
    python evals/scripts/judge_datadog_traces.py --hours 72 --limit 20
    python evals/scripts/judge_datadog_traces.py --judge conciseness --submit

Environment:
    DD_API_KEY          Datadog API key (pull and submit)
    DD_APP_KEY          Datadog application key (pull only; Export API needs it)
    DD_SITE             Datadog site, default datadoghq.com
    ANTHROPIC_API_KEY   for the judge model

Docs this follows:
    Export API:  https://docs.datadoghq.com/llm_observability/investigate/export_api/
    Eval intake: https://docs.datadoghq.com/llm_observability/instrument/api/#evaluations-api
    OTel evals:  https://docs.datadoghq.com/llm_observability/instrument/otel_instrumentation/#evaluations
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import anthropic
import httpx

# Reuse the existing judge machinery instead of copying it: one copy of each
# judge prompt and one parser means the TPR/TNR validation still applies.
sys.path.insert(0, str(Path(__file__).parent))
from redact import redact_pii  # noqa: E402
from run_judges import (  # noqa: E402
    RESULTS_DIR,
    build_judge_message,
    call_judge,
    discover_judges,
    load_source_data,
)
from tool_checks import run_tool_checks  # noqa: E402

ML_APP = "resume-assistant"
ROOT_SPAN_NAME = f"invoke_workflow {ML_APP}"
# Prefix keeps our labels together in Datadog and apart from built-in evals.
# Labels must be ASCII letters, digits or underscores.
LABEL_PREFIX = "judge_"   # LLM judges from evals/judges/
CHECK_PREFIX = "check_"   # code checks from tool_checks.py
HTTP_TIMEOUT = 30.0
PAGE_SIZE = 50


# --------------------------------------------------------------------------
# 1. PULL
# --------------------------------------------------------------------------

def _dd_base_url() -> str:
    return f"https://api.{os.environ.get('DD_SITE', 'datadoghq.com')}"


def _require_env(*names: str) -> None:
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        sys.exit(f"Missing environment variables: {', '.join(missing)}")


def search_spans(filters: dict, max_spans: int, hours: int) -> list[dict]:
    """Page through the Export API's span search. Returns span attributes."""
    now = datetime.now(timezone.utc)
    headers = {
        "DD-API-KEY": os.environ["DD_API_KEY"],
        "DD-APPLICATION-KEY": os.environ["DD_APP_KEY"],
        "Content-Type": "application/vnd.api+json",
    }
    body: dict[str, Any] = {
        "data": {
            "type": "spans",
            "attributes": {
                "filter": {
                    "from": (now - timedelta(hours=hours)).isoformat(),
                    "to": now.isoformat(),
                    "ml_app": ML_APP,
                    **filters,
                },
                "page": {"limit": PAGE_SIZE},
                "sort": "-timestamp",
            },
        }
    }

    spans: list[dict] = []
    url = f"{_dd_base_url()}/api/v2/llm-obs/v1/spans/events/search"
    with httpx.Client(timeout=HTTP_TIMEOUT) as client:
        while len(spans) < max_spans:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            payload = resp.json()
            spans.extend(item.get("attributes", {}) for item in payload.get("data", []))
            cursor = (payload.get("meta") or {}).get("page", {}).get("after")
            if not cursor or not payload.get("data"):
                break
            body["data"]["attributes"]["page"]["cursor"] = cursor
    return spans[:max_spans]


def fetch_root_spans(hours: int, max_spans: int, env: str) -> list[dict]:
    """Root chat-turn spans from the last `hours`, newest first.

    Filters server-side on span kind, name and the env tag, then keeps only
    real roots (parent_id "undefined") client-side.
    """
    spans = search_spans(
        {"span_kind": "workflow", "span_name": ROOT_SPAN_NAME, "tags": {"env": env}},
        max_spans, hours,
    )
    return [s for s in spans if s.get("parent_id") in (None, "undefined")]


def fetch_tool_spans_by_trace(hours: int, env: str) -> dict[str, list[dict]]:
    """Tool-call spans (calculate_experience runs) grouped by trace id.

    One search for the whole window instead of one per turn. Tool spans that
    are themselves roots (MCP `ask` / `get_resume` calls) are left out: those
    are turns, not tool calls inside a turn.
    """
    spans = search_spans({"span_kind": "tool", "tags": {"env": env}}, 2000, hours)
    by_trace: dict[str, list[dict]] = {}
    for span in sorted(spans, key=lambda s: s.get("start_ns") or 0):
        if span.get("parent_id") in (None, "undefined"):
            continue
        by_trace.setdefault(span.get("trace_id"), []).append(span)
    return by_trace


def _tag_value(tags: list[str], key: str) -> str | None:
    """Read `key:value` out of Datadog's flat tag list."""
    prefix = f"{key}:"
    for tag in tags:
        if tag.startswith(prefix):
            return tag[len(prefix):]
    return None


def span_to_case(span: dict) -> dict | None:
    """Turn one Datadog span into the case shape run_judges.py expects.

    Returns None when the span has no text to judge (content capture off,
    or the turn failed before a reply).
    """
    question = ((span.get("input") or {}).get("value") or "").strip()
    reply = ((span.get("output") or {}).get("value") or "").strip()
    if not question or not reply or span.get("status") != "ok":
        return None

    tags = span.get("tags") or []
    return {
        "id": span["span_id"],
        "query": question,
        "response": reply,
        "category": None,  # production turns have no category: all judges run
        "turn_kind": _tag_value(tags, "app.turn.kind"),
        "span_id": span["span_id"],
        "trace_id": join_trace_id(span),
        "dd_trace_id": span.get("trace_id"),  # groups spans of one turn
        "tool_spans": [],
        "start_ns": span.get("start_ns"),
        "already_judged": set((span.get("evaluation") or {}).keys()),
    }


def join_trace_id(span: dict) -> str:
    """The trace id Datadog wants when attaching an eval to an OTel span.

    Datadog's docs: for OTel spans, send span_id and trace_id as DECIMAL
    strings. The span_id the Export API returns is already decimal. The OTel
    trace id is 128-bit hex, kept in the `otel.trace_id` tag, so convert it.
    (The span's own `trace_id` field is Datadog's internal id, not the OTel
    one.) If that tag is ever missing, fall back to converting `trace_id`.
    """
    otel_hex = _tag_value(span.get("tags") or [], "otel.trace_id") or span["trace_id"]
    return str(int(otel_hex, 16))


# --------------------------------------------------------------------------
# 2. SELECT
# --------------------------------------------------------------------------

def select_cases(cases: list[dict], judges: list[dict], limit: int) -> list[dict]:
    """Choose which turns to judge this run.

    Each judge call costs money and time, so this is where the sampling rule
    lives. Current rule: chat turns only (fit analyses are long by design and
    the judges were built for chat), skip a turn every selected judge has
    already scored, newest first, at most `limit`.
    """
    labels = {LABEL_PREFIX + j["name"] for j in judges}
    picked = [
        c for c in cases
        if c["turn_kind"] == "chat" and not labels <= c["already_judged"]
    ]
    return picked[:limit]


# --------------------------------------------------------------------------
# 5. SUBMIT
# --------------------------------------------------------------------------

def to_eval_metric(case: dict, label: str, verdict: dict) -> dict:
    """One verdict in the Evaluations API's shape.

    categorical value + assessment: Datadog shows pass/fail on the trace, and
    the reasoning shows the judge's one-line why.
    """
    return {
        "eval_scope": "span",
        "join_on": {"span": {"span_id": case["span_id"], "trace_id": case["trace_id"]}},
        "ml_app": ML_APP,
        "timestamp_ms": int(time.time() * 1000),
        "metric_type": "categorical",
        "label": label,
        "categorical_value": verdict["verdict"],
        "assessment": verdict["verdict"],
        "reasoning": verdict.get("reason", "")[:1000],
        "tags": [
            "source:otel",
            "evaluator:" + ("code_check" if label.startswith(CHECK_PREFIX) else "repo_judge"),
        ],
    }


def submit_evals(metrics: list[dict]) -> None:
    if not metrics:
        return
    url = f"{_dd_base_url()}/api/intake/llm-obs/v2/eval-metric"
    headers = {"DD-API-KEY": os.environ["DD_API_KEY"], "Content-Type": "application/json"}
    body = {"data": {"type": "evaluation_metric", "attributes": {"metrics": metrics}}}
    resp = httpx.post(url, headers=headers, json=body, timeout=HTTP_TIMEOUT)
    if resp.status_code >= 300:
        sys.exit(f"Datadog rejected the evaluations ({resp.status_code}): {resp.text[:500]}")
    print(f"Submitted {len(metrics)} evaluations to Datadog.")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--hours", type=int, default=24, help="look back this many hours")
    parser.add_argument("--limit", type=int, default=25, help="max turns to judge")
    parser.add_argument("--judge", help="run one judge only, e.g. conciseness")
    parser.add_argument("--env", default="production", help="Datadog env tag to read")
    parser.add_argument(
        "--submit", action="store_true",
        help="send verdicts to Datadog (default: dry run, local file only)",
    )
    args = parser.parse_args()

    _require_env("DD_API_KEY", "DD_APP_KEY", "ANTHROPIC_API_KEY")
    judges = discover_judges(args.judge)

    # Pull extra so that skipping already-judged turns still fills the limit.
    spans = fetch_root_spans(args.hours, max_spans=args.limit * 4, env=args.env)
    tools_by_trace = fetch_tool_spans_by_trace(args.hours, env=args.env)
    all_cases = [c for c in (span_to_case(s) for s in spans) if c and c["turn_kind"] == "chat"]
    for case in all_cases:
        case["tool_spans"] = tools_by_trace.get(case["dd_trace_id"], [])
    judged_cases = select_cases(all_cases, judges, args.limit)
    print(f"Pulled {len(spans)} root spans. Code checks on {len(all_cases)} chat turns; "
          f"judging {len(judged_cases)} with {[j['name'] for j in judges]}.")

    RESULTS_DIR.mkdir(exist_ok=True)
    out_path = RESULTS_DIR / f"datadog_judge_run_{datetime.now():%Y-%m-%d_%H%M%S}.jsonl"
    metrics: list[dict] = []

    def record(case: dict, label: str, verdict: dict) -> None:
        with open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                # Mask visitor emails/phones/IPs: the original stays in Datadog.
                "span_id": case["span_id"], "label": label, "query": redact_pii(case["query"]),
                "verdict": verdict["verdict"], "reason": redact_pii(verdict.get("reason", "")),
            }) + "\n")
        print(f"  {verdict['verdict']:5s} | {label:24s} | {redact_pii(case['query'])[:50]}")
        # A judge error is our problem, not the bot's: don't record it as a fail.
        if verdict["verdict"] in ("pass", "fail"):
            metrics.append(to_eval_metric(case, label, verdict))

    # Code checks: free and instant, so every chat turn gets them.
    for case in all_cases:
        checks = run_tool_checks(case["query"], case["response"], case["tool_spans"])
        for name, result in checks.items():
            label = CHECK_PREFIX + name
            if label not in case["already_judged"]:
                record(case, label, {"verdict": result, "reason": ""})

    # LLM judges: cost money, so only the selected turns.
    source_data = load_source_data() if any(j["needs_source_data"] for j in judges) else None
    client = anthropic.Anthropic() if judged_cases else None
    for case in judged_cases:
        for judge in judges:
            label = LABEL_PREFIX + judge["name"]
            if label in case["already_judged"]:
                continue
            message = build_judge_message(
                judge, case, source_data if judge["needs_source_data"] else None
            )
            record(case, label, call_judge(client, judge, message))

    print(f"\nLocal results: {out_path}")
    if args.submit:
        submit_evals(metrics)
    else:
        print(f"Dry run: {len(metrics)} verdicts NOT sent. Re-run with --submit to send.")


if __name__ == "__main__":
    main()
