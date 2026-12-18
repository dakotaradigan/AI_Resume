"""Tools Claude may call during a chat turn.

One tool today, ``calculate_experience``: exact date math over the
experience section of data/resume.json. Language models are unreliable at
adding up month ranges ("Jul 2019 - Dec 2020" plus four more roles), so the
model asks this code instead and gets the same answer every time for the
same resume and date. That is what "deterministic" means here: no model, no
network, no randomness. Pure Python over a JSON file.

How a tool call works (the manual tool-use loop, see chat_service):
1. The request lists TOOLS. Claude reads each tool's description and schema.
2. If Claude wants a tool, the response stops with stop_reason "tool_use" and
   holds a tool_use block: a name, an id, and an input dict.
3. This module runs the tool and returns a tool_result block with that id.
4. The app sends the conversation back with the result, and Claude writes
   the answer using it.

Each run is traced as an ``execute_tool calculate_experience`` span, so it
shows in Datadog LLM Observability as a tool step inside the turn.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

from app.content import load_resume_json_public
from app.telemetry import record_tool_error, record_tool_result, tool_span

logger = logging.getLogger(__name__)

EXPERIENCE_TOOL_NAME = "calculate_experience"

# What Claude sees. The description is a prompt: it says WHEN to call the
# tool, because the model decides that from this text alone.
TOOLS: list[dict[str, Any]] = [
    {
        "name": EXPERIENCE_TOOL_NAME,
        "description": (
            "Calculate Dakota's exact years and months of professional "
            "experience from the dates on his resume, counted up to today. "
            "Call this whenever an answer states how long Dakota has worked "
            "overall, at one company, or in product management, instead of "
            "doing the date math yourself or quoting a fixed number. Returns "
            "the total (internships are listed but not counted), plus each "
            "role with its start, end and length in months."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "company": {
                    "type": "string",
                    "description": (
                        "Optional. Count only roles at a company whose name "
                        "contains this text, e.g. 'Parametric'. Leave it out "
                        "for all experience."
                    ),
                },
                "role": {
                    "type": "string",
                    "description": (
                        "Optional. Count only roles whose title contains this "
                        "text, e.g. 'Product' for his product management years."
                    ),
                },
            },
            "additionalProperties": False,
        },
    }
]

# Requests in which Claude may call tools; the request after them must answer. One call
# covers every question this tool answers; the second round is slack for a
# retry after an error. The last round sends tool_choice "none".
MAX_TOOL_ROUNDS = 2

_MONTH_FORMAT = "%b %Y"  # "Sep 2026", the format resume.json uses
_PRESENT = "present"


def _parse_month(text: str, today: date) -> date:
    """'Sep 2026' -> date(2026, 9, 1); 'Present' -> the first of this month."""
    text = text.strip()
    if text.lower() == _PRESENT:
        return today.replace(day=1)
    return datetime.strptime(text, _MONTH_FORMAT).date()


def _months_between(start: date, end: date) -> int:
    # End month is exclusive, so back-to-back roles ("Jan 2023 - Jan 2025",
    # then "Jan 2025 - Sep 2026") never count the shared month twice.
    return (end.year - start.year) * 12 + (end.month - start.month)


def _merged_months(spans: list[tuple[date, date]]) -> int:
    """Total months covered, counting overlapping roles once."""
    total = 0
    current_start: date | None = None
    current_end: date | None = None
    for start, end in sorted(spans):
        if current_end is None or start > current_end:
            if current_start is not None and current_end is not None:
                total += _months_between(current_start, current_end)
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    if current_start is not None and current_end is not None:
        total += _months_between(current_start, current_end)
    return total


def calculate_experience(
    resume: dict[str, Any],
    company: str | None = None,
    today: date | None = None,
    role: str | None = None,
) -> dict[str, Any]:
    """The tool itself: a pure function, so a test can pin ``today``.

    Raises ValueError for a filter that matches no role, so the caller can
    tell Claude which companies exist. Internships are listed but left out of
    the total.
    """
    today = today or date.today()
    roles = []
    spans: list[tuple[date, date]] = []
    for entry in resume.get("experience", []):
        if company and company.lower() not in entry.get("company", "").lower():
            continue
        if role and role.lower() not in entry.get("role", "").lower():
            continue
        start_text, _, end_text = entry.get("duration", "").partition(" - ")
        start, end = _parse_month(start_text, today), _parse_month(end_text, today)
        counted = entry.get("type", "").lower() != "internship"
        if counted:
            spans.append((start, end))
        roles.append({
            "company": entry.get("company", ""),
            "role": entry.get("role", ""),
            "start": start_text.strip(),
            "end": end_text.strip(),
            "months": _months_between(start, end),
            "counted": counted,
        })

    if not roles:
        known = sorted({e.get("company", "") for e in resume.get("experience", [])})
        raise ValueError(f"No roles match company {company!r} / role {role!r}. Companies: {known}")

    total = _merged_months(spans)
    return {
        "as_of": today.isoformat(),
        "company_filter": company,
        "role_filter": role,
        "total_months": total,
        "total_years": round(total / 12, 1),
        "years_and_months": f"{total // 12} years, {total % 12} months",
        "roles": roles,
    }


def run_tool(name: str, tool_input: Any, today: date | None = None) -> tuple[str, bool]:
    """Run one tool call. Returns (result text, is_error).

    Never raises: a bad call becomes an error result that Claude reads and
    can recover from, instead of a failed turn for the visitor.
    """
    if name != EXPERIENCE_TOOL_NAME:
        return f"Unknown tool {name!r}.", True
    # Validate the input ourselves: the schema guides the model but does not
    # guarantee what it sends.
    if not isinstance(tool_input, dict) or set(tool_input) - {"company", "role"}:
        return "Invalid input: only optional 'company' and 'role' strings are accepted.", True
    company, role = tool_input.get("company"), tool_input.get("role")
    for key, value in (("company", company), ("role", role)):
        if value is not None and not isinstance(value, str):
            return f"Invalid input: '{key}' must be a string.", True
    try:
        result = calculate_experience(
            load_resume_json_public(), company=company or None, today=today, role=role or None
        )
    except ValueError as exc:
        return str(exc), True
    return json.dumps(result, ensure_ascii=False), False


def run_tool_calls(content: list[Any]) -> list[dict[str, Any]]:
    """Run every tool_use block in one assistant response.

    Returns the tool_result blocks for the next user message: all of them in
    one message, each with the id of the call it answers (the API pairs them
    by id). Each call gets its own execute_tool span, a child of the span
    current when this runs (the turn's root).
    """
    results = []
    for block in content:
        if getattr(block, "type", None) != "tool_use":
            continue
        with tool_span(block.name, block.input) as span:
            span.set_attribute("gen_ai.tool.call.id", block.id)
            text, is_error = run_tool(block.name, block.input)
            if is_error:
                record_tool_error(span, "invalid_tool_call", text)
            else:
                record_tool_result(span, json.loads(text))
        results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": text,
            "is_error": is_error,
        })
    return results


def tool_round_kwargs(round_index: int) -> dict[str, Any]:
    """The tool parameters for one request in the loop.

    Every request lists TOOLS, because a conversation holding tool_use blocks
    must still declare the tool. The last round forbids new calls
    (tool_choice "none"), so the loop always ends in an answer.
    """
    if round_index >= MAX_TOOL_ROUNDS:
        return {"tools": TOOLS, "tool_choice": {"type": "none"}}
    return {"tools": TOOLS}


def add_usage(total: dict[str, int] | None, usage: dict[str, int] | None) -> dict[str, int] | None:
    """Sum token counts across the requests of one turn (one per round)."""
    if usage is None:
        return total
    if total is None:
        return dict(usage)
    return {key: total.get(key, 0) + value for key, value in usage.items()}
