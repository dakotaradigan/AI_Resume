# AI Resume

The resume that is alive. 

**[Try it live →](https://www.dakotaradigan.io/)**

---

## About

Traditional resumes are static PDFs that get skimmed in seconds. This is an AI-powered interactive resume where recruiters ask questions in natural language and get instant, contextual answers — powered by a RAG pipeline that searches across career data in real-time.

semantic search, vector databases, production guardrails, and a clean UI — built and deployed as a working product.

---

## Stack

**Claude** · **FastAPI** · **Qdrant** · **OpenAI Embeddings** · **Vanilla JS** · **Railway**

- Real SSE token streaming with a live pipeline status timeline
- Model router: TypeSafe Jev picks the model; Sonnet 5 is the default and Opus 4.8 handles complex synthesis, with fail-safe fallback
- Prompt caching: the system prompt and the static resume context are cache-marked on every chat and fit-analysis call, so repeated input tokens bill at a tenth of the base price
- Human-first evals: every reply graded by code checks and Claude judges that are scored against hand-labeled replies on a held-out set, run with promptfoo; code checks also run on every live reply and land on its Datadog trace. See [evals/](evals/README.md)
- Hybrid retrieval: dense vectors + in-process BM25 fused with reciprocal rank fusion, measured against an owner-approved golden dataset
- Recruiter tools: job-description fit analysis, screening briefs, PDF download
- Requirement map: Jev (TypeSafe) scores every requirement in a pasted or uploaded JD against the resume in one typed pass; the page regroups and re-sorts the probabilities without another model call, and draws them as a heat map: a tile per requirement, and the description shaded line by line. A second Jev request says which part of the resume each requirement's evidence comes from. An uploaded PDF is read in the browser (vendored pdf.js), so only its text is sent
- Fit graph: Jev also scores every requirement against every piece of work on the resume, and the page draws the links as a graph on springs (plain canvas, no library). It opens first, with the heat map in the second tab, and it has its own page. The Fit page shows a sample role's strong matches and opens its full graph. Each analysis gets its own link for 30 days; it keeps the role, the requirements and the scores, not the job description
- Open interfaces: `/llms.txt` rendered live from resume data, MCP endpoint with `get_resume` plus `ask` and `analyze_fit`, which run the same guarded, metered pipeline as the page
- Hardened: strict CSP, signed server-minted HttpOnly visitor cookie, atomic per-address and site-wide daily limits, prompt-injection defense, HMAC-anonymized analytics
- No-framework frontend (custom markdown parser, self-hosted fonts; pdf.js and three.js are vendored and load only when needed), CI test and security gates (pip-audit, bandit, gitleaks), Docker deploy

---

## Give it a shot

```bash
git clone https://github.com/dakotaradigan/AI_Resume.git
cd AI_Resume
pip install -r requirements.txt
cp backend/.env.example backend/.env
# Add your ANTHROPIC_API_KEY to backend/.env
cd backend && uvicorn app.main:app --reload
```

Open http://localhost:8000

Set `USE_RAG=false` in `.env` to run without vector search (no OpenAI/Qdrant keys needed).

Set `REDIS_URL` to use Railway Redis for shared sessions, rate limits, and daily counters across multiple app instances.

---

## Make It Yours

1. Replace `data/resume.json` with your career data
2. Write your system prompt in `data/private/system_prompt.txt` (gitignored; `data/system_prompt.txt` is a public placeholder). In production, set it as the `SYSTEM_PROMPT` variable: `python scripts/private_config.py pack` prints the value
3. Update `frontend/index.html` hero section
4. Edit the copy in `scripts/build_share_card.py` and run it to redraw the link-preview card
5. Deploy to Railway with `ENVIRONMENT=production` and `TRUST_PROXY_HEADERS=true`, and point your domain. Then check which header carries the visitor's address with `GET /admin/client-ip` and set `CLIENT_IP_HEADER` to it (see `backend/.env.example`)

---

## Project Board

Ideas and planned work live on a project board. The [board-sync](https://github.com/dakotaradigan/board-sync) agent skill keeps it in step with the code: it asks before it adds a card, and PRs that name a card ID move that card. The board settings are in `.board-sync.yml`.

---

**Built by [Dakota Radigan](https://linkedin.com/in/dakota-radigan)** · [dakotaradigan@gmail.com](mailto:dakotaradigan@gmail.com)
