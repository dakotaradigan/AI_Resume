"""Turn a promptfoo results file into a metrics-only Markdown summary.

Usage:
    python evals/promptfoo/summarize_run.py run.json [title] >> "$GITHUB_STEP_SUMMARY"

The weekly GitHub Action uses this. The repo is public, so the summary holds
counts, case ids and check names only. It never prints a reply, a judge's
reason (judges quote the reply) or the questions' answers.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_labels import SKIP_MARKERS, check_name, load_rows  # noqa: E402


def _short_error(error: object) -> str:
    """First line of a provider error, cut short. Provider errors come from
    the HTTP client or the unlock step (status codes, URLs), never from a
    reply, so they are safe to show."""
    text = str(error or "unknown error").strip().splitlines()[0]
    return text[:160] + ("..." if len(text) > 160 else "")


def summarize(path: str, title: str = "Weekly promptfoo eval") -> str:
    rows = load_rows(path)
    checks = defaultdict(lambda: {"pass": 0, "fail": 0, "skipped": 0})
    categories = defaultdict(lambda: {"pass": 0, "total": 0})
    failed_cases: list[tuple[str, list[str]]] = []
    errored: list[str] = []
    error_reasons: dict[str, int] = defaultdict(int)

    for row in rows:
        meta = row.get("testCase", {}).get("metadata") or {}
        case_id = meta.get("case_id", "?")
        grading = row.get("gradingResult") or {}
        if row.get("error") and not grading.get("componentResults"):
            errored.append(case_id)
            error_reasons[_short_error(row.get("error"))] += 1
            continue
        failed_checks = []
        for comp in grading.get("componentResults", []):
            name = check_name(comp)
            if str(comp.get("reason", "")).lower().startswith(SKIP_MARKERS):
                checks[name]["skipped"] += 1
            elif comp.get("pass"):
                checks[name]["pass"] += 1
            else:
                checks[name]["fail"] += 1
                failed_checks.append(name)
        cat = categories[meta.get("category", "other")]
        cat["total"] += 1
        if not failed_checks:
            cat["pass"] += 1
        else:
            failed_cases.append((case_id, failed_checks))

    graded = len(rows) - len(errored)
    passed = graded - len(failed_cases)
    out = [
        f"## {title}",
        "",
        f"**{passed} of {graded} cases passed every check.** "
        f"{len(errored)} case(s) could not run.",
        "",
        "| Check | Pass | Fail | Could not grade |",
        "|---|---|---|---|",
    ]
    for name, s in sorted(checks.items()):
        out.append(f"| {name} | {s['pass']} | {s['fail']} | {s['skipped']} |")
    out += ["", "| Category | Passed all checks |", "|---|---|"]
    for name, c in sorted(categories.items()):
        out.append(f"| {name} | {c['pass']}/{c['total']} |")
    if failed_cases:
        out += ["", "<details><summary>Failed cases (ids and checks only)</summary>", ""]
        out += [f"- {cid}: {', '.join(names)}" for cid, names in sorted(failed_cases)]
        out += ["", "</details>"]
    if errored:
        out += ["", f"Could not run: {', '.join(sorted(errored))}", "", "**Why cases could not run**", ""]
        out += [f"- {n}x {reason}" for reason, n in sorted(error_reasons.items(), key=lambda kv: -kv[1])]

    data = json.load(open(path))
    usage = ((data.get("results") or {}).get("stats") or {}).get("tokenUsage") or {}
    judge_tokens = (usage.get("assertions") or {}).get("total", 0)
    if judge_tokens:
        out += ["", f"Judge tokens used: {judge_tokens:,}"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    print(summarize(*sys.argv[1:]))
