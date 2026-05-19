# ViceMe Architecture Blueprint

## Positioning

ViceMe is a Streamlit-first capstone prototype with a backend-oriented architecture. The Streamlit UI currently calls Python backend services and orchestrator functions directly. FastAPI routes are included as an optional backend boundary for future API deployment and integration testing.

The product goal is realistic personal planning: profile, life schedule, external context, knowledge retrieval, personal memory, and daily reflection are combined into structured goal plans.

## MVP / Mocked / Future

MVP implemented:

- Deterministic Profile Service
- Deterministic Life Schedule Service
- Capacity Calculator
- Auth / Persistence Service
- Context Agent
- Feasibility Agent
- Knowledge Agent with ChromaDB RAG
- Planning Agent
- Reflection Agent
- Governance Agent
- SQLite save/load
- Agent traces
- Streamlit UI flow
- Optional FastAPI routes
- Optional Scheduler Service / Autonomous Runner

Mockable or configurable:

- LLM providers: Ollama by default, API adapters, and mock for tests
- Voice: mock by default, Whisper/OpenAI when configured
- Calendar: Google OAuth/freebusy when credentials and token exist, fallback for demo
- Weather and city activities: served via `mcp_weather_server.py` (FastMCP, stdio transport), which wraps Open-Meteo geocoding/forecast API and sxodim.com event scraping. Context Agent uses an MCP client (`app/mcp/mcp_client.py`) that spawns the server as a subprocess and communicates via the Model Context Protocol. Falls back to direct HTTP clients if the server is unavailable.

Future hardening:

- Streamlit and FastAPI should be deployed as separate services
- Scheduler should run as a managed worker
- Auth and secrets need production-grade handling
- Alembic migrations should replace lightweight SQLite schema updates

## Simplified Architecture

```mermaid
flowchart TD
    UI["Streamlit UI"] --> ORCH["Orchestrator"]
    API["Optional FastAPI Routes"] --> ORCH
    SCHED["Optional Scheduler Service"] --> ORCH

    ORCH --> PS["Profile Service<br/>deterministic validation"]
    ORCH --> LSS["Life Schedule Service<br/>deterministic blocks"]
    ORCH --> CAP["Capacity Calculator"]
    ORCH --> CA["Context Agent<br/>weather, calendar, city"]
    CA --> MCP["MCP Server<br/>mcp_weather_server.py<br/>stdio transport"]
    MCP --> OM["Open-Meteo API"]
    MCP --> SX["sxodim.com"]
    ORCH --> FA["Feasibility Agent<br/>goal realism and overload risk"]
    ORCH --> KA["Knowledge Agent<br/>planning RAG"]
    ORCH --> PLA["Planning Agent"]
    ORCH --> RA["Reflection Agent"]
    ORCH --> GA["Governance Agent<br/>proposal decisions"]

    ORCH --> MS["Memory Service<br/>personal patterns"]

    KA --> CHK["Knowledge Chroma"]
    MS --> CHP["Personal Memory Chroma"]
    ORCH --> DB["SQLite"]
    GA --> DB
```

## Simplified logic
Пользователь вводит цель
        │
        ▼
   Auth Modal → проверка user_id
        │
        ▼
  Goal Planning UI (3_goal_planning.py)
        │
        ▼
  POST /api/plans (FastAPI)
        │  guardrails + validation
        ▼
  orchestrator/graph.py ──── AgentState (общий контекст)
        │
        ├─ 1. ContextAgent    → читает профиль + расписание из DB
        │                     → запрашивает погоду через MCP
        │
        ├─ 2. KnowledgeAgent  → RAG поиск в ChromaDB
        │                     → возвращает top-3 принципа планирования
        │
        ├─ 3. PlanningAgent   → LLM (qwen3:0.6b / API)
        │                     → генерирует: today action + week + milestones
        │                     → safe_llm_json_call (fallback если JSON сломан)
        │
        ├─ 4. FeasibilityAgent → LLM → проверяет реалистичность
        │                      → capacity.py считает overload risk (без LLM)
        │
        ├─ 5. GovernanceAgent  → LLM → финальная валидация
        │                      → если план нарушает правила → reject
        │
        └─ 6. LifeScheduleAgent → LLM → раскладывает по временным блокам
                │
                ▼
        save_run_metrics → DB
        quota_tracker.record() → токены + стоимость
        TraceRecord → каждый агент залогирован
                │
                ▼
        Ответ → UI показывает план

## Layering

Deterministic Services:

1. Profile Service
2. Life Schedule Service
3. Capacity Calculator
4. Auth / Persistence Service

AI / Agent Layer:

1. Context Agent
2. Feasibility Agent
3. Knowledge Agent
4. Planning Agent
5. Reflection Agent
6. Governance Agent

## Context Separation

Context Agent collects external context only:

- weather
- calendar busy/free slots
- city activity recommendations

Knowledge Agent retrieves planning knowledge from RAG:

- SMART goals
- habits
- time blocking
- sleep and recovery

Memory Service retrieves personal historical context:

- missed evening tasks
- low-energy patterns
- preferred session styles
- stress and sleep constraints

## New Goal Flow

```text
Profile Service
-> Life Schedule Service
-> Capacity Calculator
-> Context Agent
-> Feasibility Agent
-> Memory Service
-> Knowledge Agent
-> Planning Agent
-> Governance Agent
-> Save traces and result
```

The Feasibility Agent is not an image or screenshot analysis agent. It evaluates whether a goal fits the user's schedule, capacity, sleep, and overload constraints.

## Daily Reflection Flow

```text
User feedback
-> Context Agent
-> Reflection Agent
-> Memory Service
-> Planning Agent
-> ScheduleChangeProposal
-> Governance Agent
-> Apply / Ask user / Reject
```

Reflection updates memory and can lead to tomorrow adjustments, but agents do not directly mutate the user's schedule.

## Governance Agent

Agents do not directly modify the user's schedule. They create `ScheduleChangeProposal` objects.

The Governance Agent validates each proposal and decides:

- apply automatically for low-risk valid changes;
- ask the user for medium or high-risk changes;
- reject invalid changes.

This is a core safety and explainability mechanism.

## LLM Reasoning Layer

The LLM is used as a reasoning layer inside selected agents:

- Feasibility Agent asks the LLM to explain goal realism, missing information, and scope changes.
- Knowledge Agent sends retrieved Chroma chunks to the LLM for source-grounded synthesis.
- Planning Agent asks the LLM to generate a personalized monthly, weekly, and daily plan from schedule, RAG, external context, feasibility, and memory.
- Reflection Agent asks the LLM to summarize feedback and propose behavioral patterns.

LLM output is parsed as JSON through `safe_llm_json_call`. If the model returns invalid JSON or fails, the agent uses deterministic fallback logic. Hard safety rules cannot be overridden by the LLM.

Each LLM call is added to agent traces with provider, model, latency, prompt preview, response preview, fallback status, error, and rough token estimate.

## AgentState

The shared state is implemented in `backend/app/orchestrator/state.py`. It carries:

```python
class AgentState(BaseModel):
    request_id: str
    user_profile: UserProfile | dict | None
    life_schedule: LifeSchedule | dict | None
    goal: Goal | dict | None
    context: dict
    knowledge: dict
    feasibility: dict | str | None
    vision: dict | str | None  # compatibility alias
    plan: dict
    feedback: Feedback | dict | None
    memory: dict
    schedule_change_proposals: list[dict]
    traces: list[dict]
    errors: list[dict]
```

The `vision` field remains as a compatibility alias; new traces and docs use `feasibility`.

## ScheduleChangeProposal

Implemented in `backend/app/orchestrator/schedule_changes.py`:

```python
class ScheduleChangeProposal(BaseModel):
    agent_name: str
    change_type: Literal[
        "add_block", "update_block", "remove_block",
        "shorter_sessions", "extend_deadline",
        "lower_intensity", "replace_activity"
    ]
    target_block_id: str | None
    proposed_change: dict
    reason: str
    confidence: float
    risk_level: Literal["low", "medium", "high"]
    requires_user_confirmation: bool
    status: Literal["proposed", "validated", "applied", "rejected"]
```

## Persistence

SQLite stores profiles, goals, life schedules, feedback, progress logs, behavior memories, memory graph nodes and edges, and agent traces. ChromaDB stores planning knowledge and personal memory observations.




