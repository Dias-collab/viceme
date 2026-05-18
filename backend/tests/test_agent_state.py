from app.orchestrator.state import AgentState, ViceMeState


def test_agent_state_has_common_fields_and_helpers():
    state = AgentState(goal={"title": "Improve sleep"})

    state.add_trace({"name": "knowledge_agent", "output": "{}"})
    state.add_error("knowledge_agent", "temporary retrieval issue")
    state.add_schedule_change_proposal({"change_type": "add_block"})

    context = state.to_agent_context()

    assert state.request_id
    assert context["goal"] == {"title": "Improve sleep"}
    assert context["traces"][0]["name"] == "knowledge_agent"
    assert context["errors"][0]["source"] == "knowledge_agent"
    assert context["schedule_change_proposals"][0]["change_type"] == "add_block"


def test_viceme_state_alias_keeps_compatibility():
    state = ViceMeState()

    assert isinstance(state, AgentState)
