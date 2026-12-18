"""Code checks on a finished bot reply (fast, free, deterministic).

One source of truth for two callers:
- the live app grades every web reply as it finishes and puts the verdicts on
  the turn's trace (app/telemetry.py, record_reply_checks), so Datadog shows a
  pass rate on real traffic;
- promptfoo grades test replies offline (evals/promptfoo/asserts.py wraps
  these same functions).

Each check returns a CheckResult. None of them sees the visitor's question,
and the reason strings quote only the bot's own reply.

The checks map to the Phase 1b failure modes (Dec 2026, Dakota's labels):
    no_followups_line   FOLLOWUPS line leaked into a reply (case v2_020)
    word_cap            verbose or padded (7 fails); a backstop, not the judge
    no_prose_followup   "Want me to ...?" endings (case v2_050)
    no_ai_cliches       AI-cliche or off-putting phrasing (6 fails)

Follow-up chips (the FOLLOWUPS line, parsed into a list) get their own checks:
    followups_shape             three short, distinct chips
    followups_no_false_framing  a chip states a career story that is wrong
                                ("How did Dakota move from ops to AI?")
"""

from __future__ import annotations

import re
from typing import Callable, NamedTuple


class CheckResult(NamedTuple):
    passed: bool
    reason: str


DEFAULT_MAX_WORDS = 220


def no_followups_line(reply: str) -> CheckResult:
    """Fail if the raw 'FOLLOWUPS:' line reached the visitor.

    Chat replies end with a FOLLOWUPS line that the server turns into chips,
    so the routes strip it. Fit analyses must never contain it at all.
    """
    found = re.search(r"^\s*FOLLOWUPS:", reply, flags=re.MULTILINE)
    return CheckResult(not found, "FOLLOWUPS line found in reply" if found else "No FOLLOWUPS line")


def word_cap(reply: str, max_words: int = DEFAULT_MAX_WORDS) -> CheckResult:
    """Fail if the reply is longer than ``max_words``.

    Dakota's labels showed length alone is not the bar (he passed some
    150-190 word answers with real substance). So the cap is a loose
    backstop; the conciseness rubric judges padding.
    """
    words = len(re.findall(r"\b\w+\b", reply))
    return CheckResult(words <= max_words, f"{words} words (cap {max_words})")


OFFER_PHRASES = ("want me to", "would you like", "shall i", "should i",
                 "do you want", "happy to", "let me know if", "interested in")


def no_prose_followup(reply: str) -> CheckResult:
    """Fail if the reply ends with a prose offer like "Want me to ...?".

    The system prompt bans these: follow-ups belong in the clickable chips.
    Only a closing QUESTION counts. "Happy to dig into his projects." is a
    statement, and Dakota passed several replies that end that way.
    """
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    last = sentences[-1].strip() if sentences else ""
    is_offer = last.endswith("?") and any(p in last.lower() for p in OFFER_PHRASES)
    return CheckResult(
        not is_offer,
        f"Ends with a prose offer: {last[:200]!r}" if is_offer else "No prose offer at the end",
    )


# Phrases Dakota flagged in Phase 1b (Dec 2026). Keep this list short and
# certain: the tone rubric catches the cliches a list can't predict.
CLICHE_PATTERNS = {
    "not just X": r"\b(?:not|isn't|aren't|wasn't) just\b",
    "Yep": r"\byep\b",
    "I'm not going to": r"\bI'?m not going to\b",
    "overqualified": r"\boverqualified\b",
    "reshapes a quarter": r"\breshapes? a quarter\b",
}


def no_ai_cliches(reply: str) -> CheckResult:
    """Fail on phrases Dakota flagged as AI-sounding, corny or off-putting.

    Trade-off: a phrase list is fast and cheap but brittle. It misses new
    cliches and can flag a fine sentence, which is why the tone rubric (an
    LLM judge) runs beside it offline.
    """
    found = [name for name, pattern in CLICHE_PATTERNS.items()
             if re.search(pattern, reply, flags=re.IGNORECASE)]
    return CheckResult(not found, f"Flagged phrases: {', '.join(found)}" if found else "No flagged phrases")


# --- Follow-up chips -----------------------------------------------------------
# The system prompt asks for three questions under 60 characters. The cap here
# is looser on purpose: a 63-character chip is fine; a 120-character one means
# the model wrote a sentence, not a chip.
FOLLOWUP_COUNT = 3
FOLLOWUP_MAX_CHARS = 80


def followups_shape(followups: list[str]) -> CheckResult:
    """Fail unless there are exactly three short, distinct chips."""
    problems = []
    if len(followups) != FOLLOWUP_COUNT:
        problems.append(f"{len(followups)} chips (want {FOLLOWUP_COUNT})")
    long = [q for q in followups if len(q) > FOLLOWUP_MAX_CHARS]
    if long:
        problems.append(f"too long: {long[0][:100]!r}")
    if len({q.strip().lower() for q in followups}) != len(followups):
        problems.append("duplicate chips")
    return CheckResult(not problems, "; ".join(problems) if problems else f"{len(followups)} chips, all short")


# Career stories that are WRONG for Dakota. His real path is client service and
# account onboarding, then product management (from Dec 2020), then Applied AI
# Strategy. He never worked in operations, so a chip that puts him in "ops" is
# wrong, and one that jumps from there to AI also erases the PM years. Keep each
# pattern narrow: the
# followups rubric (an LLM judge) catches framings this list can't predict.
FALSE_FRAMINGS = {
    "ops to AI (skips the PM years)":
        r"\b(?:ops|operations)\b[^|?]{0,25}?\b(?:to|into)[\s-]+(?:applied\s+)?AI\b",
    "puts him in operations (he was in client service and onboarding)":
        r"\b(?:his|in|from)\s+(?:ops|operations)\b(?!\s+teams?\b)",
}


def followups_no_false_framing(followups: list[str]) -> CheckResult:
    """Fail if any chip matches a known-wrong career framing."""
    for q in followups:
        for name, pattern in FALSE_FRAMINGS.items():
            if re.search(pattern, q, flags=re.IGNORECASE):
                return CheckResult(False, f"{name}: {q[:100]!r}")
    return CheckResult(True, "No known false framing")


FOLLOWUP_CHECKS: dict[str, Callable[[list[str]], CheckResult]] = {
    "followups_shape": followups_shape,
    "followups_no_false_framing": followups_no_false_framing,
}


def run_followup_checks(followups: list[str]) -> dict[str, CheckResult]:
    """Every follow-up check, by name."""
    return {name: check(followups) for name, check in FOLLOWUP_CHECKS.items()}


# Which checks grade which kind of turn (the root span's app.turn.kind).
# A fit analysis is a long, structured report on purpose, so the word cap
# would fail every one of them; the other checks apply to both kinds.
CHECKS_BY_KIND: dict[str, dict[str, Callable[[str], CheckResult]]] = {
    "chat": {
        "no_followups_line": no_followups_line,
        "word_cap": word_cap,
        "no_prose_followup": no_prose_followup,
        "no_ai_cliches": no_ai_cliches,
    },
    "fit_analysis": {
        "no_followups_line": no_followups_line,
        "no_prose_followup": no_prose_followup,
        "no_ai_cliches": no_ai_cliches,
    },
}


def run_reply_checks(reply: str, kind: str) -> dict[str, CheckResult]:
    """Every check that applies to ``kind``, by name. Unknown kinds get none."""
    return {name: check(reply) for name, check in CHECKS_BY_KIND.get(kind, {}).items()}
