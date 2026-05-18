# Validation Strategy

## Goal

Validation proves that ViceMe satisfies the EPAM capstone scenarios and handles important failure cases without requiring paid external APIs.

## Positive Flow Tests

The positive suite covers:

- profile creation;
- life schedule generation;
- goal feasibility;
- daily plan with minimum, normal, and overachievement tiers;
- RAG retrieval with citations;
- weather affecting the plan;
- progress feedback updating memory.

## Negative Flow Tests

The negative suite covers:

- impossible goals are flagged;
- unsafe sleep schedules create warnings;
- prompt injection is detected;
- missing profile fields are rejected;
- overloaded schedules produce high risk;
- failed MCP-style tools degrade gracefully.

## RAG Tests

RAG tests verify that ingestion creates a Chroma collection, retrieval returns relevant documents, knowledge agents return sources, empty queries are rejected, and unknown queries return a graceful fallback.

The MVP now includes a small RAG quality evaluator:

- expected source vs retrieved source;
- precision@k for retrieval checks;
- hallucination-risk flag when an answer contains external claims without citations.

This is not a full semantic evaluator. Precision/recall at scale, bias evaluation over larger datasets, and LLM-as-judge scoring are documented as production extensions.

## Memory Tests

Memory tests verify progress log persistence, behavior memory extraction, database saves, personal Chroma retrieval, memory node creation, memory edge creation, and daily reflection memory updates.

## Voice Tests

Voice tests verify the transcript schema, mock provider behavior, service validation, FastAPI upload route, and transcript-to-goal handoff.

## Observability Tests

Workflow tests verify that agent traces are collected with agent name, trigger type, input summary, output summary, latency, status, error, token estimate, and creation timestamp.

Run metrics tests verify stored request-level telemetry: flow name, duration, status, agent count, LLM call count, estimated tokens, fallback count, error count, and a resource snapshot.

## Safety and Privacy Tests

Safety tests verify:

- Pydantic validation for profile/schedule inputs;
- prompt injection detection;
- unsafe goal blocking;
- email, phone, handle, and simple address redaction;
- in-memory rate limiting;
- unsupported external-claim detection;
- basic bias-risk markers for discriminatory recommendations.

Privacy and retention limitations are documented in `privacy_and_consent.md` and `data_retention_policy.md`.

## LLM Integration Tests

LLM tests verify that agents call the selected provider, parse JSON safely, fall back when model output is invalid, keep impossible goals high risk even if the LLM says they are possible, and expose LLM trace metadata.

## Quality Gate

Before every demo or submission, run:

```powershell
cd backend
python -m pytest
```

The expected result is a fully passing test suite using local mock providers.
