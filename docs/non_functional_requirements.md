# Non-Functional Requirements

## Current MVP Coverage

| Area | MVP implementation |
| --- | --- |
| Security and safety | Pydantic validation, prompt-injection detection, unsafe goal blocking, PII masking, FastAPI rate limiting |
| RAG quality | Chroma ingestion, top-k retrieval, citations, precision@k evaluator, fallback warnings, hallucination-risk flag |
| Cost and resources | Local-first SQLite/Chroma/Ollama, TTL cache, run metrics, resource snapshots, daily quota tracker |
| Compliance and ethics | Consent records, privacy notice, domain boundary notice, audit traces, data export/delete controls |
| Observability | Agent traces, LLM traces, run metrics, cache hit/miss, fallback count, user response feedback |

## Scalability Boundary

The current project is a local MVP:

- Streamlit-first UI;
- optional FastAPI boundary;
- SQLite for persistence;
- local Chroma collection;
- optional local Ollama inference.

Production evolution:

- PostgreSQL for multi-user transactional data;
- Redis for rate limiting and cache;
- background worker queue for scheduler and slow agent jobs;
- object storage for exports and artifacts;
- centralized logging and alerting.

## Audit Trail

Every important workflow should expose:

- `request_id`;
- flow name;
- agent order;
- warnings;
- schedule proposals;
- Governance Agent proposal decision: `applied`, `ask_user`, `noted`, or `rejected`;
- fallback used;
- LLM provider/model;
- cache hit/miss;
- run duration and status.

## Retention Target

For production, the recommended policy is:

- traces: 30 days;
- run metrics: 180 days;
- personal memory: user-deletable;
- OAuth tokens: revocable and encrypted;
- raw LLM prompt/response previews: redacted and short-lived.
