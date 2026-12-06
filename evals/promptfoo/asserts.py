"""Code graders for promptfoo (fast, free, deterministic).

Each function takes the bot's reply (``output``) and promptfoo's ``context``
and returns a dict: {"pass": bool, "score": float, "reason": str}.
promptfoo picks the function named after the colon in the YAML, for example
``file://asserts.py:no_followups_line``.

These map to the Phase 1b failure modes (Dec 4, 2026, Dakota's labels):
    no_followups_line   FOLLOWUPS line leaked into a fit reply (case v2_020)
    word_cap            verbose or padded (7 fails); a backstop, not the judge
    no_prose_followup   "Want me to ...?" endings (case v2_050)
    no_ai_cliches       AI-cliche or off-putting phrasing (6 fails)
"""

from __future__ import annotations

import re


def _result(passed: bool, reason: str) -> dict:
    return {"pass": passed, "score": 1.0 if passed else 0.0, "reason": reason}


def no_followups_line(output: str, context: dict) -> dict:
    """Fail if the raw 'FOLLOWUPS:' line reached the visitor.

    Chat replies end with a FOLLOWUPS line that the server turns into chips,
    so /api/chat strips it. Fit analyses must never contain it at all.
    """
    found = re.search(r"^\s*FOLLOWUPS:", output, flags=re.MULTILINE)
    return _result(not found, "FOLLOWUPS line found in reply" if found else "No FOLLOWUPS line")


def word_cap(output: str, context: dict) -> dict:
    """Fail if the reply is longer than the cap set in the test's config.

    Dakota's labels showed length alone is not the bar (he passed some
    150-190 word answers with real substance). So the caps here are loose
    backstops; the conciseness rubric judges padding.
    """
    cap = int(context.get("config", {}).get("max_words", 200))
    words = len(re.findall(r"\b\w+\b", output))
    return _result(words <= cap, f"{words} words (cap {cap})")


OFFER_PHRASES = ("want me to", "would you like", "shall i", "should i",
                 "do you want", "happy to", "let me know if", "interested in")


def no_prose_followup(output: str, context: dict) -> dict:
    """Fail if the reply ends with a prose offer like "Want me to ...?".

    The system prompt bans these: follow-ups belong in the clickable chips.
    Example fail (case v2_050): "...Want me to point you at the kind of work
    that matches his current level?"

    Only a closing QUESTION counts. "Happy to dig into his projects." is a
    statement, and Dakota passed several replies that end that way.
    """
    sentences = re.split(r"(?<=[.!?])\s+", output.strip())
    last = sentences[-1].strip() if sentences else ""
    is_offer = last.endswith("?") and any(p in last.lower() for p in OFFER_PHRASES)
    return _result(not is_offer, f"Ends with a prose offer: {last!r}" if is_offer else "No prose offer at the end")


# Phrases Dakota flagged in Phase 1b (Dec 2026). Keep this list short and
# certain: the tone rubric catches the cliches a list can't predict.
CLICHE_PATTERNS = {
    "not just X": r"\b(?:not|isn't|aren't|wasn't) just\b",
    "Yep": r"\byep\b",
    "I'm not going to": r"\bI'?m not going to\b",
    "overqualified": r"\boverqualified\b",
    "reshapes a quarter": r"\breshapes? a quarter\b",
}


def no_ai_cliches(output: str, context: dict) -> dict:
    """Fail on phrases Dakota flagged as AI-sounding, corny or off-putting.

    Trade-off: a phrase list is fast and cheap but brittle. It misses new
    cliches and can flag a fine sentence, which is why the tone rubric (an
    LLM judge) runs beside it.
    """
    found = [name for name, pattern in CLICHE_PATTERNS.items()
             if re.search(pattern, output, flags=re.IGNORECASE)]
    return _result(not found, f"Flagged phrases: {', '.join(found)}" if found else "No flagged phrases")
