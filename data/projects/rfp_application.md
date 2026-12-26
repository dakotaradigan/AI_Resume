# Agentic RFP and DDQ System
## Overview & Status
The agentic RFP and DDQ system (internal name: RFP Agentic System) is complex, custom RFP and DDQ tooling Dakota built in his Applied AI Strategy role at Parametric (Morgan Stanley Investment Management): a full-scale solution for the firm's RFP team. The RFP team was the first business team he worked with in this role. He learned their pain points, did some of the RFP work himself to learn fast, then built and iterated. It completes RFPs (requests for proposal) and DDQs (due diligence questionnaires) for existing and prospective clients, and is now live in production. It is an agentic system, not a chatbot: instead of one large prompt, an orchestrator coordinates tools, memory, reusable skills, and a context layer, with separate steps for the opportunity context, approved content, quality checks, and SME review. It sits alongside his agentic benchmark research system, which is also in production.

The system is a custom build directly on the LLM API, not an off-the-shelf tool. Every model call runs through the firm's internal AI gateway for access control, logging, and governance.

## How the Orchestrator Works
The orchestrator treats each RFP or DDQ as a set of coordinated parts rather than a single generation step:
- **Opportunity context**: the details of the specific RFP or DDQ the response is for
- **Approved content**: answers draw on content the firm has already approved, which matters in a regulated industry
- **Reusable skills**: repeatable drafting skills that SMEs help develop and improve
- **Quality checks**: checks on the drafted responses
- **SME review**: subject-matter experts review the drafts

## Capturing Institutional Knowledge
Dakota developed context-capture and retrieval approaches that keep the knowledge an RFP or DDQ answer depends on, not just the text of past answers. They preserve:
- Decision rules and the exceptions to them
- Product metadata
- The surrounding source context, so a retrieved passage keeps its meaning

This knowledge comes from SME discussions and historical RFPs.

## Evaluation
Evals are central to how Dakota builds. He refined prompts and workflow behavior using historical examples and held-out RFP cases, measuring:
- Evidence selection: did the workflow pull the right source material?
- Response coverage: did the draft answer everything the question asked?
- Consistency
- Remaining review needs: what still requires an SME

Dakota leads evaluation-driven development for both agentic systems. The evals run continuously alongside each app (on the production traffic of both the RFP system and the benchmark research system) and combine two kinds of grading:
- **Human grading**: people grade responses directly
- **Calibrated LLM-as-judge**: an LLM judge whose verdicts are checked against the human grades, so its scores can be trusted at scale

Both draw on held-out test sets and track:
- **Precision and recall**, measured for both retrieval (did it find the right sources?) and answer/classification correctness
- **F1**: a single score that balances precision and recall, so improving one at the expense of the other does not look like progress
- **pass@k**: the chance that at least one of k attempts succeeds, a measure of capability
- **pass^k**: the chance that all k attempts succeed, a measure of reliability and consistency, which matters when users depend on the same question getting a good answer every time

He uses the results to find failure modes and refine prompts, retrieval, and workflows. His evals practice draws heavily on Hamel Husain's applied evals approach.
