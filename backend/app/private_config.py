"""Private text that the public repository must not hold.

The repository is public, so anything in it can be read by someone trying
to steer the bot. Two kinds of text are worth keeping out of it:

- The live prompts (the chat system prompt and the fit-analysis prompt).
  Reading the exact wording makes it easier to write a message that slips
  past it.
- Extra prompt-injection rules (see ``extra_injection_rules``). The rules
  in app/prompt_injection.py stay in the code as a floor that always runs;
  private rules add to them.

Where a prompt comes from, first match wins:

1. An environment variable (Railway, in production). The value is either
   the plain text or ``gz:`` followed by gzip + base64 of it, which is
   shorter and fits on one line. ``scripts/private_config.py pack`` makes
   that value.
2. A file in ``<DATA_DIR>/private/`` (gitignored): the local copy for
   development and evals.
3. The public placeholder in ``<DATA_DIR>/``. It keeps the repository
   runnable and the tests green. It is short and safe (same core rules,
   no talking points), so a deploy with a missing variable still answers
   carefully; it logs a WARNING so the gap is visible.

No prompt text is ever logged; only which of the three places it came from.
"""

from __future__ import annotations

import base64
import binascii
import gzip
import json
import logging
import os
import re
from pathlib import Path

logger = logging.getLogger(__name__)

PRIVATE_DIRNAME = "private"
GZ_PREFIX = "gz:"

SYSTEM_PROMPT_ENV = "SYSTEM_PROMPT"
JD_MATCH_PROMPT_ENV = "JD_MATCH_PROMPT"
INJECTION_RULES_ENV = "INJECTION_EXTRA_RULES"

# Rule names become span attribute values and log words: keep them plain.
_RULE_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
# The placeholders open with an HTML comment for people reading the repo;
# it is not sent to the model.
_NOTE_RE = re.compile(r"<!--.*?-->\s*", re.DOTALL)
# A private pattern longer than this is almost surely a mistake.
_MAX_PATTERN_CHARS = 2000


def decode_value(raw: str) -> str:
    """The text an environment value stands for: ``gz:`` + base64 of gzip,
    or the value itself. Raises ValueError when a ``gz:`` value is broken."""
    raw = raw.strip()
    if not raw.startswith(GZ_PREFIX):
        return raw
    try:
        return gzip.decompress(base64.b64decode(raw[len(GZ_PREFIX):], validate=True)).decode("utf-8")
    except (binascii.Error, OSError, EOFError, UnicodeDecodeError) as exc:
        raise ValueError("not valid gz:+base64 text") from exc


def encode_value(text: str) -> str:
    """The ``gz:`` form of ``text``, for pasting into an environment variable."""
    packed = gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0)
    return GZ_PREFIX + base64.b64encode(packed).decode("ascii")


def load_prompt(env_name: str, filename: str, data_dir: Path, *, environment: str = "") -> tuple[str, str]:
    """``(text, source)`` for one prompt; source is ``env``, ``private_file``
    or ``public_placeholder``. Raises RuntimeError only when even the public
    placeholder cannot be read (a broken checkout)."""
    raw = os.getenv(env_name, "")
    if raw.strip():
        try:
            text = decode_value(raw).strip()
        except ValueError:
            logger.error("%s is set but cannot be decoded; falling back", env_name)
        else:
            if text:
                logger.info("Prompt %s loaded from env", filename)
                return text, "env"
            logger.error("%s decodes to empty text; falling back", env_name)

    private_path = data_dir / PRIVATE_DIRNAME / filename
    if private_path.is_file():
        text = private_path.read_text(encoding="utf-8").strip()
        if text:
            logger.info("Prompt %s loaded from private file", filename)
            return text, "private_file"

    public_path = data_dir / filename
    try:
        text = _NOTE_RE.sub("", public_path.read_text(encoding="utf-8"), count=1).strip()
    except OSError as exc:
        raise RuntimeError(f"Unable to read prompt file: {public_path}") from exc
    level = logging.WARNING if environment == "production" else logging.INFO
    logger.log(
        level,
        "Prompt %s is the PUBLIC PLACEHOLDER: set %s to use the private prompt",
        filename,
        env_name,
    )
    return text, "public_placeholder"


def extra_injection_rules(flags: int) -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Private prompt-injection rules from INJECTION_EXTRA_RULES.

    The value is a JSON object, rule name to regex, as plain text or in the
    ``gz:`` form. A broken value, a bad name or a pattern that will not
    compile is skipped with a log line (never the pattern itself); the
    public rules keep running either way.

    Python's ``re`` has no timeout, so a private pattern must follow the
    same linear-time rules as the public ones (no nested or overlapping
    quantifiers). ``scripts/private_config.py check-rules`` times each one on
    hostile input before it goes to Railway.
    """
    raw = os.getenv(INJECTION_RULES_ENV, "")
    if not raw.strip():
        return ()
    try:
        data = json.loads(decode_value(raw))
    except (ValueError, json.JSONDecodeError):
        logger.error("%s is not valid JSON; using the public rules only", INJECTION_RULES_ENV)
        return ()
    if not isinstance(data, dict):
        logger.error("%s must be a JSON object of name: pattern", INJECTION_RULES_ENV)
        return ()

    rules: list[tuple[str, re.Pattern[str]]] = []
    for name, pattern in data.items():
        if not (isinstance(name, str) and _RULE_NAME_RE.match(name)):
            logger.error("%s: skipped a rule with a bad name", INJECTION_RULES_ENV)
            continue
        if not isinstance(pattern, str) or not pattern or len(pattern) > _MAX_PATTERN_CHARS:
            logger.error("%s: skipped rule %s (empty or too long)", INJECTION_RULES_ENV, name)
            continue
        try:
            rules.append((name, re.compile(pattern, flags)))
        except re.error:
            logger.error("%s: skipped rule %s (does not compile)", INJECTION_RULES_ENV, name)
    if rules:
        logger.info("Loaded %d private injection rule(s)", len(rules))
    return tuple(rules)
