"""Consistency across repeated runs: pass@1 vs pass^k.

Usage:
    python evals/promptfoo/consistency.py run1.json run2.json run3.json [--checks code]

Each file is a promptfoo results file for the same cases (fresh replies each
run). A case "passes" a run when every check passes.

- pass@1: average share of cases passing, one run at a time.
- pass^k: share of cases that pass in ALL k runs. This is the reliability a
  visitor sees: the same question should get a good answer every time.
- flips: cases that passed in some runs and failed in others.

Use --checks code to count only the deterministic code checks. That isolates
the bot's own variation from LLM-judge noise.

Prints counts and case ids only (safe for a public summary).
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_labels import SKIP_MARKERS, check_name, load_rows  # noqa: E402

CODE_CHECKS = {"no_followups_line", "no_prose_followup", "no_ai_cliches", "word_cap"}


def case_passes(path: str, only: set[str] | None) -> dict[str, bool]:
    out = {}
    for row in load_rows(path):
        meta = row.get("testCase", {}).get("metadata") or {}
        comps = (row.get("gradingResult") or {}).get("componentResults") or []
        if not comps:
            continue
        ok = True
        for c in comps:
            name = check_name(c)
            if only and name not in only:
                continue
            if str(c.get("reason", "")).lower().startswith(SKIP_MARKERS):
                continue
            ok = ok and bool(c.get("pass"))
        out[meta.get("case_id", "?")] = ok
    return out


def consistency(paths: list[str], only: set[str] | None = None) -> dict:
    runs = [case_passes(p, only) for p in paths]
    common = set.intersection(*(set(r) for r in runs))
    per_case = defaultdict(list)
    for r in runs:
        for cid in common:
            per_case[cid].append(r[cid])
    n, k = len(common), len(runs)
    pass1 = sum(sum(v) for v in per_case.values()) / (n * k) if n else 0.0
    passk = sum(all(v) for v in per_case.values()) / n if n else 0.0
    flips = sorted(c for c, v in per_case.items() if any(v) and not all(v))
    return {"cases": n, "runs": k, "pass_at_1": pass1, "pass_hat_k": passk, "flips": flips}


def main(argv: list[str]) -> None:
    only = CODE_CHECKS if "--checks" in argv and argv[argv.index("--checks") + 1] == "code" else None
    paths = [a for a in argv if a.endswith(".json")]
    r = consistency(paths, only)
    scope = "code checks only" if only else "all checks"
    print(f"{r['cases']} cases x {r['runs']} runs ({scope}): "
          f"pass@1 {r['pass_at_1']:.0%}, pass^{r['runs']} {r['pass_hat_k']:.0%}, "
          f"{len(r['flips'])} case(s) flip: {', '.join(r['flips']) or 'none'}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1:])
