# Resume Assistant: Reimagining Professional Discovery

## The Problem
Traditional resumes are static, one-size-fits-all documents that force recruiters to linearly parse information, often missing relevant details buried in dense text. For candidates with diverse technical backgrounds, this creates a mismatch: recruiters spend seconds skimming when they need minutes exploring, and the best-fit information often gets overlooked.

## A New Way of Thinking
What if instead of presenting a document, we created a **conversation**? What if recruiters could simply ask "What's your AI experience?" or "Show me full-stack projects" and get instant, contextual answers? This shifts the paradigm from **passive presentation** to **interactive discovery**.

More importantly, what if the portfolio piece itself demonstrated the technical capabilities being showcased? The chatbot becomes both the medium and the message—proving AI/ML expertise by being a working AI product.

## The Solution
Built an AI-powered chatbot that serves as an interactive professional portfolio. Recruiters and hiring managers can have natural conversations about experience, skills, and projects instead of reading a static resume. The assistant intelligently retrieves relevant context using RAG (Retrieval Augmented Generation) and responds with accurate, conversational answers.

## Tech Stack
**Backend:** FastAPI, Python
**AI/ML:** Anthropic Claude with model routing, hybrid RAG, Qdrant Vector Database, BM25 keyword search, OpenAI Embeddings
**Frontend:** JavaScript with a custom CSS design system and real SSE streaming
**Infrastructure:** Railway, Docker, optional Redis
**Observability & Evals:** OpenTelemetry tracing into Datadog LLM Observability, LLM-as-judge evals, error analysis on hand-labeled conversations
**Key Features:** Context search, session management, visitor quotas, rate limiting, prompt injection protection, dark mode UI

## Why It Matters

### For Recruiters
- **Interactive Discovery**: Ask specific questions rather than scanning pages
- **Time Efficient**: Get answers in seconds instead of parsing dense text
- **Memorable**: Stands out from hundreds of traditional resumes
- **Technical Validation**: The assistant itself proves AI/ML capabilities

### For Dakota
- **Innovation Showcase**: Demonstrates forward-thinking approach to professional branding
- **Technical Proof**: Working example of RAG architecture, vector search, and AI integration
- **Differentiation**: Unique in a competitive market
- **Conversation Starter**: Creates natural talking points for interviews

## Key Technical Highlights
- **RAG Architecture**: Meaning-based and exact-word search over resume and project documents, combined to select the most relevant context
- **Production-Ready**: Rate limiting, server-issued visitor quotas, input validation, prompt injection protection, and daily model-spend controls
- **Full-Stack**: Backend (FastAPI), Frontend (JavaScript + CSS), Data Layer (Vector DB)
- **Responsive Experience**: Mobile-friendly interface with keyboard support and dark mode
- **Tool Calling**: Claude can call a deterministic calculate_experience tool for date math over the resume data, so years-of-experience answers are computed, not guessed
- **MCP Server**: get_resume, ask, and analyze_fit tools let a recruiter's own AI agent query the resume directly
- **Observability**: OpenTelemetry traces every chat turn (retrieval, model routing, tool calls, model calls) and sends them to Datadog LLM Observability
- **Evals**: Error analysis on hand-labeled conversations finds failure modes; six LLM-as-judge checks, run with promptfoo (groundedness, conciseness, tone, expected behavior, redirect of off-topic questions, and follow-up questions), each scored against Dakota's hand labels, plus code checks on tool calls, track them
- **Resilient**: Falls back to full-resume context if vector search is unavailable, with optional Redis-backed shared state

## The Impact
This project transforms the traditional resume into an **interactive experience** that showcases both technical expertise and innovative thinking. It answers the question "Can you build AI products?" by providing working proof—a production-quality chatbot accessible 24/7 from a LinkedIn profile link.

Beyond functionality, it signals **forward-thinking product development**: identifying a user pain point (static resumes), reimagining the solution (conversational interface), and executing with production-quality engineering.

**The portfolio piece becomes the portfolio proof.**
