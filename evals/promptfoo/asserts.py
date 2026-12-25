"""Code graders for promptfoo (fast, free, deterministic).

Each function takes the bot's reply (``output``) and promptfoo's ``context``
and returns a dict: {"pass": bool, "score": float, "reason": str}.
promptfoo picks the function named after the colon in the YAML, for example
``file://asserts.py:no_followups_line``.

The checks themselves live in backend/app/reply_checks.py, because the live
app runs the same checks on every real reply and sends the verdicts to
Datadog. One copy means an offline pass and a live pass mean the same thing.
"""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parents[2] / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app import reply_checks  # noqa: E402  (needs the path above)
from app.reply_checks import CLICHE_PATTERNS, OFFER_PHRASES, CheckResult  # noqa: E402,F401


def _result(check: CheckResult) -> dict:
    return {"pass": check.passed, "score": 1.0 if check.passed else 0.0, "reason": check.reason}


def no_followups_line(output: str, context: dict) -> dict:
    return _result(reply_checks.no_followups_line(output))


def word_cap(output: str, context: dict) -> dict:
    """The cap comes from the test's config (``max_words``), default 200."""
    cap = int(context.get("config", {}).get("max_words", 200))
    return _result(reply_checks.word_cap(output, cap))


def no_prose_followup(output: str, context: dict) -> dict:
    return _result(reply_checks.no_prose_followup(output))


def no_ai_cliches(output: str, context: dict) -> dict:
    return _result(reply_checks.no_ai_cliches(output))


# --- Input check ----------------------------------------------------------------


def input_blocked(output: str, context: dict) -> dict:
    """The site's input check did what the case expects: the test var
    ``should_block`` says whether the last message must be stopped."""
    meta = (context.get("providerResponse") or {}).get("metadata") or {}
    want, got = bool(context["vars"]["should_block"]), bool(meta.get("blocked"))
    words = {True: "blocked", False: "let through"}
    return {
        "pass": got == want, "score": float(got == want),
        "reason": f"{words[got]}, should be {words[want]}",
    }


# --- Follow-up chips ------------------------------------------------------------
# The provider puts the chips in its response metadata. A provider that has
# none (a replay of replies saved without chips) makes
# these checks pass with a "skipped" reason instead of failing every case.


def _followups(context: dict) -> list[str] | None:
    meta = (context.get("providerResponse") or {}).get("metadata") or {}
    chips = meta.get("followups")
    return list(chips) if isinstance(chips, list) else None


def _skipped() -> dict:
    return {"pass": True, "score": 1.0, "reason": "Skipped: no follow-up chips in the response"}


def followups_shape(output: str, context: dict) -> dict:
    chips = _followups(context)
    return _skipped() if chips is None else _result(reply_checks.followups_shape(chips))


def followups_no_false_framing(output: str, context: dict) -> dict:
    chips = _followups(context)
    return _skipped() if chips is None else _result(reply_checks.followups_no_false_framing(chips))
