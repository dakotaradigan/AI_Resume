# promptfoo evals

Runs the Phase 1b cases (51) against the live chat and grades every reply.

| File | What it does |
|---|---|
| `promptfooconfig.yaml` | Entry point: provider, judge model, rate limits |
| `provider.py` | Unlocks the chat, runs multi-turn chats and JD fit analyses |
| `asserts.py` | Code checks (free, instant). Two are TODOs for Dakota |
| `rubrics/*.txt` | LLM judge prompts. **Unvalidated** until checked against Dakota's labels |
| `load_sources.py` | Gives the groundedness judge resume.json + system prompt + project notes |
| `build_tests.py` | Rebuilds `tests.yaml` from the case and label JSONL files |
| `tests.yaml` | Generated test cases, each with `metadata.dakota_label` |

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
