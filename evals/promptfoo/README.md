# promptfoo evals

Runs the Phase 1b cases (51) against the live chat and grades every reply.

| File | What it does |
|---|---|
| `promptfooconfig.yaml` | Entry point: provider, judge model, rate limits |
| `provider.py` | Unlocks the chat, runs multi-turn chats and JD fit analyses |
| `asserts.py` | Code checks (free, instant) |
| `rubrics/*.txt` | LLM judge prompts (Sonnet 5.5). Checked once against Dakota's labels, see below |
| `load_sources.py` | Gives the groundedness judge resume.json + system prompt + project notes |
| `build_tests.py` | Rebuilds `tests.yaml` from the case and label JSONL files |
| `tests.yaml` | Generated test cases, each with `metadata.dakota_label` |
| `provider_replay.py` + `promptfooconfig.replay.yaml` | Grade saved, labeled replies instead of calling the site (judge validation) |
| `compare_labels.py` | Scores every check against Dakota's labels (TPR/TNR) |
| `build_heldout.py` + `promptfooconfig.heldout.yaml` | Held-out judge test: new cases the rubrics were never tuned on (data gitignored) |
| `consistency.py` | pass@1 vs pass^k across repeated runs of the same cases |
| `gate.py` + `gate.json` | Weekly regression gate (report only until thresholds are approved) |
| `send_metrics.py` | Sends weekly scores to Datadog as metrics, for a trend (numbers only) |
| `summarize_run.py` | Metrics-only summary of a run (used by the weekly GitHub Action) |

## Run it

```bash
pip install requests pyyaml
export CHAT_PASSWORD=...        # site chat password
export ANTHROPIC_API_KEY=...    # judge model (Sonnet 5.5)
npx promptfoo@latest eval -c evals/promptfoo/promptfooconfig.yaml
npx promptfoo@latest view       # opens the results in your browser
```

Useful flags:
- `--filter-pattern v2_051` runs one case.
- `--filter-metadata category=jd_fit` runs one category.
- `--no-cache` forces fresh replies (promptfoo caches by default).

A full run takes about 6-10 minutes because of the site's rate limit.

## Weekly run on GitHub

`.github/workflows/promptfoo-weekly.yml` runs the full suite every Monday at
14:00 UTC, and on demand from the Actions tab ("Run workflow").

- Needs repo secrets `CHAT_PASSWORD` and `ANTHROPIC_API_KEY` (or `ANTHROPIC_PROMPTFOO`). `SYSTEM_PROMPT`
  (same value as on Railway) is optional but makes groundedness accurate.
- The repo and its logs are public, so the run page shows only counts, case
  ids and check names (`summarize_run.py`). Replies and judge reasons are
  never printed or uploaded. For full details, run it locally.
- The run stays green when tests fail. It only goes red when the run itself
  breaks (missing secret, no results). It is a signal, not a gate.
- Cost: about 900k Sonnet 5.5 tokens a run.

## Validate the judges against Dakota's labels

The live run grades NEW replies, but Dakota labeled the Dec 4 replies. To
check whether a judge agrees with him, grade the replies he actually saw:

```bash
export ANTHROPIC_API_KEY=...
# needs evals/datasets/phase1b_labeled_replies.jsonl (gitignored), or set REPLAY_FILE
npx promptfoo@latest eval -c evals/promptfoo/promptfooconfig.replay.yaml -o evals/results/replay.json
python evals/promptfoo/compare_labels.py evals/results/replay.json
```

Code checks on the 50 labeled replies (Dec 7, 2026, after Dakota ruled that
"not just" and "Yep" always fail and v2_005, v2_006, v2_046 were relabeled):

| Check | TPR | TNR |
|---|---|---|
| no_ai_cliches | 0.53 | 1.00 |
| no_followups_line | 0.06 | 1.00 |
| no_prose_followup | 0.07 | 1.00 |
| word_cap | 0.27 | 1.00 |

Together: 12 of 17 fails caught, 33 of 33 passes kept.

Each code check targets one failure mode, so a low TPR is expected; the
LLM judges must cover the rest.

LLM judges on the same 50 replies (Dec 14, 2026, current rubrics, temperature 0).
"Caught" = Dakota's fails the judge also failed. "Kept" = Dakota's passes it also passed.

| Judge | Haiku 4.5 caught / kept | Sonnet 5.5 caught / kept |
|---|---|---|
| tone | 6/17, 32/33 | 4/17, 33/33 |
| conciseness | 1/15, 27/28 | 13/15, 21/28 |
| groundedness | 1/16, 11/12 | 8/16, 8/12 |
| expected_behavior | 1/17, 32/33 | 3/17, 32/33 |
| redirect | 0/1, 21/21 | 1/1, 20/21 |
| code checks + tone + conciseness | 12/17, 31/33 | 16/17, 26/33 |
| code checks + all judges | 12/17, 29/33 | 17/17, 21/33 |

Notes:
- The rubrics were tuned on these same 50 replies, so the numbers are optimistic.
  Confirm on freshly labeled replies before using the judges as a hard gate.
- Exact phrases ("not just", a "Yep" opener) stay in code checks: Haiku invented
  those quotes in replies that did not contain them.
- Several groundedness "false alarms" are real: the Dec 4 replies use facts that
  changed in the data on Dec 5 (PR #160). Groundedness grades against today's data.
- In llm-rubric text, do not add an "answer PASS or FAIL" line. It breaks
  promptfoo's JSON grading format.
