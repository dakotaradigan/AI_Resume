# OfferBirds: Agent-Native Hiring

## The Pitch

For decades, hiring has run on static documents: resumes as paper, then PDFs, then PDF uploads into applicant tracking systems. The tools changed but the model never did — candidates compress themselves into two pages, and recruiters skim those pages in seconds. Even most "AI hiring" today is just an LLM scanning the same PDF faster.

OfferBirds is Dakota's bet that agents change the model itself. Instead of a document, every candidate gets a hosted AI agent that represents them — one that recruiters, and recruiters' own AI tools, can actually interrogate: chat with it, run a job description against it for an honest fit analysis, connect to it over MCP. Hiring becomes a conversation with agents on both sides of the table — candidate agents that can advocate and be questioned in depth, and recruiting agents that can search and screen with real context — replacing the seconds-long PDF skim with genuine two-way matching: the right candidate finding the right employer.

When asked "what is OfferBirds," lead with this vision, then the mechanics.

## Status

OfferBirds is a side project Dakota builds in his free time. It is not an employer: his employer is Parametric (Morgan Stanley Investment Management).

It is **live in production** at https://offerbirds.com, in **prelaunch mode**: the landing page is public, sign-up is limited to an early-access list, and it does not charge money yet. Describe it as "live in prelaunch," never as a public launch, and never claim user numbers. It is feature-complete for a closed beta and finishing a Production Readiness v1 milestone before public signup opens.

## How It Works

Dakota's own AI resume site (this one) is the proof of concept: recruiters chat with it, compare job descriptions against it, and connect their own AI tools to it over MCP. OfferBirds generalizes that into a platform — anyone uploads their resume and gets a hosted AI agent at their own handle (their personal subdomain), and shares that link instead of a PDF.

A recruiter opening someone's OfferBirds link can chat with an AI grounded in that person's actual background, paste a job description for a structured fit analysis, or download a PDF resume gated behind an owner-set access code — the same interaction model as Dakota's own site, available to everyone.

## The Product Today

- **Onboarding**: sign in with a magic link or Google, upload a resume (PDF, Word, or pasted text), review and edit the AI-extracted profile, pick a handle, and publish an agent at {handle}.offerbirds.com
- **The agent page**: chat grounded in the person's background, job description fit analysis, an access-code-gated PDF resume, llms.txt, and eight page themes
- **Recruiter-side agents**: each agent can be reached over MCP, so a recruiter can load several candidates' agents into one AI chat and compare them
- **Owner dashboard**: visitor analytics and usage, a private "Test your bird" chat to check answers against the draft profile before publishing, profile photo, and settings for personality, look, and privacy
- **Publishing**: a half-finished edit never reaches visitors; the page changes only when the owner publishes

## What Dakota Puts First

- **Privacy**: each person's data stays separate, automated tests check that on every change, and deleting an account removes the person's profile and conversations
- **Cost**: Dakota treats AI cost as a product requirement, with limits on what any one page can spend
- **Readiness**: before public signup opens, Dakota is running a full program across security, privacy, monitoring and load testing, with 500+ automated tests and accessibility checks
- **Answer quality**: an eval set for chat and job-fit answers. The first recordings are still pending, so there are no eval results to report yet.

## How It Is Built

How OfferBirds is built is not public: the architecture, vendors, models, prompts, and cost figures. When asked, say that Dakota keeps those private and is glad to talk about the work in person. Do not guess, and do not assume it is built like this resume site.

## Why It Matters

OfferBirds shows Dakota doing end-to-end product work in his spare time: taking a proven single-person concept, rebuilding it as a product anyone can use, shipping it to production, and treating security, privacy, and cost controls as first-class product requirements. It is product strategy, system design, and hands-on AI engineering in one project.
