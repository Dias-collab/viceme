# ViceMe Executive Summary

ViceMe is a capstone prototype of a personal AI planning assistant. It helps a user turn a goal into a realistic plan by combining profile data, life schedule constraints, knowledge retrieval, weather, calendar availability, city context, and daily feedback.

The project is backend-first. The strongest part is the orchestrated agent workflow, not a static UI. A user can create a profile, generate a life schedule, submit a goal, receive feasibility analysis, see a structured plan, and later submit progress feedback that updates personal memory.

## MVP Capabilities

- Profile creation with required fields such as name, age, city, timezone, work status, and occupation.
- Life schedule generation with sleep, work, commute, rest, meal, free, goal, and custom blocks.
- Capacity calculation for sleep, work, commute, recovery, free time, and goal capacity.
- Goal feasibility scoring with overload risk and recommendation.
- ChromaDB-backed RAG with source citations.
- Knowledge-aware planning with minimum, normal, and overachievement daily options.
- Weather and city activities fetched via a real MCP server (`mcp_weather_server.py`) using the official MCP protocol over stdio transport; data flows into the Planning Agent's LLM prompt.
- Calendar-aware plan adjustments.
- Schedule change proposals with low-risk auto-apply and confirmation for higher risk.
- Daily reflection that saves progress logs and extracts behavioral memory.
- Voice upload route with mock speech-to-text support.
- Agent traces for demo visibility and debugging.

## Demo Value

ViceMe demonstrates how a multi-agent backend can go beyond generic chatbot output. It reasons over concrete user constraints, retrieves planning principles, adapts to context, tracks decisions, and learns from feedback.

The MVP is deterministic and local-friendly: SQLite stores structured data, ChromaDB stores knowledge and memory, mock providers avoid required API keys, and pytest validates the main EPAM positive and negative scenarios.
