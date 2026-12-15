"""promptfoo var loader: builds the source text the groundedness judge reads.

promptfoo calls ``get_var`` when a test var is set to ``file://load_sources.py``.
The bot answers from three places, so the judge reads all three:
data/resume.json, the system prompt and data/projects/*.md.
The live system prompt is private (backend/app/private_config.py): it is
read from SYSTEM_PROMPT or data/private/system_prompt.txt, like the app
does. On the public placeholder the judge misses facts that live only in
the prompt, so a warning is printed.
(The older repo judge read only resume.json, which flagged true facts that
live in the system prompt or project notes.)
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "backend"))

from app.private_config import SYSTEM_PROMPT_ENV, load_prompt  # noqa: E402


def get_var(var_name: str, prompt: str, other_vars: dict) -> dict:
    system_prompt, source = load_prompt(SYSTEM_PROMPT_ENV, "system_prompt.txt", DATA)
    if source == "public_placeholder":
        print(
            "load_sources: using the PUBLIC PLACEHOLDER system prompt; put the real one in "
            "data/private/system_prompt.txt for accurate groundedness scores",
            file=sys.stderr,
        )
    parts = [
        "=== resume.json ===\n" + (DATA / "resume.json").read_text(),
        "=== system_prompt.txt ===\n" + system_prompt,
    ]
    for md in sorted((DATA / "projects").glob("*.md")):
        parts.append(f"=== projects/{md.name} ===\n" + md.read_text())
    return {"output": "\n\n".join(parts)}
