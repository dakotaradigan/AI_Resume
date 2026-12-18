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
   groundedness against the resume data, off-topic redirects, follow-up chips.
5. **Grade the graders.** Every check is scored on my labels, on a held-out set it
   was never tuned on: true positive rate (my fails it catches) and true negative
   rate (my passes it keeps).
6. **Watch production.** The code checks run on every live reply and are attached
   to that reply's trace in Datadog LLM Observability.

## Results

Scores are measured on a held-out set of hand-labeled replies that no rubric
was tuned on: the share of bad replies each set of graders catches, and the
share of good replies it passes, with 95% confidence intervals. The table is
updated after each validation run.

Per-check details: [promptfoo/README.md](promptfoo/README.md).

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
