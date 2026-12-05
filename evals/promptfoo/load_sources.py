"""promptfoo var loader: builds the source text the groundedness judge reads.

promptfoo calls ``get_var`` when a test var is set to ``file://load_sources.py``.
The bot answers from three places, so the judge reads all three:
data/resume.json, data/system_prompt.txt and data/projects/*.md.
(The older repo judge read only resume.json, which flagged true facts that
live in the system prompt or project notes.)
"""

from __future__ import annotations

from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"


def get_var(var_name: str, prompt: str, other_vars: dict) -> dict:
    parts = [
        "=== resume.json ===\n" + (DATA / "resume.json").read_text(),
        "=== system_prompt.txt ===\n" + (DATA / "system_prompt.txt").read_text(),
    ]
    for md in sorted((DATA / "projects").glob("*.md")):
        parts.append(f"=== projects/{md.name} ===\n" + md.read_text())
    return {"output": "\n\n".join(parts)}
