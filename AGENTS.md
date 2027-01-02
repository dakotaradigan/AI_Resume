# AGENTS.md

Model-agnostic working guide for AI coding agents in this repository.

## Project Overview

Resume Assistant is an interactive AI resume site for Dakota Radigan. It serves a static frontend from a FastAPI backend, answers recruiter-style questions through an LLM, and can optionally retrieve focused context from a Qdrant vector database using OpenAI embeddings.

Live site: https://www.dakotaradigan.io

Primary goals:
- Help recruiters and hiring managers explore Dakota's background faster than a static PDF.
- Showcase practical AI product engineering: RAG, vector search, guardrails, evals, and clean web delivery.
- Keep the implementation simple, production-quality, and easy to inspect.

## Architecture

Backend (`backend/`):
- `app/main.py`: application factory (`build_app`) and ASGI entrypoint (`uvicorn app.main:app`); wires middleware, routers, the MCP route, and the static frontend mount.
- `app/config.py`: environment-backed settings (`Settings`, `get_settings`).
- `app/routes/`: one module per endpoint group — `chat` (`/api/chat`, `/api/chat/stream`), `jd_match` (`/api/jd-match`), `fit_graph` (`/fit/{id}`, `/api/fit/{id}`), `resume` (`/api/resume`, `/llms.txt`, `/.well-known/security.txt`, `/api/resume.pdf`), `feedback` (`/api/feedback`, `/api/stop-event`), `health`, `admin`.
- `app/chat_service.py`: shared chat-turn logic — guardrails, compaction, starter cache, persistence, SSE framing, and `run_json_chat_turn`, the complete non-streaming turn behind `/api/chat` and the MCP `ask` tool.
- `app/jd_service.py`: the fit-analysis turn shared by `/api/jd-match` and the MCP `analyze_fit` tool — guardrails and budgets, prompt assembly, persistence, and the non-streaming `run_json_jd_turn`.
- `app/session_store.py`: async-safe session/daily-limit/rate-limit storage (in-memory or Redis).
- `app/llm.py`: Anthropic client construction, model routing (TypeSafe Jev or Claude classifier), effort, prices, cut-off replies, prompt-cache system blocks, model-id checks. Read every answer through `message_stream`, which turns a broken connection into an `AnthropicError` so the model fallback sees it. No request sets temperature, top_p or top_k: current Claude models reject them.
- `app/fit_map.py`: the requirement map — one TypeSafe request per fit analysis that asks Jev, for every candidate line of the pasted JD, whether it is a requirement (Noul) and how well the resume documents it (Score over four levels); streamed as the `fitmap` SSE event before `done`, best-effort, never blocking the prose. The event also echoes the description as split lines (`lines`) and each requirement's index into them (`line`), which the page's heat map draws; the MCP tool drops `lines`.
- `app/fit_matrix.py`: the requirement matrix — a second TypeSafe request that runs beside the map and asks the same graded question once per part of the resume (`MATRIX_COLUMNS`: current role, earlier roles, projects, education and certs), adding `columns` to the map and `sources` to each requirement. Isolated: any failure returns the map without it. `FIT_MATRIX_ENABLED=false` switches it off.
- `app/fit_graph.py`: the fit graph behind `/fit/<id>` — scores every candidate line of the JD against every piece of work on the resume (one Score per pair, `LINES_PER_REQUEST` lines per TypeSafe request, sent together, `app.jev.purpose=fit_graph`), joins the links with the requirement map, and saves them in the session store for `GRAPH_TTL_DAYS`. Web analyses only; the link rides on a `fitgraph` SSE event. A saved graph holds the role title, the requirement lines and the scores, never the full JD; Jev also judges whether the posting is fit for a public page (`shareable`), and `sanitize_reply` removes links. `graph_view` joins it with the current `data/resume.json` by the work's name, so **a resume edit that changes a phrase in `WORK_LABELS` needs a new label** (a test fails until it has one). Any failure returns no link and touches nothing else. `FIT_GRAPH_ENABLED=false` switches it off. Served by `app/routes/fit_graph.py` (`/fit/{id}` page, `/api/fit/{id}` data, both `noindex`).
- `app/tools.py`: tools Claude may call during a chat turn. One today, `calculate_experience`: deterministic date math over `data/resume.json` experience (total and per-role months, optional company filter). The manual tool-use loop lives in `chat_service.create_with_tools` (JSON route, MCP `ask`) and the streaming route; at most `MAX_TOOL_ROUNDS` tool rounds, then `tool_choice: none` forces an answer. Only the final reply is saved to history.
- `app/retrieval.py`: RAG startup and per-turn context retrieval with static fallback.
- `app/telemetry.py`: OpenTelemetry tracing, off unless `OTEL_TRACES_EXPORTER` is set. FastAPI's built-in telemetry traces each request (`FASTAPI_TELEMETRY`: its log export and metrics stay off); the httpx instrumentation traces outgoing calls (Anthropic, OpenAI, Qdrant, TypeSafe). Manual GenAI spans per turn: `invoke_workflow` (web routes) or `execute_tool` (MCP) at the root, with `retrieval`, `route_model` and `chat <model>` (tokens, estimated cost) under it; when Claude calls a tool, an `execute_tool calculate_experience` span and a second `chat <model>` span follow. `route_model` has no GenAI operation name (Datadog would label it a workflow), so its `app.route.*` decision is copied onto the root span. Every TypeSafe Jev request (router, requirement map, fit grid) goes through `app/systemone.py` and is its own `text_completion jev-latest` LLM span (`gen_ai.provider.name=typesafe`, tokens, and a supplied USD cost in `gen_ai.usage.cost.amount`, since Datadog has no TypeSafe prices). A stream cut short (visitor hung up, or a shutdown outlasted its grace period) still records the tokens reported so far, marked `app.usage.partial`. Guardrail signals ride on spans too: `app.prompt.version` on each chat span, `app.refusal.reason` on a refused request, `app.guard.injection_*` on a turn that matched a prompt-injection heuristic. Live evals ride on the root span of every web turn: `record_workflow_output` runs the code checks in `app/reply_checks.py` (the same functions promptfoo's `evals/promptfoo/asserts.py` wraps) and sets `app.eval.<check>` = pass/fail, `app.eval.failed` and `app.eval.passed_all`; these hold no visitor text. On a streamed chat turn it also grades the follow-up chips (`followups_shape`, `followups_no_false_framing`); cached starters have no chips and skip them. With `LLMOBS_EVALS_ENABLED=true` and `DD_API_KEY` (optional `DD_SITE`, default `datadoghq.com`), each verdict is also posted to Datadog's eval-metric intake as `check_<name>` from a background thread, joined on the live span's ids. MCP tool turns are not graded yet. The Stop button posts to `/api/stop-event`, which records a `visitor_stop` span with counts only (`app.stop.kind`, `app.stop.phase`, characters shown and received, time since sending); the server can't tell Stop from a closed tab on its own, and never sees a stop during the paced reveal. `flush_tracing` sends the queued spans at shutdown (the SDK's own exit-time flush is skipped unless uvicorn is PID 1, and is not capped). Tool arguments and results go on spans only when `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=true`, through `content_attribute`; refusals and errors carry only the visitor-safe message. A job description never goes on a span, capture on or off: spans record `job_description_marker` (its length) instead, because the page says job descriptions are not kept. The analysis is recorded.
- `app/mcp_telemetry.py`: who calls `/mcp`. A pass-through ASGI middleware that adds attributes to the request's server span: `mcp.method.name`, `user_agent.original`, `app.mcp.tool_name`, `app.mcp.client_name` / `.client_version`, `app.mcp.session_hash`, `app.mcp.caller_hash` (HMAC of the client IP), `app.mcp.is_owner`, and `app.mcp.error_reason` on a 4xx (a fixed code). Never a raw IP, session id, auth header or tool argument, and no `gen_ai.*` attribute, which would make Datadog show each tool call twice. An MCP 2026-07-28 client names itself on every request; an older one on its `initialize` only, since the server keeps no session.
- `app/identity.py`: signed visitor cookie identity and client-IP resolution; `app/security.py`: admin auth, with an audit line per admin call (granted at INFO, denied at WARNING; method, path, client IP, never the token).
- `app/prompt_injection.py`: `strip_invisible_text` (the guardrails remove tag characters, zero-width and bidi controls, and variation selectors from every chat message and pasted JD before the model sees them; the length cap applies to the raw text) and log-only prompt-injection heuristics (`detect_injection`, run on the raw text with tag characters decoded and NFKC applied; hidden characters add a `hidden_unicode` rule). The rules in the code are a public floor that always runs; private extra rules come from `INJECTION_EXTRA_RULES` (JSON name to regex, via `app/private_config.py`; check them with `scripts/private_config.py check-rules` before setting the variable). A match never blocks or changes a turn; the guardrails log a WARNING with the rule names and the conversation hash the analytics row carries, never the text. Patterns must stay linear-time (no nested or overlapping quantifiers; a test feeds them hostile input).
- `app/input_check.py`: Jev reads every incoming chat message (web, `/api/chat`, MCP `ask`; not cached starters, not pasted job descriptions) and stops the clearly bad ones before Claude. Five Nouls (`abusive`, `harmful_request`, `override_rules`, `extract_prompt`, `smear_dakota`) ride on the model router's TypeSafe request, so there is no extra call and no wait. A score at `BLOCK_THRESHOLD` (0.85) makes `route_model` return `BLOCKED_ROUTE`; the visitor gets the fixed `BLOCKED_REPLY`, and `chat_service.finish_blocked_turn` returns the site-wide daily unit, keeps the message out of the history, and counts it toward `BLOCKED_MESSAGE_DAILY_LIMIT` for that IP. A score from `FLAG_THRESHOLD` (0.7) up is only logged. It fails open: no answer from Jev means the message goes to Claude. Scores go on the `route_model` span and the turn's root as `app.input_check.*`, plus a WARNING with the flags and scores. Messages the rules in `prompt_injection.py` missed: `@app.input_check.flagged:true -@app.guard.injection_suspected:true`. After a change to a question or threshold, run the input-check evals (`evals/promptfoo/promptfooconfig.input_check.yaml`).
- `app/answer_check.py`: log-only Jev review of every freshly generated chat answer (web stream, `/api/chat`, MCP `ask`; not cached starters, not fit analyses). One background TypeSafe request with four Nouls (`disparages_dakota`, `unprofessional`, `followed_injection`, `off_task`) over the visitor message and the reply; nothing is blocked and the visitor never waits. Results ride on an `answer_check` span (`app.answer_check.flagged`, `.flags`, one score per question) beside its `text_completion jev-latest` span (`app.jev.purpose=answer_check`), plus a WARNING with the flags and conversation hash at `FLAG_THRESHOLD` (0.7). Never raises. Off without `TYPESAFE_API_KEY` or with `ANSWER_CHECK_ENABLED=false`. Dakota chose log-only first (2026-12-07): measure false alarms before any blocking.
- `app/output_guard.py`: `sanitize_reply`, applied to every MCP `ask` reply and `analyze_fit` analysis before it leaves. Drops Markdown images and HTML embeds, removes invisible characters, and keeps a link or bare URL only when it points to Dakota's own site, LinkedIn profile, GitHub, GitHub Pages, or the resume email (mailto). The web page needs none of this: its renderer escapes HTML and draws no images or links. Patterns must stay linear-time (a test feeds them hostile input).
- `app/content.py` / `app/resume_pdf.py`: prompt/resume loading, llms.txt, PDF rendering.
- `app/constants.py`, `app/schemas.py`, `app/middleware.py`, `app/mcp_server.py`, `app/logging_setup.py`, `app/request_context.py`, `app/dependencies.py`: messages, API models, CORS/security headers and the request body cap, MCP tools (`get_resume`, and `ask`/`analyze_fit` on the shared guarded pipelines with an IP-derived visitor identity; a `session_id` that is not a server-made UUID starts a new conversation; replies pass through `output_guard`, and a request whose Origin header is present and not one of `PRODUCTION_ORIGINS` gets 403 in production, per the MCP spec; MCP Python SDK 2, which serves the 2026-07-28 protocol and the older ones side by side, with its own tracing switched off because `telemetry.py` traces the tool calls), JSON logging with credential redaction, the per-request id (`X-Request-ID` on every response and log line), app-state accessors.
- `rag/`: retrieval library — `chunking.py` (resume/project chunking), `keyword_index.py` (BM25), `pipeline.py` (`RAGPipeline`, Qdrant + embeddings + rank fusion). `/api/resume`, which the page calls as it opens, runs `warm_up`: OpenAI is slow on the first embedding after a quiet spell, so one tiny call goes out before the visitor asks.
- `analytics/analytics.py`: local analytics logging (per-turn model, route, token usage, estimated cost, prompt version) and export helpers. The prompt version is `llm.prompt_fingerprint`, a 12-character hash of the instruction prompt(s) a turn sent, so it changes exactly when a prompt file changes.
- `tests/`: unittest suite (`test_*.py`), including an optional Qdrant integration test.
- `main.py`: thin compatibility shim so an old `uvicorn main:app` start command still serves the site. Such a command (a Railway Custom Start Command) also replaces the image's entrypoint, so the app runs as root; the app logs a warning at startup when it does. Keep that Railway setting empty.

Frontend:
- `frontend/index.html`: static page shell. The landing and six pages (Career, Work, Side projects, Fit, Agents, Contact) are sections of it; the address (`#career`) picks which one shows. Without JavaScript they all show, one after the other.
- `frontend/home/`: the pages around the chat, as small modules that `main.js` starts. `pages.js` shows one page at a time and keeps the old section links working; `landing.js` the headline and the questions in the ask box; `blocks.js` the colour blocks that lead to the pages, with their moving drawings; `career.js` the ruler of years (its short copy sits in the file, companies and dates come from `/api/resume`); `work.js`, `fit.js` and `tour.js` the rest; `home.css` their layout. The modules read the resume and the sample role from `window.resumeSite`, which `app.js` sets. `backend/tests/test_home_pages.py` ties the copy to `data/resume.json` and the sample, so a resume edit that needs new copy fails a test.
- `frontend/app.js`: chat UX, resume rendering, feedback UI, markdown rendering, job-description upload (PDF/TXT read in the browser), requirement map and heat-map dialog.
- `frontend/motion.js`, `motion.css`: the motion that goes with the pages: the mark that glides to the current tab or step, the progress bar and placeholders of a fit analysis, and the agent sheet growing out of its button. `app.js` and `home/` call it as `window.siteMotion`, so it loads before them. With reduced motion each change just happens.
- `frontend/still-log.js`: the chat log holds still while an answer is written (`window.stillLog`, loaded before `app.js`). A new question goes to the top once and its answer fills the room under it; a longer one goes on under the edge, with a button. Don't make the log scroll after the text: an iPhone puts such a log back to its top.
- `frontend/thinking-orb.js`, `vendor/thinking-orbs.js`: the small moving orb beside the status line while an answer is on its way (vendored engine, MIT, and our plain-JS wrapper).
- `frontend/vendor/pdfjs/`: vendored pdf.js (Apache-2.0), loaded on demand to read an uploaded job-description PDF in the browser. The file is never uploaded; only its text goes to `/api/jd-match`. Vendored because the CSP allows scripts from `'self'` only.
- `frontend/styles.css`: visual system (tokens, type, header, buttons, panels, ruled rows) and the layers over a page: chat, fit map, resume drawer, dialogs.
- The look: white paper, Instrument Serif for headlines and Inter for the rest. A page has a title, one line, one link, and a `.panel`, a block of one flat colour. The colours are tokens in `styles.css`: ink words on white, light blue and gold; white words on navy, green and brick. Gold is for what you press. Keep the copy short.
- Sizes in `styles.css`, `home/home.css` and `how-it-works.css` are multiples of `--u`, written `calc(N * var(--u))`. `--u` is 1px up to a 1440 by 720 window and grows on a larger one (to 1.5px at most), so a big screen shows the laptop layout larger. Write new sizes the same way. Hairlines under 2px, and sizes inside an SVG drawing, stay in px.
- `frontend/sample-fitmap.json`: the saved analysis behind the Fit page, its graph and heat map, and `/fit/sample`, for the invented role in `data/sample_jd.txt`. Build it with `scripts/build_sample_fitmap.py` (needs `TYPESAFE_API_KEY`; real Jev answers, never hand-written scores) and rebuild after changing the resume, the sample role, the evidence levels, `MATRIX_COLUMNS` or `WORK_LABELS`. Without its `fitmap` or `graph` the Fit page hides the sample.
- `frontend/fit-graph.js`, `fit-view.js`, `fit.css`: the fit graph. `fit-graph.js` is the drawing engine (canvas, springs, layout), `fit-view.js` the words beside it. Two places show it: the first tab of the job fit dialog (`heatGraphPanel` in `app.js`, in a shadow root), and the page behind each link (`fit.html`, `fit-page.css`, `fit.js`; one static set for every `/fit/<id>`, absolute paths). Everything from the saved graph is written with `textContent`.
- `frontend/how-it-works.mp4`: the explainer video on the How it works page
  (`how-it-works-poster.webp` is its still). It is a picture of the code, so it
  goes out of date on its own: remake it, and the text version below it, when
  the six chat steps, the guard's checks, what the input check blocks, the model
  names, the router's threshold or timeout, the number of notes sent to Claude,
  the product roles, the 90-day retention, or the site's address change.
- `frontend/share-card.png`: the link-preview image behind the Open Graph and
  Twitter tags in both pages; regenerate with `scripts/build_share_card.py`
  after changing the name, role, headline, portrait, or block colours.

Data and evals:
- `data/resume.json`: structured public resume source data.
- `data/system_prompt.txt` / `data/jd_match_prompt.txt`: PUBLIC PLACEHOLDERS. The live prompts are private (the repo is public): `app/private_config.py` reads them from `SYSTEM_PROMPT` / `JD_MATCH_PROMPT` (plain text or `gz:` + base64 of gzip), else from `data/private/` (gitignored, the local copy), else the placeholder (a WARNING in production). Never commit the live prompt text, and never log it. `scripts/private_config.py pack` prints the Railway values.
- `data/projects/*.md`: detailed project notes indexed into the RAG corpus by `build_corpus`.
- `evals/`: eval framework, judge prompts, scripts, datasets, and results.

## Local Run

```bash
pip install -r requirements.txt
cp backend/.env.example backend/.env
cd backend
uvicorn app.main:app --reload
```

Open http://localhost:8000.

Packages: edit `requirements.in`, never `requirements.txt`. `pip-compile`
writes the second file from the first and pins every package; Docker and CI
install it. The command is at the top of `requirements.in`. Dependabot opens
one grouped PR a month, without major versions, and CI audits the pins every
Monday.

## Tests

Run backend tests from the repo root:

```bash
USE_RAG=false PYTHONPATH=backend ./venv/bin/python -m unittest discover -s backend/tests -t backend -p 'test*.py'
```

`test_page_opens.py` opens the site in headless Chrome, so a script error that stops the page fails the suite. Without Chrome it is skipped, except in CI; `CHROME_BIN` names one that is not on the path.

Run the Qdrant integration test only when a reachable vector database is configured:

```bash
RUN_INTEGRATION=1 QDRANT_URL="$QDRANT_URL" PYTHONPATH=backend ./venv/bin/python -m unittest tests.test_rag
```

## Environment

Required for chat:
- `ANTHROPIC_API_KEY`
- `ANTHROPIC_MODEL`
- `ANTHROPIC_MAX_TOKENS`

Model routing (optional, defaults provided):
- `ANTHROPIC_MODEL_SIMPLE` — answers simple factual queries
- `ANTHROPIC_ROUTER_MODEL` — small Claude classifier that picks the tier
- `ANTHROPIC_EFFORT` — `low` to `max` for answers and fit analyses; unset uses
  the model's default. Opus 5.6 and Sonnet 5.6 always think, and thinking
  counts toward `ANTHROPIC_MAX_TOKENS`, so raise that before moving to them
- `TYPESAFE_API_KEY` / `TYPESAFE_MODEL` — when the key is set, the tier is
  picked by TypeSafe's Jev model (typed `Choice` classification returning a
  probability per label) instead of the Claude classifier. Sonnet is the
  default; `ANTHROPIC_MODEL` is used only when Jev's probability for
  `complex` reaches the threshold in `llm.py`, or when the router fails.
  The same key enables the requirement map on fit analyses (`fit_map.py`)
  and two checks: of each answer (`answer_check.py`, log-only; `ANSWER_CHECK_ENABLED=false` turns it off) and
  of each incoming message (`input_check.py`, blocks clearly bad ones; `INPUT_CHECK_BLOCKS=false`
  makes it log-only, `INPUT_CHECK_ENABLED=false` turns it off)

Optional RAG:
- `USE_RAG=true`
- `OPENAI_API_KEY`
- `QDRANT_URL`
- `QDRANT_API_KEY`
- `EVAL_QDRANT_URL` / `EVAL_QDRANT_API_KEY` — dedicated non-production
  retrieval-eval target; never inherited from the app's Qdrant settings

Optional tracing (see `backend/.env.example`):
- `OTEL_TRACES_EXPORTER` (`console` or `otlp`; unset = off)
- `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` / `OTEL_EXPORTER_OTLP_TRACES_HEADERS` / `OTEL_RESOURCE_ATTRIBUTES` (read by the OTel SDK itself)
- `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` (record MCP tool arguments and results; visitor content, off by default)
- `MCP_CALLER_HASH_SECRET` / `MCP_OWNER_TOKEN` (key for the hash of an MCP caller's IP, rotated monthly; `X-Auth-Token` value that tags the owner's own MCP calls)

Private content (the repo is public; see `app/private_config.py`):
- `SYSTEM_PROMPT` / `JD_MATCH_PROMPT` — the live prompts. Unset = `data/private/` copy, else the public placeholder
- `INJECTION_EXTRA_RULES` — extra log-only injection rules, added after the public ones

Optional infrastructure and controls:
- `REDIS_URL`
- `ADMIN_TOKEN`
- `PER_IP_DAILY_LIMIT` (per-client-IP daily cap on token-spending requests; needs `TRUST_PROXY_HEADERS=true`, or `ALLOW_UNTRUSTED_CLIENT_IPS=true` on a box with no proxy, to take effect, like every daily cap per IP)
- `BLOCKED_MESSAGE_DAILY_LIMIT` (messages the input check may stop per client IP per day before the chat pauses there; default 10, 0 disables)
- `TRUST_PROXY_HEADERS` / `ALLOW_UNTRUSTED_CLIENT_IPS` (a production box refuses to boot with proxy headers untrusted unless the override says it has no proxy in front; Railway only switches traffic to a deployment that answers `/health`, per `railway.json`)
- `CLIENT_IP_HEADER` (the header the proxy sets to the visitor's address; default `x-real-ip` on Railway, elsewhere `x-forwarded-for`, read at its right-most entry, and any other name such as `x-real-ip` is read as one address. Every per-IP limit keys on it, so measure with `GET /admin/client-ip` before changing it)
- `RATE_LIMIT_REQUESTS_PER_MINUTE`
- `DAILY_CONVERSATION_LIMIT` (site-wide cap on model calls per day, default 1000)
- `SESSION_MAX_AGE_SECONDS`
- `API_TIMEOUT_SECONDS`
- `MAX_USER_MESSAGE_CHARS`
- `MAX_JD_CHARS` / `JD_PER_IP_DAILY_LIMIT` / `JD_RATE_LIMIT_PER_10MIN` / `JD_GLOBAL_DAILY_LIMIT` (JD fit analysis; the per-IP one, default 20, caps analyses and briefs from one address whatever its cookies; the last is a site-wide daily cap on both, 0 disables)
- `VISITOR_COOKIE_NAME` / `VISITOR_TTL_SECONDS` (server-minted visitor identity, part of every conversation's history key)
- `SESSION_HASH_SECRET` (stable HMAC key that signs the visitor cookie and anonymizes analytics ids; set in production, or every restart ends open conversations)
- `ANALYTICS_RETENTION_DAYS` (entries older than this are pruned from the analytics logs at startup and daily; default 90, 0 keeps everything)
- `ENVIRONMENT`
- `DATA_DIR`

Without `REDIS_URL`, sessions/limits are in-memory per process and reset on
restart — that is the supported dev mode. See `docs/redis-integration.md` for
how the Redis backend hooks in.

Do not print, copy, or commit real values from `backend/.env`.

## RAG / Vector Database

RAG is enabled only when `USE_RAG=true`, `OPENAI_API_KEY` is set, and `QDRANT_URL` is set. Startup attempts to initialize `RAGPipeline`; if that fails, the app logs the failure and falls back to static resume context.

Before assuming vector search is live:
- Check `/health/rag`. `indexes_ready=true` confirms current dense/keyword index
  generations with matching counts; `dense_retrieval_status` reports whether an
  actual dense query has not yet been tested, most recently succeeded, or
  degraded. A failed dense attempt makes `retrieval_ready=false` while BM25 can
  continue serving informative exact-keyword queries.
- Verify the configured Qdrant endpoint is reachable.
- Verify the `resume` collection exists and has points.
- Confirm a chat response returns `used_rag=true` and source titles when relevant.

Startup performs a best-effort full-payload/index-version drift check and
validates the collection's actual vector size/distance before auto-reindexing
when a new process finds changed source data. Reindexing prepares all embeddings
before updating points in place, verifies the stored generation, and never
deletes the live collection. BM25 remains available if dense retrieval fails.
Generation coordination is process-local; introduce distributed coordination
and versioned collections before enabling multiple RAG-writing replicas. Use
`/admin/rag/reindex` when a running deployment must refresh immediately. Admin
endpoints must stay protected.

## Update Workflow

When updating resume or prompt content:
1. Edit `data/resume.json` or `data/private/system_prompt.txt` (private; then run `scripts/private_config.py pack` and update the `SYSTEM_PROMPT` Railway variable, which redeploys).
2. If RAG is disabled, restart the backend or call `/admin/cache/clear`.
3. If RAG is enabled, reindex Qdrant when source data should update retrieval.
4. Test locally.
5. Open a PR for review instead of pushing directly to main.

## Engineering Standards

Simple wins over complex:
- Prefer the smallest production-quality change that solves the problem.
- Delete dead code instead of commenting it out.
- Avoid abstractions for single-use cases.
- Avoid broad configuration knobs nobody will use.
- Keep functions and files easy to understand without external context.

Code quality:
- Use clear names and specific error messages.
- Add comments only to explain non-obvious reasons, not obvious behavior.
- Keep frontend dependency-free unless there is a strong reason to change that. Two exceptions, both vendored: pdf.js, loaded only when needed, and the small thinking-orbs engine.
- Use type hints in Python where they improve clarity.
- Keep changes reviewable and closely scoped.

Security and privacy:
- Never expose secrets from `.env`.
- Treat analytics logs and eval datasets/results as sensitive user data. The logs live in Redis when `REDIS_URL` is set, else in `.jsonl` files. The app prunes them past `ANALYTICS_RETENTION_DAYS`; export what the evals need before it ages out.
- Do not commit generated analytics, local caches, `.DS_Store`, virtualenvs, or ignored eval artifacts.
- Avoid query-string admin tokens; prefer `X-Admin-Token`.
- Keep admin endpoints authenticated in deployed environments.
- Per-IP limits are only as good as `CLIENT_IP_HEADER`. Trust a header only after `GET /admin/client-ip` shows that the proxy sets it to the visitor's address and replaces a value the caller sent.
- Refund budget units only for failures on our side (upstream errors, rejected input). A client disconnect keeps them spent: the model call is already billed.
- Operational log lines carry fixed codes and hashed ids (`anonymize_session_id`), never visitor text, the admin token, or a live visitor id. Admin audit lines are the one place a raw client IP is logged. Refusals log `reason=<code>` through `chat_service.log_refusal`.
- The container starts as root only long enough for `docker-entrypoint.sh` to drop to `appuser` for good (`setpriv --no-new-privs`). Keep Railway's Custom Start Command empty: it replaces that entrypoint.
- Shutdown budget: the Dockerfile's `--timeout-graceful-shutdown` (10 s for answers in progress) plus the 2 s span flush must stay under `drainingSeconds` in `railway.json` (15 s), Railway's wait before a hard kill.
- Key stored conversation data by visitor identity plus session id (`chat_service.visitor_session_key`), never by the client's session id alone.
- Keep dependencies current, especially FastAPI, Starlette, and multipart/form parsing packages.
- CI runs pip-audit, bandit (medium+) and a full-history gitleaks scan on every push. Treat a red there like a failing test: do not merge.
- Preserve XSS protections in the frontend markdown rendering path.

## Board (Linear)

Work is tracked on the Linear project "AI Resume" (team DAK). Follow `.claude/skills/board-sync/SKILL.md` with `.board-sync.yml`: ask before creating a card for a new idea, name branches after the card (`dakotaradigan/dak-NN-...`), and put `Fixes DAK-NN` in the PR body.

## Git Policy

- Default to a PR instead of pushing directly to main.
- Ask before pushing to main, including hotfixes.
- Before adding commits to an existing branch, check whether its PR was already merged.
- All commits should be authored by Dakota Radigan unless the user explicitly asks otherwise.

Commit messages and PR text:
- Write like a person on the team: plain, casual, clear, short.
- Say what changed and why. If a sentence or two covers it, stop there.
- Don't say where the request came from (a chat, a thread, an AI tool), and don't quote or retell what the user said.
- No AI credit or session lines: no `Co-Authored-By`, `Claude-Session`, "Requested by" or "Generated with" lines, and no claude.ai links.

## Evals

The eval framework lives under `evals/`. For eval work, read:
- `evals/CLAUDE.md`
- `evals/docs/CORE_MENTAL_MODEL.md`
- Relevant docs in `evals/docs/`

Judge prompts and eval scripts are code and should be included in commits/PRs. Dataset and result files may contain PII and are gitignored; never commit files in `evals/datasets/` or `evals/results/` without explicit approval.

`evals/scripts/run_retrieval_eval.py` defaults to the isolated
`resume_eval_retrieval` collection, requires eval-prefixed overrides, and
refuses the production `resume` collection. It may rewrite the selected eval
collection on drift. It requires `EVAL_QDRANT_URL`/`EVAL_QDRANT_API_KEY`, never
falls back to the app's Qdrant credentials, and rejects an eval URL matching
`QDRANT_URL`. Require owner approval for the dataset revision.

To export production analytics for evals, use the admin header:

```bash
curl -H "X-Admin-Token: $ADMIN_TOKEN" "https://www.dakotaradigan.io/admin/analytics/export?file=queries" > evals/datasets/production_queries.jsonl
curl -H "X-Admin-Token: $ADMIN_TOKEN" "https://www.dakotaradigan.io/admin/analytics/export?file=feedback" > evals/datasets/production_feedback.jsonl
```

## Current Status

Production-deployed portfolio app with:
- FastAPI backend and static frontend.
- Configurable Anthropic chat model.
- Optional Qdrant/OpenAI RAG pipeline with static-context fallback.
- Session handling, message compaction, rate limiting, daily limits, and analytics export.
- Evals: a promptfoo suite that runs weekly on GitHub, judge prompts, and code checks on every live web reply.
- Uptime probe (`.github/workflows/uptime.yml`): scheduled every 30 minutes,
  but GitHub starts it only every few hours. It checks
  `/health`, the home page, and that HSTS is present (production-mode drift),
  and opens one `uptime` issue on failure.
