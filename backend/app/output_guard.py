"""Clean model text before it leaves through the MCP tools.

The web page cannot be harmed by a reply's markup: its renderer escapes all
HTML, draws no images, and turns no text into links. An MCP reply is
different. It lands in another app (Claude, an IDE, a recruiter's agent)
that may render Markdown, fetch images on its own, and read the text as
part of its own context. If an attacker ever steered the model, through a
crafted question or a poisoned job description, two outputs could hurt the
caller or embarrass Dakota there:

- A Markdown image. A client that fetches it automatically sends a request
  to an attacker's server with no click, and the URL can carry data from
  the conversation (the classic "markdown image exfiltration"). It can also
  show a picture Dakota never chose.
- A link to an unknown site, presented as coming from Dakota's assistant.

So every image is dropped and every link or bare URL is kept only when it
points somewhere Dakota owns (ALLOWED_HOSTS, his LinkedIn profile, or a
mailto to the résumé address). A dropped link keeps its visible text.
Invisible characters are removed too, so the reply cannot carry hidden
instructions into the caller's model.

Every pattern here is linear-time: each repeat is a single negated class
with a bound, so no input can make the engine backtrack without limit.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from app.prompt_injection import strip_invisible_text

# Hosts whose links may pass through, compared after lower-casing.
ALLOWED_HOSTS = frozenset({"dakotaradigan.io", "www.dakotaradigan.io"})
# Path prefixes allowed on hosts Dakota does not own.
ALLOWED_PREFIXES = (
    ("linkedin.com", "/in/dakota-radigan"),
    ("www.linkedin.com", "/in/dakota-radigan"),
    ("github.com", "/dakotaradigan"),
)

LINK_REMOVED = "[link removed]"

# ![alt](url "title") and the reference form ![alt][ref].
_MD_IMAGE_RE = re.compile(r"!\[[^\]\n]{0,1000}\](?:\([^)\n]{0,2000}\)|\[[^\]\n]{0,200}\])")
# Any HTML tag that can load or embed something.
_HTML_EMBED_RE = re.compile(
    r"<\s*/?\s*(?:img|image|svg|iframe|object|embed|video|audio|source|picture|script|link|meta)\b[^>]{0,2000}>?",
    re.IGNORECASE,
)
# [text](url "title")
_MD_LINK_RE = re.compile(r"\[([^\]\n]{0,1000})\]\(\s*([^)\s]{1,2000})(?:\s+[^)\n]{0,500})?\)")
# Reference definitions: "[ref]: url" on a line of its own.
_MD_REFDEF_RE = re.compile(r"^[ \t]{0,3}\[[^\]\n]{1,200}\]:[ \t]*(\S{1,2000})[^\n]{0,500}$", re.MULTILINE)
# Bare URLs and autolinks. "www." without a scheme counts: many renderers
# link it.
_BARE_URL_RE = re.compile(r"<?(?:https?://|www\.)[^\s<>()\[\]\"']{1,2000}>?", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?"


def _is_allowed(url: str, allowed_emails: frozenset[str]) -> bool:
    url = url.strip().strip("<>")
    if url.lower().startswith("mailto:"):
        address = url[7:].split("?", 1)[0].strip().lower()
        return address in allowed_emails
    if url.lower().startswith("www."):
        url = "https://" + url
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme.lower() not in {"http", "https"} or parts.username or parts.password:
        return False
    host = (parts.hostname or "").lower()
    if host in ALLOWED_HOSTS:
        return True
    path = parts.path or "/"
    return any(
        host == allowed_host and (path == prefix or path.startswith(prefix + "/"))
        for allowed_host, prefix in ALLOWED_PREFIXES
    )


def sanitize_reply(text: str, allowed_emails: frozenset[str] = frozenset()) -> str:
    """``text`` without images, embeds, hidden characters, or links to
    places outside the allowlist (module docstring)."""
    if not text:
        return text
    emails = frozenset(e.lower() for e in allowed_emails)
    out = strip_invisible_text(text)
    out = _MD_IMAGE_RE.sub("", out)
    out = _HTML_EMBED_RE.sub("", out)

    def _link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        return match.group(0) if _is_allowed(url, emails) else label

    out = _MD_LINK_RE.sub(_link, out)
    out = _MD_REFDEF_RE.sub(
        lambda m: m.group(0) if _is_allowed(m.group(1), emails) else "", out
    )

    def _bare(match: re.Match[str]) -> str:
        url = match.group(0)
        trail = ""
        while url and url[-1] in _TRAILING_PUNCT:
            trail = url[-1] + trail
            url = url[:-1]
        return match.group(0) if _is_allowed(url, emails) else LINK_REMOVED + trail

    return _BARE_URL_RE.sub(_bare, out)
