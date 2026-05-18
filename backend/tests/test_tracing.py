from app.orchestrator.state import AgentState


def test_agent_trace_contains_llm_metadata():
    state = AgentState(context={"trigger_type": "new_goal_submitted"})

    state.add_trace(
        {
            "name": "planning_agent",
            "output": '{"summary": "ok"}',
            "llm_trace": {
                "llm_used": True,
                "provider": "ollama",
                "model": "qwen3:4b",
                "latency_ms": 1840,
                "prompt_preview": "You are VICEME Planning Agent",
                "response_preview": '{"summary": "ok"}',
                "fallback_used": False,
            },
        }
    )

    trace = state.traces[0]
    assert trace["llm_used"] is True
    assert trace["llm_provider"] == "ollama"
    assert trace["llm_model"] == "qwen3:4b"
    assert trace["llm_latency_ms"] == 1840
    assert trace["llm_prompt_preview"].startswith("You are VICEME")
    assert trace["llm_response_preview"] == '{"summary": "ok"}'
