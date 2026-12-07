# promptfoo evals

Runs the Phase 1b cases (51) against the live chat and grades every reply.

| File | What it does |
|---|---|
| `promptfooconfig.yaml` | Entry point: provider, judge model, rate limits |
| `provider.py` | Unlocks the chat, runs multi-turn chats and JD fit analyses |
| `asserts.py` | Code checks (free, instant) |
| `rubrics/*.txt` | LLM judge prompts. **Unvalidated** until checked against Dakota's labels |
| `load_sources.py` | Gives the groundedness judge resume.json + system prompt + project notes |
| `build_tests.py` | Rebuilds `tests.yaml` from the case and label JSONL files |
| `tests.yaml` | Generated test cases, each with `metadata.dakota_label` |
| `provider_replay.py` + `promptfooconfig.replay.yaml` | Grade saved, labeled replies instead of calling the site (judge validation) |
| `compare_labels.py` | Scores every check against Dakota's labels (TPR/TNR) |

## Run it

```bash
pip install requests pyyaml
export CHAT_PASSWORD=...        # site chat password
export ANTHROPIC_API_KEY=...    # judge model (Haiku 4.5)
npx promptfoo@latest eval -c evals/promptfoo/promptfooconfig.yaml
npx promptfoo@latest view       # opens the results in your browser
```

Useful flags:
- `--filter-pattern v2_051` runs one case.
- `--filter-metadata category=jd_fit` runs one category.
- `--no-cache` forces fresh replies (promptfoo caches by default).

A full run takes about 6-10 minutes because of the site's rate limit.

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
LLM judges must cover the rest. Judge scores: not measured yet.
