# Research and Technology Choices

## FastAPI

FastAPI was selected for the backend because it gives strong request validation, automatic OpenAPI documentation, easy testing through `TestClient`, and native support for file uploads used by the voice endpoint.

## Pydantic

Pydantic is used for all domain and API contracts. This keeps profile, schedule, goal, plan, feedback, memory, agent, and voice data explicit and easy to validate.

## SQLite and SQLAlchemy

SQLite is enough for a local capstone demo and requires no database server. SQLAlchemy keeps persistence logic close to production patterns and avoids tying business logic directly to SQL strings.

## ChromaDB

ChromaDB is used for knowledge retrieval and personal memory retrieval. It supports the RAG requirement while remaining simple to run locally. The current embeddings are deterministic for reproducible tests; a production version can replace them behind the same abstraction.

## Agent Workflow

The backend uses specialized agents rather than one large function:

- Profile Agent validates and normalizes profile data.
- Life Schedule Agent creates schedule blocks and warnings.
- Context Agent gathers weather, city, and calendar context.
- Feasibility Agent scores goal realism, capacity fit, and overload risk.
- Knowledge Agent retrieves citations from Chroma.
- Planning Agent builds structured plans and schedule proposals.
- Reflection Agent analyzes progress and creates memory updates.

The orchestrator passes a shared `AgentState` through the workflow. The older code field `vision` remains as a compatibility alias, but the demo-facing agent is Feasibility Agent because it does not analyze images.

## Mock Providers

Mock LLM, mock voice, and mock MCP-style clients are intentional. They allow the project to pass tests and run demos without paid API keys, while keeping interfaces ready for real OpenAI, Whisper, Google Calendar, weather, and web search integrations.

## Streamlit

Streamlit was selected as a fast demo UI. The current MVP is Streamlit-first: Streamlit calls backend Python services and orchestrator functions directly. FastAPI routes exist as an optional backend boundary for future API deployment and integration testing.

## Pytest

Pytest validates positive flows, negative flows, RAG quality, guardrails, memory, voice, calendar behavior, and orchestration.
