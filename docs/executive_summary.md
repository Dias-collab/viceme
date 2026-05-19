# Executive Summary — ViceMe

## Problem Statement

Most people fail to achieve their goals not because they lack motivation, but because their plans are unrealistic.
Generic productivity apps generate advice without knowing how much a user actually sleeps, when they work,
how long their commute is, or how their energy fluctuates across the day.
The result is plans that look reasonable on paper and collapse by Wednesday.

**ViceMe** addresses this directly: it builds goal plans around the real structure of a user's day,
not an idealized version of it.

---

## Project Objectives

1. Demonstrate a working multi-agent AI system where distinct agents collaborate to produce a single output.
2. Integrate retrieval-augmented generation (RAG) to ground planning advice in real knowledge, not hallucination.
3. Connect external data sources (weather, city events) via the Model Context Protocol (MCP).
4. Validate the system with automated positive and negative test scenarios.
5. Deliver an observable, explainable system — every agent decision is traceable.

---

## What the System Does

A user enters their profile (age, city, work hours, commute time, sleep schedule) and a goal
(e.g. "Improve English speaking in three months"). The system then:

1. **Generates a life schedule** — mapping every hour to sleep, work, commute, recovery, and free time.
2. **Scores feasibility** — determines whether the goal fits the available capacity, flags overload risk,
   and proposes a scope adjustment if the timeline is unrealistic.
3. **Retrieves relevant knowledge** — pulls planning principles from a curated knowledge base
   (habit formation, deep work, sleep recovery, SMART goals) using semantic search.
4. **Fetches live context via MCP** — calls a real MCP server to get weather and city activity data,
   which influence the plan (e.g. rain → indoor recovery option).
5. **Creates a structured plan** — three daily effort tracks: minimum, normal, and overachievement.
6. **Learns from feedback** — daily reflections update personal memory, which future plans reference.

The system never gives generic advice. Every output is tied to what the user's schedule actually allows.

---

## Key Technical Decisions

| Decision | Rationale |
|----------|-----------|
| Six-agent orchestration + deterministic services | Profile, schedule, capacity, auth, and persistence stay deterministic; Context, Feasibility, Knowledge, Planning, Reflection, and Governance handle reasoning and decisions |
| Shared `AgentState` object | All agents read from and write to one state; no hidden coupling between modules |
| LLM as reasoning layer, not controller | Hard safety rules (sleep < 6.5h → reject) cannot be overridden by the model |
| RAG over ChromaDB | Grounds planning advice in cited documents; reduces hallucination risk |
| MCP for external data | Weather and city activities fetched via the official Model Context Protocol over stdio |
| Mock LLM provider | System runs and passes all tests without any API key; deterministic for CI |
| Schedule change proposals | Agents propose changes, Governance Agent validates risk, user confirms high-risk ones |

---

## Results and Findings

- **164 automated tests pass** — covering agent orchestration, RAG retrieval, capacity calculation,
  safety guardrails, and error recovery.
- **10 positive scenarios** validate expected behavior end-to-end (profile → schedule → plan → memory).
- **9 negative scenarios** confirm the system handles impossible goals, unsafe schedules, prompt injection
  attempts, and external service failures without crashing.
- **MCP integration** is live: the weather server runs as a separate process and communicates
  via the Model Context Protocol; the ContextAgent calls it through an MCP client.
- The system degrades gracefully — if the MCP server is offline, the ContextAgent logs the error
  and the planning flow continues with a fallback.

---

## Business Value

ViceMe is relevant to any platform that wants to offer personalized coaching or productivity features:

- **Consumer apps** — turn a generic goal-setting screen into a capacity-aware planning engine.
- **HR / L&D platforms** — help employees set learning goals that fit their actual workload.
- **Health and wellness apps** — connect sleep, recovery, and goal capacity in one model.

The architecture is modular. Each agent (Feasibility, Knowledge, Planning, Reflection) can be replaced
or extended independently. The RAG knowledge base can be swapped for any domain corpus.
The MCP server can be extended with additional external tools.

---

## Lessons Learned

- **Capacity math matters more than LLM creativity.** The most useful insight the system produces
  (overload detection, safe sleep enforcement) comes from deterministic rules, not from the model.
  The LLM adds reasoning; the rules provide correctness.
- **Mock-first development works.** Building all agents with a mock LLM provider meant every
  orchestration bug was caught before touching any API. Real model integration required no structural changes.
- **MCP is straightforward to implement.** The official `mcp` Python library (FastMCP) reduced
  the server to ~30 lines. The harder part was the client-side async/subprocess wiring in Streamlit.
- **Fallback logic is not optional.** Every LLM call needed a deterministic fallback.
  Without it, a single bad JSON response would break the entire user flow.

---

## Potential Next Steps

- Replace mock Google Calendar with real OAuth flow and live free/busy data.
- Add a production-grade embedding model (OpenAI or Gemini embeddings) to improve RAG retrieval accuracy.
- Move from SQLite to PostgreSQL and add Alembic migrations for multi-user deployment.
- Add per-user authentication and data isolation.
- Extend the MCP server with additional tools: news feeds, task management APIs, fitness trackers.
- Deploy as two services: FastAPI backend + Streamlit frontend, with the MCP server as a sidecar.
