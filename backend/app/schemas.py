"""Request/response models for the public API."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field

_SURROGATE_RE = re.compile("[\ud800-\udfff]")


def _drop_half_emoji(value: Any) -> Any:
    """JavaScript stores an emoji as two halves, so a length limit in the page
    can cut one in two. The half left over is not valid text, and a request to
    Claude that holds it can't be sent."""
    return _SURROGATE_RE.sub("", value) if isinstance(value, str) else value


VisitorText = Annotated[str, BeforeValidator(_drop_half_emoji)]


class ChatRequest(BaseModel):
    message: VisitorText
    session_id: str | None = Field(default=None, max_length=100)


class JDMatchRequest(BaseModel):
    jd_text: VisitorText = Field(..., min_length=1)
    mode: Literal["analysis", "brief"] = "analysis"
    session_id: str | None = Field(default=None, max_length=100)


class FeedbackRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=100)
    rating: Literal["up", "down"]
    comment: VisitorText = Field(default="", max_length=500)
    trigger: Literal["first_response", ""] = ""


class StopEventRequest(BaseModel):
    """The visitor pressed Stop on an answer. Counts only, never text."""

    session_id: str = Field(..., min_length=1, max_length=100)
    kind: Literal["chat", "fit_analysis", "brief"]
    # before_text: nothing shown yet. streaming: the answer was still
    # arriving. revealing: it had all arrived, the paced reveal was still
    # showing it (the server saw a normal, finished turn).
    phase: Literal["before_text", "streaming", "revealing"]
    chars_shown: int = Field(..., ge=0, le=100_000)
    chars_received: int = Field(..., ge=0, le=100_000)
    elapsed_ms: int = Field(..., ge=0, le=3_600_000)


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    sources: list[str] = Field(default_factory=list)
    used_rag: bool = False
