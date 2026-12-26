"""Public resume data: JSON payload, llms.txt digest, PDF download.
Also security.txt, whose contact is the resume's own email address."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse

from app.constants import SITE_URL
from app.content import load_resume_json_public, render_llms_text
from app.dependencies import app_settings, rag_pipeline
from app.identity import get_client_ip
from app.resume_pdf import render_resume_pdf
from app.session_store import get_session_store

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/api/resume")
async def get_resume(request: Request) -> dict:
    """
    Public resume data used to render the sections below the chatbot UI.
    The page asks for it as it opens, so this is also where the search gets
    ready for the visitor's first question.
    """
    pipeline = rag_pipeline(request)
    if pipeline is not None:
        # On a thread, and not awaited: the page never waits for OpenAI.
        asyncio.get_running_loop().run_in_executor(None, pipeline.warm_up)
    try:
        return load_resume_json_public()
    except RuntimeError as exc:
        logger.exception("Failed to load resume JSON for frontend")
        raise HTTPException(
            status_code=500, detail="Unable to load resume data."
        ) from exc


@router.get("/llms.txt")
async def llms_txt() -> PlainTextResponse:
    """Machine-readable resume digest (llms.txt convention), rendered
    live from resume.json so it can never drift."""
    try:
        return PlainTextResponse(render_llms_text(), media_type="text/plain; charset=utf-8")
    except RuntimeError as exc:
        logger.exception("Failed to render llms.txt")
        raise HTTPException(status_code=500, detail="Unable to render llms.txt") from exc


@router.get("/.well-known/security.txt")
async def security_txt() -> PlainTextResponse:
    """Where to report a security problem (RFC 9116). The standard requires an
    expiry date under a year away; a computed one never needs a yearly edit."""
    try:
        email = load_resume_json_public()["personal"]["email"]
    except (RuntimeError, KeyError) as exc:
        logger.exception("Failed to render security.txt")
        raise HTTPException(status_code=500, detail="Unable to render security.txt") from exc
    expires = datetime.now(timezone.utc) + timedelta(days=180)
    return PlainTextResponse(
        f"Contact: mailto:{email}\n"
        f"Expires: {expires:%Y-%m-%dT%H:%M:%SZ}\n"
        "Preferred-Languages: en\n"
        f"Canonical: {SITE_URL}/.well-known/security.txt\n"
    )


@router.get("/api/resume.pdf")
async def resume_pdf(request: Request) -> Response:
    """The resume as a PDF, open to everyone and rendered live from
    resume.json. It holds the same public payload as /api/resume."""
    settings = app_settings(request)

    # Per IP. Loose, because an office can share one address and the PDF is
    # rendered once, then cached.
    if not await get_session_store().check_rate_limit(
        f"pdf:{get_client_ip(request, settings)}", max_requests=30, window=600.0
    ):
        raise HTTPException(
            status_code=429,
            detail="Too many download attempts. Please wait a few minutes.",
        )

    try:
        pdf_bytes = await asyncio.to_thread(render_resume_pdf)
    except Exception as exc:
        logger.exception("Failed to render resume PDF")
        raise HTTPException(status_code=500, detail="Unable to render the PDF right now.") from exc
    logger.info("Resume PDF downloaded")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="Dakota-Radigan-Resume.pdf"',
            "Cache-Control": "no-store",
        },
    )
