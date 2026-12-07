"""Mask personal data in visitor text before it is saved to disk.

Real chats can hold a visitor's email, phone number or IP address. Datadog
keeps the original behind a login. Anything this repo's scripts write to a
local file gets these values masked first, so a file that is shared or
committed by mistake does not leak them.

Dakota's own public contact email is kept: it is already on the site.
"""

from __future__ import annotations

import re

PUBLIC_EMAILS = {"dakotaradigan@gmail.com"}

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Keys first, so their digits are not caught by the phone or number rules.
_API_KEY = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,})")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
# 10+ digit phone numbers with common separators: 425-555-0100, (425) 555 0100, +1 425.555.0100
_PHONE = re.compile(r"(?<!\w)(?:\+?\d{1,2}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\w)")
# Long digit runs (card or account numbers).
_LONG_NUMBER = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")


def _mask_email(match: re.Match) -> str:
    return match.group(0) if match.group(0).lower() in PUBLIC_EMAILS else "[EMAIL]"


def redact_pii(text: str | None) -> str:
    """Return text with emails, phones, IPs, keys and long numbers masked."""
    if not text:
        return text or ""
    text = _API_KEY.sub("[API_KEY]", text)
    text = _EMAIL.sub(_mask_email, text)
    text = _IPV4.sub("[IP]", text)
    text = _LONG_NUMBER.sub("[NUMBER]", text)
    text = _PHONE.sub("[PHONE]", text)
    return text
