from datetime import time
import json

from app.db.session import SessionLocal, init_db
from app.agents.context_agent import ContextAgent
from app.db.models import BehaviorMemoryRecord, MemoryEdgeRecord, MemoryNodeRecord, ProgressLogRecord
from app.orchestrator.graph import run_daily_reflection_flow, run_schedule_update_flow
from app.orchestrator.graph import run_new_goal_flow
from app.orchestrator.schedule_changes import create_proposal
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def _profile_payload() -> dict:
    return {
        "display_name": "Aigerim",
        "age": 21,
        "city": "Almaty",
        "timezone": "Asia/Almaty",
        "work_status": "student",
        "occupation": "student",
    }


def _day_answers(goal_capacity: str = "normal") -> dict:
    answers = {
        "user_id": "workflow-user",
        "schedule_name": "Workflow schedule",
        "sleep_start": "23:00",
        "sleep_end": "07:00",
        "work_start": "09:00",
        "work_end": "17:00",
        "commute_minutes_each_way": 20,
        "goal": {"title": "Improve study routine", "why": "Pass exams"},
        "weather": {
            "city": "Almaty",
            "date": "2026-05-12",
            "condition": "rain",
            "temperature_c": 14,
            "wind_kph": 12,
            "recommendation": "Prefer indoor recovery or commute buffer.",
            "source": "test_weather",
        },
    }
    if goal_capacity == "low":
        answers.update(
            {
                "sleep_start": "01:00",
                "sleep_end": "05:00",
                "work_start": "06:00",
                "work_end": "23:00",
                "required_rest_buffer_minutes": 180,
            }
        )
    return answers


def _run_new_goal(day_answers: dict | None = None) -> dict:
    init_db()
    db = SessionLocal()
    try:
        return run_new_goal_flow(
            profile_input=_profile_payload(),
            day_answers=day_answers or _day_answers(),
            db=db,
        )
    finally:
        db.close()


def _schedule() -> LifeSchedule:
    return LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17)),
        ],
    )


def test_daily_reflection_flow_runs_only_reflection_path_and_creates_proposal():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17)),
        ],
    )

    result = run_daily_reflection_flow(
        life_schedule=schedule,
        feedback={"rating": 2, "note": "I felt tired after work."},
        goal={"title": "Study more consistently"},
    )

    trace_names = {trace["name"] for trace in result["agent_traces"]}
    assert trace_names == {"context_agent", "reflection_agent", "planning_agent"}
    assert result["schedule_change_proposals"][0]["status"] == "applied"
    assert any(block["category"] == "rest" for block in result["schedule"]["weekday_blocks"])


def test_new_goal_flow_runs_all_required_agents():
    result = _run_new_goal()

    assert [trace["name"] for trace in result["agent_traces"]] == [
        "profile_agent",
        "life_schedule_agent",
        "context_agent",
        "feasibility_agent",
        "knowledge_agent",
        "planning_agent",
    ]
    ai_agent_names = {"context_agent", "feasibility_agent", "knowledge_agent", "planning_agent"}
    assert ai_agent_names.issubset({trace["name"] for trace in result["agent_traces"]})


def test_planning_agent_receives_knowledge_context():
    result = _run_new_goal()
    planning_trace = next(trace for trace in result["agent_traces"] if trace["name"] == "planning_agent")
    planning_payload = json.loads(planning_trace["output"])

    assert planning_payload["received"]["knowledge"]
    assert planning_payload["used_knowledge"]


def test_reflection_creates_schedule_change_proposal():
    result = run_daily_reflection_flow(
        life_schedule=_schedule(),
        feedback={
            "completed_tasks": ["minimum review"],
            "missed_tasks": ["normal session", "stretch task"],
            "energy_score": 2,
            "mood": "tired",
            "notes": "Only minimum got done.",
        },
        plan={"today": "study"},
        previous_memory={"pattern": "evening fatigue"},
    )

    assert result["reflection"]["schedule_change_proposals"]
    assert result["schedule_change_proposals"]


def test_low_risk_proposal_auto_applied():
    proposal = create_proposal(
        agent_name="reflection_agent",
        change_type="add_block",
        proposed_change={
            "title": "Recovery",
            "category": "rest",
            "start_time": "18:00",
            "end_time": "18:30",
        },
        reason="Protect recovery.",
        confidence=0.8,
        risk_level="low",
    )

    result = run_schedule_update_flow(_schedule(), proposal)

    assert result["action"] == "applied"
    assert result["decision_log"][0]["decision"] == "applied"
    assert result["governance"]["agent_name"] == "governance_agent"


def test_high_risk_proposal_requires_confirmation():
    proposal = create_proposal(
        agent_name="planning_agent",
        change_type="remove_block",
        target_block_id="Work",
        proposed_change={},
        reason="Remove fixed work block.",
        confidence=0.6,
        risk_level="high",
    )

    result = run_schedule_update_flow(_schedule(), proposal)

    assert result["action"] == "ask_user"
    assert result["decision_log"][0]["decision"] == "ask_user"


def test_orchestrator_collects_traces():
    result = _run_new_goal()

    assert len(result["agent_traces"]) >= 6
    assert all({"agent_name", "input_summary", "output_summary", "status", "created_at"} <= set(trace) for trace in result["agent_traces"])


def test_agent_flow_handles_failed_context_agent(monkeypatch):
    def fail_context_agent(self, context):
        raise RuntimeError("context service unavailable")

    monkeypatch.setattr(ContextAgent, "run", fail_context_agent)

    result = _run_new_goal()
    context_trace = next(trace for trace in result["agent_traces"] if trace["name"] == "context_agent")

    assert context_trace["status"] == "error"
    assert context_trace["error"] == "context service unavailable"
    assert result["errors"] == [{"source": "context_agent", "message": "context service unavailable"}]
    assert any(trace["name"] == "planning_agent" for trace in result["agent_traces"])


def test_context_agent_collects_weather_city_calendar_and_proposals():
    result = _run_new_goal(
        {
            **_day_answers(),
            "date": "2026-05-12",
            "busy_slots": ["09:00-12:00", "14:00-15:00"],
        }
    )
    context_trace = next(trace for trace in result["agent_traces"] if trace["name"] == "context_agent")
    context_payload = json.loads(context_trace["output"])

    assert set(context_payload) == {
        "weather",
        "city_recommendations",
        "calendar",
        "context_warnings",
        "schedule_change_proposals",
    }
    assert context_payload["weather"]["condition"] == "rain"
    assert context_payload["city_recommendations"]
    assert context_payload["calendar"]["busy_slots"] == ["09:00-12:00", "14:00-15:00"]
    assert context_payload["schedule_change_proposals"]


def test_planning_agent_uses_context_for_weather_calendar_and_city_recommendation():
    result = _run_new_goal(
        {
            **_day_answers(),
            "date": "2026-05-12",
            "busy_slots": ["09:00-12:00", "14:00-15:00"],
        }
    )
    planning = result["planning"]

    daily_text = " ".join(planning["daily_plan"]["minimum"] + planning["daily_plan"]["normal"])
    assert "Avoid calendar busy slots: 09:00-12:00, 14:00-15:00" in daily_text
    assert "Use indoor recovery instead of outdoor rest" in daily_text
    assert "Optional recovery/learning activity:" in daily_text
    assert any(proposal["change_type"] == "add_block" for proposal in planning["schedule_change_proposals"])
    assert any(proposal["change_type"] == "replace_activity" for proposal in planning["schedule_change_proposals"])


def test_new_goal_flow_passes_previous_agent_outputs_to_next_agents():
    init_db()
    db = SessionLocal()
    try:
        result = run_new_goal_flow(
            profile_input={
                "display_name": "Aigerim",
                "age": 21,
                "city": "Almaty",
                "timezone": "Asia/Almaty",
                "work_status": "student",
                "occupation": "student",
            },
            day_answers={
                "user_id": "user-context",
                "schedule_name": "Context passing",
                "sleep_start": "01:00",
                "sleep_end": "06:00",
                "work_start": "09:00",
                "work_end": "17:00",
                "goal": {"title": "Improve study routine", "why": "Pass exams"},
            },
            db=db,
        )
    finally:
        db.close()

    traces = {trace["name"]: json.loads(trace["output"]) for trace in result["agent_traces"] if trace["output"].startswith("{")}

    assert traces["feasibility_agent"]["received"] == {
        "profile": True,
        "life_schedule": True,
        "context": True,
    }
    assert traces["knowledge_agent"]["received"]["goal"]
    assert traces["knowledge_agent"]["received"]["profile"]
    assert traces["knowledge_agent"]["received"]["life_schedule"]
    assert "Sleep duration is below recommended minimum." in traces["knowledge_agent"]["received"]["vision_warnings"]
    assert traces["planning_agent"]["received"] == {
        "goal": True,
        "profile": True,
        "life_schedule": True,
        "context": True,
        "knowledge": True,
        "feasibility": True,
        "vision": True,
    }
    assert set(result["planning"]) >= {
        "monthly_plan",
        "weekly_plan",
        "daily_plan",
        "used_knowledge",
        "capacity_risk",
        "schedule_change_proposals",
    }
    assert result["proposal_decisions"]
    assert {"latency_ms", "status", "error", "tokens_estimated", "created_at"}.issubset(result["agent_traces"][0])


def test_daily_reflection_flow_passes_plan_feedback_schedule_and_memory():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17)),
        ],
    )

    result = run_daily_reflection_flow(
        life_schedule=schedule,
        feedback={"rating": 3, "note": "Plan was too dense."},
        goal={"title": "Study"},
        plan={"today": "Two study blocks"},
        previous_memory={"last_warning": "low energy after work"},
    )

    assert result["reflection"]["received"] == {
        "plan": True,
        "progress_feedback": True,
        "life_schedule": True,
        "previous_memory": True,
    }
    assert set(result["reflection"]) >= {
        "adherence_score",
        "overload_signal",
        "memory_updates",
        "schedule_change_proposals",
        "tomorrow_adjustment",
    }
    assert any(decision["decision"] == "applied" for decision in result["proposal_decisions"])
    assert any(decision["decision"] == "ask_user" for decision in result["proposal_decisions"])


def test_daily_reflection_flow_saves_memory_to_db_and_chroma():
    init_db()
    db = SessionLocal()
    try:
        result = run_daily_reflection_flow(
            life_schedule=_schedule(),
            feedback={
                "date": "2026-05-13",
                "completed_tasks": ["minimum"],
                "missed_tasks": ["evening study"],
                "energy_score": 2,
                "mood": "tired",
                "stress_score": 4,
                "sleep_quality": 2,
                "notes": "Missed evening study.",
            },
            plan={"today": "study"},
            previous_memory={"pattern": "low energy after work"},
            db=db,
        )

        persistence = result["memory_persistence"]
        assert persistence["saved"]
        assert db.query(ProgressLogRecord).filter_by(id=persistence["progress_log_id"]).first()
        assert db.query(BehaviorMemoryRecord).filter(BehaviorMemoryRecord.id.in_(persistence["behavior_memory_ids"])).count()
        assert db.query(MemoryNodeRecord).count() >= 2
        assert db.query(MemoryEdgeRecord).filter(MemoryEdgeRecord.id.in_(persistence["memory_edge_ids"])).count()
        assert persistence["chroma_upserts"]
        assert result["reflection"]["memory_updates"][0]["source"] == "daily_reflection"
        assert result["reflection"]["memory_edges"][0]["relation_type"] == "correlates_with"
    finally:
        db.close()


def test_schedule_update_flow_applies_low_risk_proposal():
    schedule = LifeSchedule(user_id="user-1", schedule_name="Default", timezone="Asia/Almaty")
    proposal = create_proposal(
        agent_name="life_schedule_agent",
        change_type="add_block",
        proposed_change={
            "title": "Recovery",
            "category": "rest",
            "start_time": "18:00",
            "end_time": "18:30",
        },
        reason="Protect rest.",
        confidence=0.8,
        risk_level="low",
    )

    result = run_schedule_update_flow(schedule, proposal)

    assert result["action"] == "applied"
    assert result["proposal"]["status"] == "applied"
    assert result["schedule"]["weekday_blocks"][0]["title"] == "Recovery"


def test_schedule_update_flow_asks_user_for_high_risk_proposal():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17)),
        ],
    )
    proposal = create_proposal(
        agent_name="planning_agent",
        change_type="remove_block",
        target_block_id="Work",
        proposed_change={},
        reason="Remove work to create more goal time.",
        confidence=0.6,
        risk_level="high",
    )

    result = run_schedule_update_flow(schedule, proposal)

    assert result["action"] == "ask_user"
    assert result["proposal"]["status"] == "validated"
    assert result["schedule"]["weekday_blocks"][0]["title"] == "Work"


def test_schedule_update_flow_rejects_invalid_proposal():
    schedule = LifeSchedule(user_id="user-1", schedule_name="Default", timezone="Asia/Almaty")
    proposal = create_proposal(
        agent_name="planning_agent",
        change_type="add_block",
        proposed_change={
            "title": "Bad block",
            "category": "invalid",
            "start_time": "18:00",
            "end_time": "18:30",
        },
        reason="Invalid category should not apply.",
        confidence=0.4,
        risk_level="low",
    )

    result = run_schedule_update_flow(schedule, proposal)

    assert result["action"] == "rejected"
    assert result["proposal"]["status"] == "rejected"
    assert result["schedule"]["weekday_blocks"] == []
