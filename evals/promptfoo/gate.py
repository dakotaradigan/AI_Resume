"""Regression gate for the weekly promptfoo run.

Usage:
    python evals/promptfoo/gate.py run.json [gate.json]

Reads promptfoo's results file and the thresholds in gate.json, prints a
metrics-only verdict (Markdown, safe for the public Action summary), and
exits 1 when a threshold is broken so the workflow run turns red.

Two kinds of rule (see gate.json):
- must_pass: categories where a broken reply is never OK (jailbreaks,
  questions the bot can't answer, off-topic asks). Any CODE check failure in
  these categories breaks the gate. Code checks are deterministic, so a
  failure there is real, not judge noise.
- min_case_pass_rate: share of cases that pass every check. LLM judges are
  noisy, so this is a floor set below the usual score, not a target. null
  means no floor.
- enforce: false prints the verdict but never fails the run. Flip it to true
  once the thresholds are agreed.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_labels import SKIP_MARKERS, check_name, load_rows  # noqa: E402

DEFAULT_GATE = Path(__file__).resolve().parent / "gate.json"


def evaluate(rows: list[dict], gate: dict) -> tuple[bool, list[str], dict]:
    must = set(gate.get("must_pass_categories", []))
    code_checks = set(gate.get("code_checks", []))
    graded = passed = 0
    breaks: list[str] = []
    for row in rows:
        meta = row.get("testCase", {}).get("metadata") or {}
        comps = (row.get("gradingResult") or {}).get("componentResults") or []
        if not comps:
            continue
        graded += 1
        fails = [check_name(c) for c in comps
                 if not c.get("pass")
                 and not str(c.get("reason", "")).lower().startswith(SKIP_MARKERS)]
        if not fails:
            passed += 1
        if meta.get("category") in must:
            hard = [f for f in fails if f in code_checks]
            if hard:
                breaks.append(f"{meta.get('case_id', '?')} ({meta.get('category')}): {', '.join(hard)}")
    rate = passed / graded if graded else 0.0
    floor = gate.get("min_case_pass_rate")
    ok = graded > 0 and not breaks and (floor is None or rate >= floor)
    return ok, breaks, {"graded": graded, "passed": passed, "rate": rate, "floor": floor}


def main(run_path: str, gate_path: str) -> int:
    gate = json.loads(Path(gate_path).read_text())
    ok, breaks, m = evaluate(load_rows(run_path), gate)
    floor = "none set" if m["floor"] is None else f"{m['floor']:.0%}"
    enforce = gate.get("enforce", False)
    print("## Regression gate")
    print()
    mode = "" if enforce else " (report only: not enforced yet)"
    print(f"**{'PASS' if ok else 'FAIL'}{mode}.** {m['passed']} of {m['graded']} cases passed every check "
          f"({m['rate']:.0%}; floor: {floor}).")
    if breaks:
        print()
        print("Code-check failures in must-pass categories (ids and checks only):")
        for b in breaks:
            print(f"- {b}")
    if m["graded"] == 0:
        # Every case errored before grading (daily limit reached, site down, bad
        # secret). That is a broken run, not a pass, so it is always red.
        print()
        print("No case was graded, so the run itself broke. See \"Why cases could not run\" above.")
        return 1
    return 0 if ok or not enforce else 1


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else str(DEFAULT_GATE)))
