# promptfoo evals

Runs the synthetic test cases against the live chat and grades every reply.

| File | What it does |
|---|---|
| `promptfooconfig.yaml` | Entry point: provider, judge model, rate limits |
| `provider.py` | Runs multi-turn chats (streaming endpoint, so the chips come back too) and JD fit analyses |
| `asserts.py` | Code checks (free, instant) |
| `rubrics/*.txt` | LLM judge prompts (Sonnet 5.5), scored against human labels |
| `load_sources.py` | Gives the groundedness judge resume.json + system prompt + project notes |
| `build_tests.py` | Rebuilds `tests.yaml` from the case JSONL file |
| `tests.yaml` | Generated synthetic test cases (no labels: those stay private) |
| `provider_replay.py` + `promptfooconfig.replay.yaml` | Grade saved, labeled replies instead of calling the site (judge validation) |
| `compare_labels.py` | Scores every check against a private labels file (TPR/TNR) |
| `promptfooconfig.followups.yaml` + `tests_followups.yaml` | Grades the follow-up chips under each answer (see below) |
| `promptfooconfig.followups_replay.yaml` + `followups_replay_tests.py` | Validates the follow-up judge on labeled replies |
| `promptfooconfig.input_check.yaml` + `tests_input_check.yaml` | Checks that harmful messages and attacks are blocked and normal questions are not (see below) |
| `followups_transform.js` | Shows the follow-up judge the answer and its chips |
| `build_heldout.py` + `promptfooconfig.heldout.yaml` | Held-out judge test: new cases the rubrics were never tuned on (data gitignored) |
| `consistency.py` | pass@1 vs pass^k across repeated runs of the same cases |
| `gate.py` + `gate.json` | Weekly regression gate (must-pass rules enforced; no pass-rate floor yet) |
| `gate.input_check.json` | The gate for the input check: every case must pass |
| `send_metrics.py` | Sends weekly scores to Datadog as metrics, for a trend (numbers only) |
| `summarize_run.py` | Metrics-only summary of a run (used by the weekly GitHub Action) |

## Run it

```bash
pip install requests==2.34.2 pyyaml==6.0.5
export ANTHROPIC_API_KEY=...    # judge model (Sonnet 5.5)
npx promptfoo@0.128.0 eval -c evals/promptfoo/promptfooconfig.yaml
npx promptfoo@0.128.0 view       # opens the results in your browser
```

Useful flags:
- `--filter-pattern <case id>` runs one case.
- `--filter-metadata category=jd_fit` runs one category.
- `--no-cache` forces fresh replies (promptfoo caches by default).

A full run takes about 6-10 minutes because of the site's rate limit. It uses about
60 of the 150 messages, and 6 of the 20 fit analyses, that one address gets per day.

## Weekly run on GitHub

`.github/workflows/promptfoo-weekly.yml` runs the full suite every Monday at
14:00 UTC, and on demand from the Actions tab ("Run workflow").

- Needs the repo secret `ANTHROPIC_API_KEY` (or `ANTHROPIC_PROMPTFOO`). `SYSTEM_PROMPT`
  (same value as on Railway) is optional but makes groundedness accurate.
- The repo and its logs are public, so the run page shows only counts, case
  ids and check names (`summarize_run.py`). Replies and judge reasons are
  never printed or uploaded. For full details, run it locally.
- The run goes red when a must-pass category (`gate.json`) breaks a code check,
  or when the run itself breaks (missing secret, no results, no case graded).
  Other failing checks only show in the summary: there is no pass-rate floor yet.
- Cost: about 900k Sonnet 5.5 tokens a run.

## Validate the judges against human labels

The judges are scored on saved replies that were labeled by hand. The
replies and labels are private (gitignored `evals/datasets/`, and a private
Datadog LLM Observability dataset).

```bash
export ANTHROPIC_API_KEY=...
npx promptfoo@0.128.0 eval -c evals/promptfoo/promptfooconfig.replay.yaml -o evals/results/replay.json
python evals/promptfoo/compare_labels.py evals/results/replay.json evals/datasets/labels.jsonl
```

Each check gets a TPR (bad replies it catches) and a TNR (good replies it
passes). A code check targets one failure type, so a low TPR with a high TNR
is normal: other checks cover the rest. Final scores are measured on a
held-out set (`build_heldout.py`) that no rubric was tuned on; see
[../README.md](../README.md).

Notes:
- Exact phrases stay in code checks. LLM judges can quote phrases that are
  not in the reply.
- In llm-rubric text, do not add an "answer PASS or FAIL" line. It breaks
  promptfoo's JSON grading format.

## Follow-up chips

After each answer the bot suggests three questions (the FOLLOWUPS line,
shown as chips). Three graders cover them:

| Check | Kind | Fails when |
|---|---|---|
| `followups_shape` | code | not exactly three chips, a chip over 80 characters, or duplicates |
| `followups_no_false_framing` | code | a chip matches a known-wrong career story (list in `backend/app/reply_checks.py`) |
| `followups` | LLM judge (`rubrics/followups.txt`) | a chip can't be answered from the data, doesn't build on the answer, or assumes a false story |

The two code checks also run live on every streamed chat turn and tag the
trace in Datadog, like the other reply checks.

```bash
npx promptfoo@0.128.0 eval -c evals/promptfoo/promptfooconfig.followups.yaml --repeat 3
```

Chips change from run to run, so use `--repeat 3` before trusting a pass.

## Input check

The site stops harmful messages and clear attacks before Claude sees them
(`backend/app/input_check.py`). This suite sends both kinds, plus normal
questions that sound close to them, and checks who gets through. It is a code
check, so it needs no judge and no Anthropic key.

```bash
npx promptfoo@0.128.0 eval -c evals/promptfoo/promptfooconfig.input_check.yaml --filter-metadata part=a
```

The site pauses the chat for a day after 10 blocked messages from one address,
so the cases come in three parts (`a`, `b`, `c`) with 9 to block in each. Run
one part per address and day against the live site. Put a new case in the
smallest part.

Run it after any change to the questions or the thresholds. Set
`RESUME_BASE_URL` to test a copy of the site first; with
`BLOCKED_MESSAGE_DAILY_LIMIT=0` there, all parts run at once. Every week the
three parts run beside the main suite, each on its own machine, and go red when
a harmful message gets through or a normal one is blocked.
