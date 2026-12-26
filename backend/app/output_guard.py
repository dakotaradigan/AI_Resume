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
mailto to the resume address). A dropped link keeps its visible text.
Invisible characters are removed too, so the reply cannot carry hidden
instructions into the caller's model.

Markdown has more ways to write a link than patterns can list (nested
brackets, escapes, HTML tags). So the allowed links are set aside first, and
whatever could still open a link, an image or a tag in the rest gets a space
that breaks it.

Every pattern here must stay fast on hostile input, because it runs on the
event loop: a slow one stops the site for everyone. So two repeats that can
match the same character never stand side by side, unless the second one
always succeeds. A test times each pattern on text built to make it backtrack.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from app.prompt_injection import strip_invisible_text

# Hosts whose links may pass through, compared after lower-casing.
ALLOWED_HOSTS = frozenset({"dakotaradigan.ai", "www.dakotaradigan.ai", "dakotaradigan.github.io"})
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
    r"<[\s/]*(?:img|image|svg|iframe|object|embed|video|audio|source|picture|script|link|meta)\b[^>]{0,2000}>?",
    re.IGNORECASE,
)
# [text](url "title")
_MD_LINK_RE = re.compile(r"\[([^\[\]\n]{0,1000})\]\(\s*([^)\s]{1,2000})(?:\s[^)\n]{0,500})?\)")
# Reference definitions: "[ref]: url" on a line of its own.
_MD_REFDEF_RE = re.compile(r"^[ \t]{0,3}\[([^\]\n]{1,200})\]:[ \t]*(\S+)[^\n]*$", re.MULTILINE)
# Bare URLs and autolinks. "www." without a scheme counts: many renderers
# link it.
_BARE_URL_RE = re.compile(r"<?(?:https?://|www\.)[^\s<>()\[\]\"']{1,2000}>?", re.IGNORECASE)
_TRAILING_PUNCT = ".,;:!?"
# What is left that could start a tag or an autolink ("<a", "</", "<!"), or
# join a bracketed text to an address ("](" and "]:").
_TAG_START_RE = re.compile(r"<(?=[A-Za-z/!?])")
_LINK_JOIN_RE = re.compile(r"\](?=[(:])")
# Characters that no address of Dakota's needs, and that can end a Markdown
# link or start something else in some renderer.
_UNSAFE_URL_RE = re.compile(r"""[\\<>"'`{}|^\x00-\x20]""")
_KEPT_RE = re.compile(r"\x00(\d+)\x00")


def _is_allowed(url: str, allowed_emails: frozenset[str]) -> bool:
    url = url.strip().strip("<>")
    if _UNSAFE_URL_RE.search(url):
        return False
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
    # A client resolves "/dakotaradigan/../someone" to someone else's page.
    if ".." in path or "%2e" in path.lower():
        return False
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
    kept: list[str] = []

    def _keep(part: str) -> str:
        """Set an allowed link aside, out of reach of the steps after it."""
        kept.append(part)
        return f"\x00{len(kept) - 1}\x00"

    out = strip_invisible_text(text).replace("\x00", "")
    out = _MD_IMAGE_RE.sub("", out)
    out = _HTML_EMBED_RE.sub("", out)

    def _link(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        if not _is_allowed(url, emails):
            return label
        return _keep(f"[{_TAG_START_RE.sub('< ', label)}]({url})")

    def _definition(match: re.Match[str]) -> str:
        label, url = match.group(1), match.group(2)
        if not _is_allowed(url, emails):
            return ""
        return _keep(f"[{_TAG_START_RE.sub('< ', label)}]: {url}")

    out = _MD_LINK_RE.sub(_link, out)
    out = _MD_REFDEF_RE.sub(_definition, out)

    def _bare(match: re.Match[str]) -> str:
        url = match.group(0)
        trail = ""
        while url and url[-1] in _TRAILING_PUNCT:
            trail = url[-1] + trail
            url = url[:-1]
        return _keep(url) + trail if _is_allowed(url, emails) else LINK_REMOVED + trail

    out = _BARE_URL_RE.sub(_bare, out)
    out = _LINK_JOIN_RE.sub("] ", _TAG_START_RE.sub("< ", out))
    return _KEPT_RE.sub(lambda match: kept[int(match.group(1))], out)
