from app.agents.proposal_builder import ProposalBuilder


def test_proposal_builder_adds_goal_block_in_first_free_window():
    builder = ProposalBuilder(agent_name="planning_agent")

    proposals = builder.goal_block(
        context={
            "goal": {"title": "Build capstone MVP"},
            "life_schedule": {
                "flexible_windows": [
                    {"start_time": "19:10:00", "end_time": "21:00:00"},
                ]
            },
        },
        capacity_risk="low",
    )

    assert proposals[0]["change_type"] == "add_block"
    assert proposals[0]["agent_name"] == "planning_agent"
    assert proposals[0]["proposed_change"]["title"] == "Capstone focus block"
    assert proposals[0]["proposed_change"]["start_time"] == "19:10"
    assert proposals[0]["proposed_change"]["end_time"] == "19:45"


def test_proposal_builder_reduces_intensity_when_capacity_is_high_risk():
    builder = ProposalBuilder()

    proposals = builder.capacity_risk("high")
    proposal_types = {proposal["change_type"] for proposal in proposals}

    assert proposal_types == {"shorter_sessions", "extend_deadline", "lower_intensity"}
    assert any(proposal["proposed_change"].get("session_minutes") == 15 for proposal in proposals)
    assert any(proposal["requires_user_confirmation"] for proposal in proposals)


def test_proposal_builder_keeps_weather_and_calendar_as_governed_proposals():
    builder = ProposalBuilder()

    proposals = builder.context(
        weather={"condition": "rain"},
        calendar={"busy_slots": ["09:00-10:00"]},
    )
    proposal_types = {proposal["change_type"] for proposal in proposals}

    assert {"replace_activity", "add_block", "shorter_sessions"} <= proposal_types
    assert all(proposal["status"] == "proposed" for proposal in proposals)

