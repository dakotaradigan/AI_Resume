# Agentic Benchmark Research System
## From Personal PoC to Production Deployment

**The Journey:** Personal project (early 2025) → Production deployment at Parametric (Morgan Stanley Investment Management)

## What It Does
This is an agentic system, not a chatbot (internal name: Scout AI). It helps users find the right benchmark and determine benchmark eligibility for client portfolios. The model plans its own steps: it chooses which tools to call and calls them iteratively until it can answer, with guardrails against infinite loops and timeouts. It searches a Pinecone vector database, applies business rules, and works over Salesforce data, so answers come from the system of record instead of email threads and manual searches across multiple sources. Amazon S3 provides storage and DynamoDB is the conversation store. Reduces complex research queries from hours or days to seconds.

## The Gap It Fills
The first step in onboarding a client is finding the right exposure for them: the benchmark that fits what they need. That step had a gap. Teams answered these questions by hand, through email threads and manual searches across several sources. Dakota saw the latent demand for a better way and built this agent to meet it, so teams can find the right exposure for a client in seconds at the start of onboarding.

## The Evolution Story

### Phase 1: Personal Proof-of-Concept (Home Project)
Built initial version at home to validate whether an agentic RAG architecture could effectively handle complex financial benchmark queries. Proved technical viability of:
- Semantic search across benchmark documentation
- Hybrid intelligence combining RAG retrieval with LLM reasoning
- Intent classification for routing different query types
- Context retention across multi-step requests

### Phase 2: Production Scaling (Parametric Deployment)
After validating the architecture, brought the system to Parametric and scaled it for production use:
- Hardened for enterprise reliability and security
- Optimized for the production workload that replaced about 2,500 client emails a year
- Added advanced features: iterative function calling, multi-benchmark comparisons
- Added a storage layer: Amazon S3 for storage and DynamoDB as the conversation store
- Integrated with existing advisor workflows
- Built comprehensive error handling and logging

## Current Status & Evaluation
- Deployed at Parametric and continually extended to additional products and features
- Supported Morgan Stanley risk and AI Governance Committee (AIGC) review and deployment planning, a core part of shipping AI in a highly regulated industry
- Custom build directly on the LLM API, not an off-the-shelf tool: every model call runs through the firm's internal AI gateway for access control, logging, and governance
- Evals run continuously alongside production, combining human grading with an LLM-as-judge calibrated against those human grades
- Built with evaluation-driven development: held-out test sets scored on precision, recall, and F1 (for both retrieval and answer/classification correctness), plus pass@k and pass^k for capability and reliability, used to find failure modes and refine prompts, retrieval, and workflows
- Eval practice draws on Hamel Husain's applied evals approach

## Tech Stack
**Backend:** FastAPI, Python
**AI/ML:** OpenAI Responses API, agentic tool calling, RAG pipeline, Pinecone vector database, text-embedding-3-small
**Cloud & Storage:** Amazon S3 (storage), AWS DynamoDB (conversation store)
**Communication:** WebSockets (with REST API fallback)
**Frontend:** JavaScript web interface

## Key Technical Features
- **Agentic Tool Use**: The model plans its own steps, picks which tools to call, and iterates until it can answer
- **RAG Architecture**: Semantic search over a Pinecone vector database for accurate benchmark retrieval
- **Intent Classification**: Smart routing to appropriate functions based on query type
- **Loop Guardrails**: Safety limits that stop infinite tool-call loops, plus timeout protection
- **Storage Layer**: Amazon S3 for storage and DynamoDB as the conversation store
- **Connection Management**: WebSocket with automatic REST fallback for reliability
- **Security**: Prompt injection protection, input/output sanitization
- **Session Handling**: Context-aware conversation memory with intelligent compression, kept in DynamoDB

## Business Impact
- **Time Savings**: Reduced advisor research from hours or days to <5 seconds per query
- **Emails Replaced**: Replaced about 2,500 client emails a year, each taking hours or days, with answers in seconds
- **Inquiry Growth (projected)**: that speed is projected to open up at least 10x the inquiries. This is a projection from one month of data, not a result
- **Response Time**: Client inquiries resolved in seconds instead of hours or days
- **Internal Email Reduction**: Reduces internal email across teams that previously answered questions by hand
- **Hours Saved (projected)**: projected to save ~2,000 hours a year across multiple teams that no longer search several sources manually
- **Catalog as Strategic Advantage**: Matches client criteria to the best-fit solution rather than the familiar default, unlocking Parametric's full offering catalog that teams historically underused
- **Innovation**: Visible client-facing AI capability demonstrating technical leadership
- **Retention**: Supported organic client retention through better, faster service

## Technical Highlights
- Built end-to-end: architecture design, implementation, testing, deployment
- Demonstrates full-stack AI development capabilities
- Production-ready error handling and monitoring
- Modular design enabling future enhancements
- Real-time communication with fallback mechanisms

**This project showcases the complete lifecycle of AI product development: from initial concept validation through production scaling and measurable business impact.**
