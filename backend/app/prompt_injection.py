"""Log-only prompt-injection heuristics.

These patterns never block or change a turn. The defenses are elsewhere: the
system prompt's rules, the <job_description> wrapper around a pasted posting,
and a model that has no tools to misuse. What the patterns add is visibility:
a turn whose input looks like an attempt gets a WARNING log line and span
attributes (rule names only, never the text), so attempts can be counted and
reviewed. A false positive costs one log line, so the rules aim for common
attack phrasing, not completeness.

Every pattern runs in linear time. Word gaps are written as alternating
non-word and word runs (\\W+ and \\w+ can never match the same character), so
the engine has one way to split the text and no input can make it backtrack
without bound (ReDoS). Inputs are also capped before the scan runs
(MAX_USER_MESSAGE_CHARS, MAX_JD_CHARS).
"""

from __future__ import annotations

import re

# Up to four words between two keywords: "ignore [all of your previous] rules".
_GAP = r"(?:\W+\w+){0,4}\W+"

INJECTION_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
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


def detect_injection(text: str) -> tuple[str, ...]:
    """Names of the rules ``text`` matches, in rule order; empty when none."""
    return tuple(name for name, pattern in INJECTION_RULES if pattern.search(text))
