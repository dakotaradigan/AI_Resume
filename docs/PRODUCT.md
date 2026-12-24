# Product principles

Read this before you change what a visitor sees, or what the assistant says.

## Who it is for

Recruiters and hiring managers who want to know Dakota faster than a PDF allows. Their own AI agents are visitors too: they use the MCP endpoint and `/llms.txt`.

A visit goes well when the person gets a true, specific answer in under a minute and knows how to reach Dakota.

## Principles

1. **Never invent.** Every claim comes from `data/resume.json` or `data/projects/`. If the resume does not say it, the assistant says so and points to Dakota.
2. **One source, many views.** The page, the chat, the PDF, `/llms.txt` and the MCP tools show the same data. Do not keep a second copy of a fact by hand.
3. **Lead with the answer.** A short question gets 1 to 3 sentences. A broad one gets about 150 words at most.
4. **Show the gaps.** A fit analysis names what the resume does not document. An honest gap makes the strengths believable.
5. **Never make the visitor wait for us.** Checks, logs and extra pictures run beside the answer or after it. If one fails, the answer still arrives.
6. **Fall back, don't fail.** No vector search means keyword search. No router means the strongest model. No fit map means the written analysis alone.
7. **Say what we keep.** The text under the chat must match what the code stores. Change both in the same PR.
8. **The site is the work sample.** People read this repo. Choose the simple version that is easy to inspect.

## What it does not do

- It does not discuss salary or availability, and it does not compare Dakota with other candidates.
- It has no accounts and asks for no email address.
- It does not end answers with an offer ("Want me to…?"). The follow-up buttons do that job.
- It does not use AI clichés. `backend/app/reply_checks.py` has the list.

## The career story

- The path is client service and account onboarding, then product management, then applied AI. It was never operations.
- Side projects are built in free time, and the page keeps them apart from the work at Parametric.
