"""promptfoo provider that REPLAYS saved replies instead of calling the site.

Use it to validate the checks and judges: it grades the exact replies Dakota
labeled, so a disagreement is the judge's fault, not a new reply's. It also
spends none of the live site's daily model-call budget.

Environment:
    REPLAY_FILE  JSONL with {"id": "v2_001", "reply": "..."} per line, plus an
                 optional "followups": [...] list (the chips shown with it).
                 Default: evals/datasets/phase1b_labeled_replies.jsonl
                 (datasets/ is gitignored).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "datasets" / "phase1b_labeled_replies.jsonl"
_replies: dict[str, dict] | None = None


def _load() -> dict[str, dict]:
    global _replies
    if _replies is None:
        path = Path(os.getenv("REPLAY_FILE", DEFAULT))
        _replies = {}
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                _replies[row["id"]] = row
    return _replies


def call_api(prompt: str, options: dict, context: dict) -> dict:
    case_id = (context.get("test", {}).get("metadata") or {}).get("case_id")
    row = _load().get(case_id)
    if row is None:
        return {"error": f"No saved reply for {case_id}"}
    response = {"output": row["reply"]}
    if "followups" in row:
        response["metadata"] = {"followups": row["followups"]}
    return response
