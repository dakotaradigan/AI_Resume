"""Send a weekly run's scores to Datadog as metrics, for a trend over time.

Usage:
    DD_API_KEY=... python evals/promptfoo/send_metrics.py run.json

Sends numbers only (no replies, no case text):
    resume_assistant.evals.case_pass_rate        share of cases passing every check
    resume_assistant.evals.cases_graded          cases that ran
    resume_assistant.evals.check_pass_rate       per check, tagged check:<name>
All tagged suite:weekly. Skips quietly when DD_API_KEY is not set.
DD_SITE defaults to datadoghq.com (US1), the same site the app uses.
"""

from __future__ import annotations

import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_labels import SKIP_MARKERS, check_name, load_rows  # noqa: E402


def scores(rows: list[dict]) -> tuple[float, int, dict[str, float]]:
    graded = passed = 0
    per = defaultdict(lambda: [0, 0])  # name -> [pass, total]
    for row in rows:
        comps = (row.get("gradingResult") or {}).get("componentResults") or []
        if not comps:
            continue
        graded += 1
        all_ok = True
        for c in comps:
            if str(c.get("reason", "")).lower().startswith(SKIP_MARKERS):
                continue
            name = check_name(c)
            per[name][1] += 1
            if c.get("pass"):
                per[name][0] += 1
            else:
                all_ok = False
        passed += all_ok
    rate = passed / graded if graded else 0.0
    return rate, graded, {k: p / t for k, (p, t) in per.items() if t}


def series(rate: float, graded: int, per: dict[str, float], ts: int) -> list[dict]:
    tags = ["suite:weekly", "service:resume-assistant"]

    def point(metric: str, value: float, extra: list[str] | None = None) -> dict:
        return {"metric": metric, "type": 3, "points": [{"timestamp": ts, "value": value}],
                "tags": tags + (extra or [])}

    out = [point("resume_assistant.evals.case_pass_rate", rate),
           point("resume_assistant.evals.cases_graded", graded)]
    out += [point("resume_assistant.evals.check_pass_rate", v, [f"check:{k}"])
            for k, v in sorted(per.items())]
    return out


def main(path: str) -> int:
    key = os.getenv("DD_API_KEY")
    if not key:
        print("DD_API_KEY not set; skipping Datadog metrics.")
        return 0
    site = os.getenv("DD_SITE", "datadoghq.com")
    rate, graded, per = scores(load_rows(path))
    body = {"series": series(rate, graded, per, int(time.time()))}
    r = requests.post(f"https://api.{site}/api/v2/series", json=body,
                      headers={"DD-API-KEY": key}, timeout=30)
    print(f"Datadog metrics: HTTP {r.status_code}, case pass rate {rate:.0%} on {graded} cases.")
    return 0 if r.ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
