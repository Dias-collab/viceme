from datetime import time

from app.orchestrator.schedule_changes import (
    ScheduleChangeProposal,
    add_block,
    apply_low_risk_proposal,
    create_proposal,
    reject_invalid_proposal,
    remove_block,
    validate_proposal,
)
from app.agents.governance_agent import GovernanceAgent
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def test_add_and_remove_block():
    schedule = LifeSchedule(user_id="user-1", schedule_name="Tuesday", timezone="Asia/Almaty")
    block = ScheduleBlock(title="Workout", category="routine", start_time=time(7), end_time=time(8))
    updated = add_block(schedule, block)
    assert len(updated.weekday_blocks) == 1
    assert remove_block(updated, "Workout").weekday_blocks == []


def test_create_and_validate_add_block_proposal():
    schedule = LifeSchedule(user_id="user-1", schedule_name="Tuesday", timezone="Asia/Almaty")
    proposal = create_proposal(
        agent_name="life_schedule_agent",
        change_type="add_block",
        proposed_change={
            "title": "Recovery",
            "category": "rest",
            "start_time": "18:00",
            "end_time": "18:30",
            "is_fixed": True,
        },
        reason="Add recovery block after work.",
        confidence=0.82,
    )

    validated = validate_proposal(schedule, proposal)

    assert isinstance(validated, ScheduleChangeProposal)
    assert validated.status == "validated"
    assert not validated.requires_user_confirmation


def test_apply_low_risk_add_block_proposal():
    schedule = LifeSchedule(user_id="user-1", schedule_name="Tuesday", timezone="Asia/Almaty")
    proposal = create_proposal(
        agent_name="life_schedule_agent",
        change_type="add_block",
        proposed_change={
            "title": "Recovery",
            "category": "rest",
            "start_time": "18:00",
            "end_time": "18:30",
        },
        reason="Add recovery block after work.",
        confidence=0.9,
        risk_level="low",
    )

    updated, applied = apply_low_risk_proposal(schedule, proposal)

    assert applied.status == "applied"
    assert updated.weekday_blocks[0].title == "Recovery"


def test_does_not_apply_medium_risk_without_confirmation():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Tuesday",
        timezone="Asia/Almaty",
        weekday_blocks=[ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17))],
    )
    proposal = create_proposal(
        agent_name="life_schedule_agent",
        change_type="remove_block",
        target_block_id="Work",
        proposed_change={},
        reason="Work block may conflict with goal planning.",
        confidence=0.7,
        risk_level="medium",
    )

    updated, result = apply_low_risk_proposal(schedule, proposal)

    assert result.status == "validated"
    assert updated == schedule


def test_high_risk_proposal_requires_confirmation():
    proposal = create_proposal(
        agent_name="life_schedule_agent",
        change_type="remove_block",
        target_block_id="Work",
        proposed_change={},
        reason="Removing work changes fixed commitments.",
        confidence=0.75,
        risk_level="high",
    )

    assert proposal.requires_user_confirmation


def test_reject_invalid_proposal():
    schedule = LifeSchedule(user_id="user-1", schedule_name="Tuesday", timezone="Asia/Almaty")
    proposal = create_proposal(
        agent_name="life_schedule_agent",
        change_type="add_block",
        proposed_change={
            "title": "Bad category",
            "category": "exercise",
            "start_time": "18:00",
            "end_time": "18:30",
        },
        reason="Invalid category should be rejected.",
        confidence=0.5,
    )

    rejected = reject_invalid_proposal(schedule, proposal)

    assert rejected.status == "rejected"


def test_governance_agent_applies_low_risk_and_audits_decision():
    schedule = LifeSchedule(user_id="user-1", schedule_name="Tuesday", timezone="Asia/Almaty")
    proposal = create_proposal(
        agent_name="planning_agent",
        change_type="add_block",
        proposed_change={
            "title": "Focus",
            "category": "goal",
            "start_time": "20:00",
            "end_time": "20:30",
        },
        reason="Fits a free evening window.",
        confidence=0.8,
        risk_level="low",
    )

    decision = GovernanceAgent().review_proposal(schedule, proposal)

    assert decision.decision == "applied"
    assert decision.proposal.status == "applied"
    assert decision.audit_decision["agent_name"] == "governance_agent"


def test_governance_agent_requires_confirmation_for_high_risk():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Tuesday",
        timezone="Asia/Almaty",
        weekday_blocks=[ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17))],
    )
    proposal = create_proposal(
        agent_name="planning_agent",
        change_type="remove_block",
        target_block_id="Work",
        proposed_change={},
        reason="Remove work to create time.",
        confidence=0.5,
        risk_level="high",
    )

    decision = GovernanceAgent().review_proposal(schedule, proposal)

    assert decision.decision == "ask_user"
    assert decision.schedule == schedule
