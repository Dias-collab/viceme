# ViceMe

ViceMe is a Streamlit-first capstone prototype with a backend-oriented architecture for personal goal planning. It combines user profile context, life schedule constraints, goal feasibility, RAG-backed planning, weather and calendar context, daily reflection, and personal memory.

## Features

- Streamlit UI that calls backend Python services and orchestrator functions.
- Optional FastAPI routes with typed Pydantic schemas for future API deployment.
- SQLite persistence through SQLAlchemy.
- Agent workflow orchestration with shared `AgentState`.
- Deterministic services for profile normalization, life schedule generation, capacity calculation, auth, and persistence.
- Six-component AI/Agent layer: Context, Feasibility, Knowledge, Planning, Reflection, and Governance.
- Life schedule generation and capacity calculation.
- Feasibility Agent for goal realism, capacity fit, and overload detection.
- ChromaDB-backed knowledge RAG with citations.
- LLM reasoning layer inside Feasibility, Knowledge, Planning, and Reflection agents.
- LLM traces with provider, model, prompt preview, response preview, latency, fallback status, and rough token estimate.
- Monitoring page with run metrics, resource snapshot, fallback count, LLM call count, and user response feedback.
- MVP safety layer: Pydantic validation, prompt-injection checks, PII redaction, in-memory FastAPI rate limiting, RAG grounding checks, and basic bias-risk checks.
- Personal memory extraction and retrieval.
- Weather, calendar, and city activity context adapters.
- Voice transcript schema and mock speech-to-text endpoint.
- Positive and negative EPAM-style validation tests.

## Project Structure

```text
backend/
  app/
    agents/
    api/
    db/
    llm/
    mcp/
    memory/
    observability/
    orchestrator/
    rag/
    safety/
    schemas/
    ui/
  tests/
  pyproject.toml
data/
  knowledge/
docs/
README.md
```

## Install

```powershell
cd backend
python -m pip install -e .
```

The MVP runs with mock providers and does not require external API keys.

## Run API

```powershell
cd backend
python -m uvicorn app.main:app --reload
```

OpenAPI docs:

```text
http://127.0.0.1:8000/docs
```

## Run Streamlit UI

```powershell
cd backend
python -m streamlit run app/ui/streamlit_app.py
```

## Run Tests

```powershell
cd backend
python -m pytest
```

## Optional Scheduler Service

Run it as a separate background process:

```powershell
cd backend
python run_scheduler.py
```

Or start it together with FastAPI:

```text
AUTONOMOUS_SCHEDULER_ENABLED=true
AUTONOMOUS_SCHEDULER_USER_IDS=demo-user
AUTONOMOUS_SCHEDULER_TIMEZONE=Asia/Qyzylorda
```

The scheduler runs morning planning, weather refresh, calendar refresh, and missed check-in jobs. In the MVP it is optional: run it manually with `python run_scheduler.py` or enable it with an environment flag. For production it should run as a managed background worker.

## Key Endpoints

- `GET /health`
- `POST /profile`
- `POST /life-schedule`
- `POST /goals`
- `POST /plans/generate`
- `POST /rag/retrieve`
- `POST /voice/transcribe`

## Main Workflows

New goal flow:

```text
Profile Service -> Life Schedule Service -> Capacity Calculator -> Context Agent -> Feasibility Agent -> Memory Service -> Knowledge Agent -> Planning Agent -> Governance Agent
```

Daily reflection flow:

```text
Context Agent -> Reflection Agent -> Memory Service -> Planning Agent -> Governance Agent
```

Schedule update flow:

```text
Validate proposal -> Apply low-risk / Require confirmation / Reject invalid
```

The demo-facing name is Feasibility Agent. The internal `vision` field remains as a compatibility alias in some payloads, but the agent does not analyze images.

Agents do not directly modify the user's schedule. They create `ScheduleChangeProposal` objects. The Governance Agent validates each proposal and decides whether to apply it automatically, ask the user, or reject it.

LLM responses are treated as reasoning input, not unchecked authority. Agents ask the selected LLM provider for JSON, validate/parse the response, and fall back to deterministic rules if the response is invalid. Hard safety rules such as unsafe sleep, overload, and impossible deadlines cannot be overridden by the LLM.

## Environment

Copy `.env.example` to `.env` only if you want to override local defaults. The default LLM provider is Ollama; mock providers remain available for deterministic offline testing.

Optional variables:

```text
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5-mini
VOICE_PROVIDER=mock
WHISPER_MODEL=whisper-1
```

Use `LLM_PROVIDER=mock` for deterministic offline testing, or switch to `openai`, `deepseek`, `claude`, or `gemini` when the corresponding API key is configured.

For real speech-to-text, set:

```text
VOICE_PROVIDER=whisper
OPENAI_API_KEY=your_openai_api_key
WHISPER_MODEL=whisper-1
```

Then upload audio to `POST /voice/transcribe`.

## Documentation

- `docs/architecture_blueprint.md`
- `docs/executive_summary.md`
- `docs/self_review.md`
- `docs/demo_script.md`
- `docs/research_and_technology_choices.md`
- `docs/validation_strategy.md`
- `docs/privacy_and_consent.md`
- `docs/data_retention_policy.md`
- `docs/non_functional_requirements.md`
- `docs/security_and_privacy.md`
- `docs/rag_quality_assurance.md`
- `docs/cost_resource_management.md`
- `docs/compliance_ethics.md`
