# ViceMe Self Review

## Strengths

- Backend modules are separated by responsibility and use typed Pydantic schemas.
- Agent workflows use one shared `AgentState` instead of unrelated dictionaries.
- Planning receives context from previous agents, including RAG output from `KnowledgeAgent`.
- The project has deterministic mock providers, so it can run without external API keys.
- Personal memory is stored in SQLite and ChromaDB.
- EPAM-style positive and negative acceptance scenarios are covered by tests.
- Agent traces make workflow behavior visible during demo and debugging.

## Limitations

- Weather and city-activity context are fetched via a real MCP server (`mcp_weather_server.py`) using the official `mcp` library over stdio transport. The MCP server exposes two tools: `get_weather` (Open-Meteo API) and `get_city_activities` (sxodim.com scraping). Context Agent calls these tools through an MCP client; if the server is unavailable, it falls back to direct HTTP clients.
- Speech-to-text and Google Calendar integrations are MVP adapters or mocks.
- Local deterministic embeddings are useful for testing, but production retrieval would need stronger embedding models.
- The MVP is Streamlit-first. FastAPI routes exist and are tested, but they should be described as an optional backend boundary unless the API server is explicitly running in the demo.
- The Scheduler Service is optional in the MVP. It can be started separately or enabled with an environment flag, but production autonomy would need a managed worker process and monitoring.
- Life schedule blocks are stored as JSON for MVP simplicity; advanced analytics would benefit from full normalization.

## Risks

- Personalization quality depends on users consistently submitting reflection feedback.
- Health and sleep warnings are conservative planning hints, not medical advice.
- Real calendar integration requires careful OAuth, token storage, and privacy handling.

## Next Steps

- Add real Google Calendar OAuth flow in Streamlit and FastAPI.
- Add production-grade embedding provider configuration.
- Add authentication and user-level data isolation.
- Add Alembic migrations.
- Add a richer UI for reviewing and approving schedule change proposals.
- Add structured LLM output validation for non-mock providers.
