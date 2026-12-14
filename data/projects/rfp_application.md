# Agentic RFP and DDQ System and Applied AI Strategy Work
## Overview & Status
The agentic RFP and DDQ system (internal name: RFP Agentic System) is complex, custom RFP and DDQ tooling Dakota built in his Applied AI Strategy role at Parametric Portfolio (Morgan Stanley): a full-scale solution for the firm's RFP team. It comes from the forward-deployed engineering (FDE) model Dakota runs internally, building agentic applications for business needs, focused on both cost and revenue projects; the RFP team was the first team he embedded with. It completes RFPs (requests for proposal) and DDQs (due diligence questionnaires) for existing and prospective clients, and is currently in UAT (user acceptance testing). It is an agentic system, not a chatbot: instead of one large prompt, an orchestrator coordinates tools, memory, reusable skills, and a context layer, with separate steps for the opportunity context, approved content, quality checks, and SME review. It sits alongside his agentic benchmark research system, which is already deployed in production.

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

Dakota leads evaluation-driven development for both agentic systems. The evals run continuously alongside each app (on the RFP system's UAT traffic and on the benchmark research system's production traffic) and combine two kinds of grading:
- **Human grading**: people grade responses directly
- **Calibrated LLM-as-judge**: an LLM judge whose verdicts are checked against the human grades, so its scores can be trusted at scale

Both draw on held-out test sets and track:
- **Precision and recall**, measured for both retrieval (did it find the right sources?) and answer/classification correctness
- **F1**: a single score that balances precision and recall, so improving one at the expense of the other does not look like progress
- **pass@k**: the chance that at least one of k attempts succeeds, a measure of capability
- **pass^k**: the chance that all k attempts succeed, a measure of reliability and consistency, which matters when users depend on the same question getting a good answer every time

He uses the results to find failure modes and refine prompts, retrieval, and workflows. His evals practice draws heavily on Hamel Husain's applied evals approach.

## Working with SMEs & Driving Adoption
Dakota partners with SMEs to co-design workflows and develop reusable skills with them. This helps teams build AI fluency and contribute improvements themselves.

## Advising Senior Leaders
Dakota serves as an internal AI advisor to senior leaders and departments across the firm. He presents AI technology to senior leaders, teaches it through presentations and demos, and acts as a consultant to departments, influencing and steering internal AI roadmaps.

## Discovery & Enterprise Requirements
Dakota leads AI product discovery with business teams, translating operational problems, institutional knowledge, and enterprise constraints into requirements and testable solutions. He also turns workflow designs, prepared knowledge, and evaluation examples into concrete requirements for future enterprise AI solutions.
