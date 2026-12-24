# Security

## Report a problem

Please report it privately. The address is in [security.txt](https://www.dakotaradigan.io/.well-known/security.txt). Do not open a public issue.

## Threat model

**Who uses it, and where it runs.** Anyone on the internet, with no account. One FastAPI container on Railway, with Redis for sessions and logs. It calls Anthropic, OpenAI, Qdrant and TypeSafe. This repo is public, so assume that an attacker has read the code.

**What would hurt most, worst first.**
1. A leaked key or admin token.
2. Visitors' chats becoming public. People paste things that they would not post.
3. The assistant saying something false or embarrassing in Dakota's name.
4. A large model bill, or a budget used up so that real visitors get no answer.
5. The private prompts or Dakota's phone number getting out.

**Who might attack, and how.**
- *Curious visitors* try prompt injection, often for a screenshot. This is the most likely case.
- *Bots* look for open admin routes and try to spend the model budget.
- *A pasted job description* can carry hidden instructions. Treat it like any other visitor text.
- *A bad dependency* can run code in the container.

**What we accept.**
- The resume, the PDF, `/llms.txt` and the MCP tools are open to everyone. The email address is public on purpose. The phone number is not.
- Prompt injection is logged, not blocked. The defense is that no secret is ever in the model's context. Blocking waits until we have measured the false alarms.
- Anyone with a `/fit/<id>` link can open it for 30 days. It holds the role, the requirements and the scores, never the full job description.
- A visitor without a cookie is a new visitor, with a new free quota. The limits per IP address and per day are the real cap.
- With `ENVIRONMENT=development` and no `ADMIN_TOKEN`, admin routes answer requests from the same computer.

If a finding is on this list, do not add a defense for it. If a change would make this list longer, ask Dakota first.

## Rules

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
