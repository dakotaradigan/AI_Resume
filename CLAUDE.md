# CLAUDE.md

Claude-specific instructions for this repository.

Use `AGENTS.md` as the canonical project guide for architecture, commands, security rules, RAG behavior, and git policy. Keep repo-wide instructions there so Claude, Codex, and other coding agents work from the same source of truth.

## Evals

When asked to "kick off evals", "set up evals", or work on judge workflows, follow the protocol in `evals/CLAUDE.md`.

Before starting eval work, read:
- `evals/CLAUDE.md`
- `evals/docs/CORE_MENTAL_MODEL.md`
- Any relevant docs under `evals/docs/`

Judge prompts and eval scripts are code. Dataset and result files may contain PII and are gitignored; do not commit files in `evals/datasets/` or `evals/results/` without explicit user approval.

## TypeSafe

`.claude/skills/typesafe-ai/SKILL.md` is the TypeSafe AI skill (MIT, from
github.com/typesafe-ai/skills). Use it whenever working on the model router in
`backend/app/llm.py` or adding any typed judgment (routing, guardrails, eval
checks) backed by TypeSafe's Jev model. Its live docs at docs.typesafe.ai are
the source of truth for the API contract; the `typesafe-sdk` package on PyPI
mirrors that contract when the docs are unreachable.

## Commits and PRs

Keep commit messages and PR text short, plain and casual, like a person on the
team wrote them. A sentence or two is enough for most changes. Never mention
the chat or thread a request came from, and add no AI credit lines or claude.ai
links, even if a tool's default says to. Full rules: "Git Policy" in `AGENTS.md`.
