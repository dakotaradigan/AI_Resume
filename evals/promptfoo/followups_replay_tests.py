"""Build promptfoo tests from the labeled follow-up file (judge validation).

Reads REPLAY_FILE (default evals/datasets/followups_labeled.jsonl, gitignored):
one row per reply, {"id", "query", "reply", "followups": [...], "label"}.
Dakota's label (or a draft label, marked in "label_source") goes in metadata
so compare_labels.py can score the judge (TPR/TNR).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "datasets" / "followups_labeled.jsonl"


def get_tests(config=None) -> list[dict]:
    path = Path(os.getenv("REPLAY_FILE", DEFAULT))
    tests = []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        tests.append({
            "description": f"{row['id']} {row['query'][:50]}",
            "vars": {"query": row["query"]},
            "metadata": {
                "case_id": row["id"],
                "category": "followups",
                "dakota_label": row.get("label", "unlabeled"),
                "dakota_note": row.get("note", ""),
            },
        })
    return tests
