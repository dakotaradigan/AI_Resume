"""Code graders for promptfoo (fast, free, deterministic).

Each function takes the bot's reply (``output``) and promptfoo's ``context``
and returns a dict: {"pass": bool, "score": float, "reason": str}.
promptfoo picks the function named after the colon in the YAML, for example
``file://asserts.py:no_followups_line``.

These map to the Phase 1b failure modes (Dec 4, 2026, Dakota's labels):
    no_followups_line   FOLLOWUPS line leaked into a fit reply (case v2_020)
    word_cap            verbose or padded (7 fails); a backstop, not the judge
    no_prose_followup   "Want me to ...?" endings (case v2_050)   <- TODO: Dakota
    no_ai_cliches       AI-cliche or off-putting phrasing (6 fails) <- TODO: Dakota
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


def no_prose_followup(output: str, context: dict) -> dict:
    """Fail if the reply ends with a prose offer like "Want me to ...?".

    The system prompt bans these: follow-ups belong in the clickable chips.
    Example fail (case v2_050): "...Want me to point you at the kind of work
    that matches his current level?"

    TODO (Dakota): write this check, about 5-8 lines.
      1. Take the last sentence: split ``output.strip()`` on sentence ends
         (re.split(r"(?<=[.!?])\\s+", ...)) and keep the last piece.
      2. Decide which openers count as an offer. Start with a list like
         ["want me to", "would you like", "happy to", "shall i", "let me know if"].
      3. Fail if the last sentence ends with "?" and starts with (or contains)
         one of them. Lowercase before comparing.
      4. Return _result(passed, reason) with the sentence in the reason.
    Trade-off to think about: "happy to dig into..." without a "?" is a
    statement, not a question. Should it fail? Your labels passed several.
    """
    return {"pass": True, "score": 1.0, "reason": "TODO: no_prose_followup not written yet"}


def no_ai_cliches(output: str, context: dict) -> dict:
    """Fail on phrases Dakota flagged as AI-sounding, corny or off-putting.

    From the Phase 1b notes: "not just X", "he's not just", "Yep",
    "I'm not going to", "overqualified", "that's a banana bread recipe!".

    TODO (Dakota): write this check, about 6-10 lines.
      1. Build a list of regex patterns, one per phrase. Use \\b word
         boundaries so "yep" doesn't match inside another word, and
         re.IGNORECASE.
         Hint: r"\\bnot just\\b" catches "not just a chatbot".
      2. Collect every pattern that matches ``output``.
      3. Pass if none matched; otherwise fail and list the matches in reason.
    Trade-off to think about: a phrase list is fast and cheap but brittle:
    it misses new cliches and can flag a fine sentence. That's why the tone
    rubric (an LLM judge) runs beside it. Keep this list short and certain.
    """
    return {"pass": True, "score": 1.0, "reason": "TODO: no_ai_cliches not written yet"}
