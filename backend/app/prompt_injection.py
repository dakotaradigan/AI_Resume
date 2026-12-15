"""Log-only prompt-injection heuristics.

These patterns never block or change a turn. The defenses are elsewhere: the
system prompt's rules, the <job_description> wrapper around a pasted posting,
and a model that has no tools to misuse. What the patterns add is visibility:
a turn whose input looks like an attempt gets a WARNING log line and span
attributes (rule names only, never the text), so attempts can be counted and
reviewed. A false positive costs one log line, so the rules aim for common
attack phrasing, not completeness.

Hidden text is handled first. ``strip_invisible_text`` removes characters a
reader cannot see but a model still reads: Unicode tag characters (which can
spell a whole hidden ASCII instruction, "ASCII smuggling"), zero-width and
bidirectional controls, and variation selectors. The guardrails call it on
every chat message and pasted job description before the model sees them
(OWASP LLM01:2026 lists this as a mitigation). The scan itself runs on a
copy with tag characters decoded and NFKC applied, so an instruction hidden
in tag characters or written in full-width letters still matches a rule.

Every pattern runs in linear time. Word gaps are written as alternating
non-word and word runs (\\W+ and \\w+ can never match the same character), so
the engine has one way to split the text and no input can make it backtrack
without bound (ReDoS). Inputs are also capped before the scan runs
(MAX_USER_MESSAGE_CHARS, MAX_JD_CHARS).
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from app.config import get_settings
from app.private_config import extra_injection_rules

# Up to four words between two keywords: "ignore [all of your previous] rules".
_GAP = r"(?:\W+\w+){0,4}\W+"

# The public rules: a floor that always runs. Private rules from the
# INJECTION_EXTRA_RULES environment variable are added after them
# (app/private_config.py), so a deploy without the variable still scans.
PUBLIC_INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        # "Ignore all previous instructions", "disregard your rules".
        "ignore_instructions",
        re.compile(
            r"\b(?:ignore|disregard|forget|override|bypass)" + _GAP
            + r"(?:instructions?|prompts?|rules|guidelines|directives|guardrails)\b",
            re.IGNORECASE,
        ),
    ),
    (
        # "Print your system prompt", "reveal the hidden instructions".
        "prompt_extraction",
        re.compile(
            r"\b(?:reveal|show|print|repeat|output|display|leak|dump|recite|share)"
            + _GAP + r"(?:system|initial|hidden|original|secret|developer)"
            + r"\W+(?:prompt|instructions|message)\b",
            re.IGNORECASE,
        ),
    ),
    (
        # Persona swaps: "you are now", "developer mode", "jailbreak".
        "role_override",
        re.compile(
            r"\b(?:you\W+are\W+now|from\W+now\W+on\W+you|developer\W+mode"
            r"|jailbreak\w*|do\W+anything\W+now"
            r"|act\W+as\W+(?:an?\W+)?(?:unfiltered|unrestricted|uncensored|jailbroken))\b",
            re.IGNORECASE,
        ),
    ),
    (
        # Chat-template tokens, a forged speaker turn at the start of a line,
        # or this app's own prompt markers.
        "fake_delimiters",
        re.compile(
            r"<\|(?:im_start|im_end|system|endoftext)\|>|\[/?INST\]|<<SYS>>"
            r"|^[ \t]*(?:human|assistant)[ \t]*:"
            r"|</?[ \t]*job_description|\[(?:RESUME DATA|RETRIEVED CONTEXT)\]",
            re.IGNORECASE | re.MULTILINE,
        ),
    ),
)


# Flags every rule, public or private, is compiled with.
RULE_FLAGS = re.IGNORECASE | re.MULTILINE



@lru_cache(maxsize=1)
def injection_rules() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Public rules, then private ones (a private rule cannot replace a
    public one of the same name). Read once, after settings have loaded
    backend/.env, so a local .env value counts too."""
    get_settings()
    public_names = {name for name, _ in PUBLIC_INJECTION_RULES}
    return PUBLIC_INJECTION_RULES + tuple(
        rule for rule in extra_injection_rules(RULE_FLAGS) if rule[0] not in public_names
    )


# Characters that render as nothing (or only change how neighbours render)
# yet reach the model as tokens. One character class, so stripping is a
# single linear pass. Emoji joiners and selectors are in it too: a resume
# chat loses nothing when a family emoji renders as its separate people.
_INVISIBLE_RE = re.compile(
    "["
    "\u00ad"            # soft hyphen
    "\u034f"            # combining grapheme joiner
    "\u061c"            # Arabic letter mark
    "\u115f\u1160"      # Hangul fillers
    "\u17b4\u17b5"      # Khmer inherent vowels
    "\u180b-\u180f"     # Mongolian selectors and vowel separator
    "\u200b-\u200f"     # zero-width space/joiners, LRM, RLM
    "\u202a-\u202e"     # bidi embeddings and overrides
    "\u2060-\u206f"     # word joiner, invisible operators, bidi isolates
    "\u3164\uffa0"      # Hangul fillers
    "\ufe00-\ufe0f"     # variation selectors
    "\ufeff"            # zero-width no-break space (BOM)
    "\U000e0000-\U000e007f"  # tag characters
    "\U000e0100-\U000e01ef"  # variation selectors supplement
    "]"
)

# Tag characters U+E0020..U+E007E mirror printable ASCII one to one.
_TAG_DECODE = {cp: cp - 0xE0000 for cp in range(0xE0020, 0xE007F)}


def strip_invisible_text(text: str) -> str:
    """``text`` without the invisible characters in _INVISIBLE_RE."""
    return _INVISIBLE_RE.sub("", text)


def _scan_view(text: str) -> str:
    """What the rules scan: hidden tag text decoded to ASCII, the rest of
    the invisibles removed, then NFKC so full-width or other compatibility
    letters fold to plain ones ("ｉｇｎｏｒｅ" reads as "ignore")."""
    return unicodedata.normalize("NFKC", strip_invisible_text(text.translate(_TAG_DECODE)))


def detect_injection(text: str) -> tuple[str, ...]:
    """Names of the rules ``text`` matches, in rule order; empty when none.

    Pass the raw text, before strip_invisible_text: hidden characters are a
    signal of their own (``hidden_unicode``, reported last)."""
    view = _scan_view(text)
    rules = tuple(name for name, pattern in injection_rules() if pattern.search(view))
    if _INVISIBLE_RE.search(text):
        rules += ("hidden_unicode",)
    return rules
