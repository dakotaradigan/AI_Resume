"""The fit graph page behind each shared link, and the data it draws."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse

from app.content import load_resume_json_public
from app.fit_graph import graph_view
from app.session_store import get_session_store

logger = logging.getLogger(__name__)

router = APIRouter()

FRONTEND_DIR = Path(__file__).resolve().parents[3] / "frontend"
SAMPLE_ID = "sample"
GRAPH_GONE_MESSAGE = "This fit graph is no longer here. A link lasts 30 days."
_GRAPH_ID_RE = re.compile(r"[A-Za-z0-9_-]{6,24}")
# A graph holds text a visitor pasted, so search engines stay out of it.
NOINDEX = {"X-Robots-Tag": "noindex"}


@router.get("/fit/{graph_id}")
async def fit_graph_page(graph_id: str) -> FileResponse:
    """One static page for every link; it loads its own data."""
    return FileResponse(FRONTEND_DIR / "fit.html", headers=NOINDEX)


@router.get("/api/fit/{graph_id}")
async def fit_graph_data(graph_id: str, response: Response) -> dict:
    """The saved scores joined with today's resume. ``sample`` is the invented
    role from the home page, saved by scripts/build_sample_fitmap.py."""
    response.headers.update(NOINDEX)
    record = None
    if graph_id == SAMPLE_ID:
        sample = json.loads((FRONTEND_DIR / "sample-fitmap.json").read_text(encoding="utf-8"))
        record = sample.get("graph")
    elif _GRAPH_ID_RE.fullmatch(graph_id):
        record = await get_session_store().get_fit_graph(graph_id)
    if record is None:
        raise HTTPException(status_code=404, detail=GRAPH_GONE_MESSAGE, headers=NOINDEX)
    return {**graph_view(record, load_resume_json_public()), "sample": graph_id == SAMPLE_ID}
