"""Score each promptfoo check against Dakota's labels (judge validation).

Usage:
    npx promptfoo@latest eval -c evals/promptfoo/promptfooconfig.yaml -o run.json
    python evals/promptfoo/compare_labels.py run.json

For every check (code check or LLM judge) it prints:
    TPR  of the replies Dakota FAILED, the share this check also failed
    TNR  of the replies Dakota PASSED, the share this check also passed
A judge is trusted when both are high (we aim for 0.8+). A check only
targets one failure mode, so a low TPR with a high TNR is normal for a
narrow check: it catches its own failures and leaves the rest to others.

Grades that could not run (API or connection errors, "UNKNOWN:" verdicts)
are counted separately, not as fails.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict

SKIP_MARKERS = ("api call error", "connection error", "unknown:", "error:", "skipped:")


def check_name(component: dict) -> str:
    assertion = component.get("assertion") or {}
    if assertion.get("metric"):
        return assertion["metric"]
    value = str(assertion.get("value", ""))
    return value.split(":")[-1] if value.startswith("file://") else assertion.get("type", "?")


def load_rows(path: str) -> list[dict]:
    data = json.load(open(path))
    results = data.get("results", data)
    return results.get("results", results) if isinstance(results, dict) else results


def score(rows: list[dict]) -> dict:
    stats = defaultdict(lambda: {"tp": 0, "fn": 0, "tn": 0, "fp": 0, "skipped": 0})
    for row in rows:
        label = (row.get("testCase", {}).get("metadata") or {}).get("dakota_label")
        if label not in ("pass", "fail") or row.get("error") and not row.get("gradingResult"):
            continue
        for comp in (row.get("gradingResult") or {}).get("componentResults", []):
            s = stats[check_name(comp)]
            if str(comp.get("reason", "")).lower().startswith(SKIP_MARKERS):
                s["skipped"] += 1
                continue
            check_fail = not comp.get("pass")
            if label == "fail":
                s["tp" if check_fail else "fn"] += 1
            else:
                s["fp" if check_fail else "tn"] += 1
    return stats


def main(path: str) -> None:
    stats = score(load_rows(path))
    print(f"{'check':<20}{'TPR':>6}{'TNR':>6}   caught/fails  passed/passes  skipped")
    for name, s in sorted(stats.items()):
        fails, passes = s["tp"] + s["fn"], s["tn"] + s["fp"]
        tpr = f"{s['tp'] / fails:.2f}" if fails else "  -"
        tnr = f"{s['tn'] / passes:.2f}" if passes else "  -"
        print(f"{name:<20}{tpr:>6}{tnr:>6}   {s['tp']:>3}/{fails:<9}{s['tn']:>4}/{passes:<10}{s['skipped']}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
