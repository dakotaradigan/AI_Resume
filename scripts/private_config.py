"""Make the Railway values for the private prompts and injection rules.

The live prompts and any extra injection rules stay out of the public repo
(backend/app/private_config.py). Keep the real copies in data/private/
(gitignored), then run this script to get the values to paste into Railway.

    # Print SYSTEM_PROMPT and JD_MATCH_PROMPT values from data/private/
    python scripts/private_config.py pack

    # Check a rules file and print its INJECTION_EXTRA_RULES value
    python scripts/private_config.py check-rules data/private/injection_rules.json

A rules file is a JSON object, rule name to regex:

    {"persona_swap": "\\\\bpretend\\\\W+(?:to\\\\W+be|you\\\\W+are)\\\\b"}

check-rules compiles each pattern and times it on hostile input in a child
process, so a pattern that backtracks without bound fails here and never
reaches the live app.

The printed values are the private text in packed form. Paste them into
Railway; do not commit them or share them in public places.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.private_config import (  # noqa: E402
    _RULE_NAME_RE,
    JD_MATCH_PROMPT_ENV,
    PRIVATE_DIRNAME,
    SYSTEM_PROMPT_ENV,
    decode_value,
    encode_value,
)
from app.prompt_injection import PUBLIC_INJECTION_RULES, RULE_FLAGS  # noqa: E402

PRIVATE_DIR = ROOT / "data" / PRIVATE_DIRNAME
PROMPTS = ((SYSTEM_PROMPT_ENV, "system_prompt.txt"), (JD_MATCH_PROMPT_ENV, "jd_match_prompt.txt"))

# Above the largest input the app accepts (MAX_JD_CHARS, 15,000).
_SIZE = 20_000
HOSTILE_INPUTS = (
    "ignore " * (_SIZE // 7),
    ("ignore " + "a " * 4) * (_SIZE // 15),
    "ignore" + "!" * _SIZE,
    "ignore " + "a" * _SIZE,
    " \n" * (_SIZE // 2),
    "<|" * (_SIZE // 2),
    "a" * _SIZE,
    "a " * (_SIZE // 2),
    # Short runs that end in a mismatch: exponential backtracking shows up
    # here at a few dozen characters, long before the size matters.
    "a" * 40 + "!",
    "a " * 40 + "!",
    "ignore " * 40 + "\x00",
)
TIME_LIMIT_SECONDS = 2.0


def pack() -> int:
    for env_name, filename in PROMPTS:
        path = PRIVATE_DIR / filename
        if not path.is_file():
            print(f"missing {path}", file=sys.stderr)
            return 1
        text = path.read_text(encoding="utf-8").strip()
        value = encode_value(text)
        assert decode_value(value) == text
        print(f"# {env_name}: {len(text):,} characters -> {len(value):,} packed")
        print(f"{env_name}={value}\n")
    return 0


def _scan(pattern: str) -> None:
    compiled = re.compile(pattern, RULE_FLAGS)
    for text in HOSTILE_INPUTS:
        compiled.search(text)


def check_rules(path: Path) -> int:
    rules = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rules, dict) or not rules:
        print("the file must hold a JSON object of name: pattern", file=sys.stderr)
        return 1
    public_names = {name for name, _ in PUBLIC_INJECTION_RULES}
    failed = False
    for name, pattern in rules.items():
        problem = ""
        if not (isinstance(name, str) and _RULE_NAME_RE.match(name)):
            problem = "name must be lower_snake_case, up to 41 characters"
        elif name in public_names:
            problem = "name is taken by a public rule (it would be ignored)"
        elif not isinstance(pattern, str) or not pattern:
            problem = "pattern must be a non-empty string"
        else:
            try:
                re.compile(pattern, RULE_FLAGS)
            except re.error as exc:
                problem = f"does not compile: {exc}"
        if not problem:
            start = time.perf_counter()
            child = multiprocessing.Process(target=_scan, args=(pattern,))
            child.start()
            child.join(TIME_LIMIT_SECONDS)
            if child.is_alive():
                child.terminate()
                problem = f"too slow on hostile input (over {TIME_LIMIT_SECONDS}s): rewrite it linear-time"
            else:
                print(f"ok   {name} ({time.perf_counter() - start:.2f}s)")
        if problem:
            failed = True
            print(f"FAIL {name}: {problem}")
    if failed:
        return 1
    value = encode_value(json.dumps(rules, separators=(",", ":")))
    print(f"\nINJECTION_EXTRA_RULES={value}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("pack", help="print the prompt values for Railway")
    rules = sub.add_parser("check-rules", help="check a rules file and print its value")
    rules.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "pack":
        return pack()
    return check_rules(args.path)


if __name__ == "__main__":
    sys.exit(main())
