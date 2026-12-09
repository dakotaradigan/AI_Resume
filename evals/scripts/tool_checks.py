"""
Code-based checks for the calculate_experience tool call.

Why code, not an LLM judge: the tool is deterministic (pure date math over
data/resume.json), so most questions about it have one right answer that
Python can compute. A code check is free, instant and never disagrees with
itself. Save LLM judges for questions that need judgment.

Four checks, one per layer of a tool call (the standard way to eval agents:
did it pick the tool, call it right, get a right result, use the result):

    tool_selection   Should the turn have called the tool, and did it?
    tool_call_ok     Did the call succeed (no error result)?
    tool_result      Does the recorded result match a fresh run of the tool?
    tool_answer      Does the reply state the years the tool returned?

Each check returns "pass", "fail", or None (not applicable to this turn).
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

# The tool lives in the app; import it so the check recomputes with the exact
# same code the bot ran.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.content import load_resume_json_public  # noqa: E402
from app.tools import EXPERIENCE_TOOL_NAME, calculate_experience  # noqa: E402

# Questions that ask how long Dakota has worked. A turn that matches should
# call the tool. This is a heuristic: it decides what "should have called"
# means, so tune it after reading real turns.
EXPERIENCE_QUESTION = re.compile(
    r"\bhow (long|many (years|months))\b"
    r"|\byears of (experience|work)\b"
    r"|\btenure\b",
    re.IGNORECASE,
)


def needs_tool(question: str) -> bool:
    """True when the question asks for a length of experience."""
    return bool(EXPERIENCE_QUESTION.search(question))


def _parse_json(text: str | None) -> Any:
    try:
        return json.loads(text) if text else None
    except (TypeError, ValueError):
        return None


def span_date(start: int | None) -> date | None:
    """The day a span ran, from Datadog's start time (ms or ns)."""
    if not start:
        return None
    seconds = start / 1e9 if start > 1e14 else start / 1e3
    return datetime.fromtimestamp(seconds, tz=timezone.utc).date()


def tool_selection(question: str, tool_spans: list[dict]) -> str:
    called = bool(tool_spans)
    return "pass" if called == needs_tool(question) else "fail"


def tool_call_ok(tool_spans: list[dict]) -> str | None:
    if not tool_spans:
        return None
    return "pass" if all(s.get("status") == "ok" for s in tool_spans) else "fail"


def tool_result(tool_span: dict, resume: dict | None = None) -> str | None:
    """Re-run the tool with the same input and date; compare total months.

    A fail here means the tool's code or the resume changed since the turn
    ran (a regression), not that the model did anything wrong.
    """
    recorded = _parse_json((tool_span.get("output") or {}).get("value"))
    args = _parse_json((tool_span.get("input") or {}).get("value")) or {}
    day = span_date(tool_span.get("start_ns"))
    if tool_span.get("status") != "ok" or not isinstance(recorded, dict) or not day:
        return None
    fresh = calculate_experience(
        resume or load_resume_json_public(), company=args.get("company") or None, today=day
    )
    return "pass" if fresh["total_months"] == recorded.get("total_months") else "fail"


def tool_answer(reply: str, tool_span: dict) -> str | None:
    """Does the reply state the tool's number of years?

    Accepts "7 years", "7.4 years" or "7+ years". Passes if any year count
    in the reply matches, because replies often add a role's own length
    ("almost 2 years as Senior PM"). None when the reply gives no year count.
    """
    recorded = _parse_json((tool_span.get("output") or {}).get("value"))
    if not isinstance(recorded, dict) or "total_months" not in recorded:
        return None
    whole = recorded["total_months"] // 12
    allowed = {str(whole), str(recorded.get("total_years"))}
    stated = re.findall(r"(\d+(?:\.\d+)?)\+?\s*(?:years|yrs)", reply, re.IGNORECASE)
    if not stated:
        return None
    return "pass" if any(n in allowed for n in stated) else "fail"


def run_tool_checks(question: str, reply: str, tool_spans: list[dict]) -> dict[str, str]:
    """All checks for one turn. Leaves out checks that don't apply."""
    experience_spans = [s for s in tool_spans if s.get("name") == EXPERIENCE_TOOL_NAME]
    results: dict[str, str | None] = {
        "tool_selection": tool_selection(question, experience_spans),
        "tool_call_ok": tool_call_ok(experience_spans),
    }
    # Grade the last successful call: after an error Claude may retry.
    ok_calls = [s for s in experience_spans if s.get("status") == "ok"]
    if ok_calls:
        results["tool_result"] = tool_result(ok_calls[-1])
        results["tool_answer"] = tool_answer(reply, ok_calls[-1])
    return {k: v for k, v in results.items() if v is not None}
