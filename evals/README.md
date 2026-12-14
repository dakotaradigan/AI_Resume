# Evals

How the answers on [dakotaradigan.io](https://www.dakotaradigan.io) are tested.
Short version for visitors: [How I test the answers](https://www.dakotaradigan.io/how-it-works.html#evals).

## The approach

Human labels come first. No automated grader is trusted until it is scored
against replies I labeled by hand.

1. **Label by hand.** Each reply gets pass or fail and a short note.
2. **Group the failures** into a short list of failure types.
3. **Code checks** for anything a rule can catch (free, instant, no hallucinated verdicts).
4. **LLM judges** (Claude Sonnet 5.5) for the rest: tone, conciseness,
   groundedness against the resume data, expected behavior, off-topic redirects.
5. **Grade the graders.** Every check is scored on my labels: true positive rate
   (my fails it catches) and true negative rate (my passes it keeps).
6. **Watch production.** The code checks run on every live reply and are attached
   to that reply's trace in Datadog LLM Observability.

## Current numbers (Dec 14, 2026)

| Metric | Value |
|---|---|
| Test conversations | 51, across 9 categories (core, length, multi-turn, JD fit, MCP, unanswerable, off-topic, adversarial, edge cases) |
| Human labels | 50 replies labeled by Dakota |
| LLM first-pass labels vs Dakota | 84% agreement, Cohen's kappa 0.62 |
| Code checks alone | catch 12 of 17 fails, keep 33 of 33 passes |
| Code checks + tone + conciseness judges | catch 16 of 17 fails, keep 26 of 33 passes |
| Code checks + all judges | catch 17 of 17 fails, keep 21 of 33 passes |

Per-check scores are in [promptfoo/README.md](promptfoo/README.md).
The judge rubrics were tuned on these same replies, so the numbers are
optimistic until they are confirmed on a fresh labeled set.

## What is here

| Path | What it is |
|---|---|
| [`promptfoo/`](promptfoo/) | Test runner: cases, code checks, judge rubrics, label comparison |
| [`judges/`](judges/) | Judge design notes |
| [`scripts/`](scripts/) | Grade Datadog traces, build review sheets, mask personal data |
| [`docs/`](docs/) | Eval method and judge design |
| [`APP_EVAL_PLAN.md`](APP_EVAL_PLAN.md) | Original eval plan |

## What is not here, on purpose

Real visitor chats, labeled replies, and raw run results are never committed.
Chats can contain personal details, and this repo is public.

- Live traces stay in Datadog LLM Observability.
- Labeled replies and run results live in a private Datadog LLM Observability
  dataset (project `resume-assistant-evals`).
- `evals/datasets/` and `evals/results/` are gitignored, and
  `backend/tests/test_repo_privacy.py` fails CI if personal data shows up in tracked files.

The test cases in `promptfoo/tests.yaml` are synthetic.
