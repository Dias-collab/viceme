"""
POSITIVE TEST SCENARIOS — ViceMe Capstone
==========================================
These tests validate expected (happy-path) behavior of the multi-agent system.

Run only positive tests:
    pytest -m positive -v

Scenarios covered:
  P-01  All agents run and return traces
  P-02  KnowledgeAgent output flows into PlanningAgent (task delegation)
  P-03  Valid profile + schedule saved to DB
  P-04  Profile fields persisted correctly
  P-05  Life schedule contains required block categories
  P-06  Feasible goal scores >= 0.6 with low/medium overload risk
  P-07  Daily plan always has minimum / normal / overachievement tracks
  P-08  RAG returns cited knowledge sources
  P-09  Bad weather triggers indoor-recovery proposal (MCP context used)
  P-10  Daily reflection saves to personal memory
"""
from datetime import date
import json

import pytest

from app.db.models import LifeScheduleRecord, ProfileRecord
from app.db.session import SessionLocal, init_db
from app.memory.service import retrieve_personal_memory
from app.orchestrator.graph import run_goal_planning_graph
from app.orchestrator.graph import run_phase2_life_schedule_flow
from app.orchestrator.graph import run_daily_reflection_flow
from app.schemas.goal import Goal
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _profile_payload() -> dict:
    return {
        "display_name": "Aigerim",
        "age": 21,
        "city": "Almaty",
        "timezone": "Asia/Almaty",
        "work_status": "student",
        "occupation": "student",
    }


def _day_answers(goal: dict | None = None) -> dict:
    return {
        "user_id": "epam-user",
        "schedule_name": "EPAM acceptance",
        "sleep_start": "23:00",
        "sleep_end": "07:00",
        "work_start": "09:00",
        "work_end": "17:00",
        "commute_minutes_each_way": 20,
        "goal": goal or {"title": "Improve English speaking in three months", "why": "Career growth"},
        "busy_slots": ["09:00-12:00"],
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


def _run_epam_flow(goal: dict | None = None) -> dict:
    init_db()
    db = SessionLocal()
    try:
        return run_phase2_life_schedule_flow(_profile_payload(), _day_answers(goal), db)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# P-01  All agents run and return traces
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_goal_planning_graph_returns_agent_traces():
    """P-01: Orchestrator runs all required agents and returns a trace per agent."""
    goal = Goal(title="Improve study routine", why="Pass capstone", target_date=date(2026, 6, 1))
    traces = run_goal_planning_graph({"goal": goal.model_dump()})
    assert {trace["name"] for trace in traces} >= {"profile_agent", "feasibility_agent"}


# ---------------------------------------------------------------------------
# P-02  Task delegation: KnowledgeAgent output → PlanningAgent input
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_goal_planning_graph_passes_knowledge_to_planning_agent():
    """P-02: KnowledgeAgent RAG citations are passed to and used by PlanningAgent."""
    goal = Goal(title="Improve sleep recovery routine", why="Have more energy", target_date=date(2026, 6, 1))
    traces = run_goal_planning_graph({"goal": goal.model_dump(mode="json")})
    knowledge_trace = next(trace for trace in traces if trace["name"] == "knowledge_agent")
    knowledge_payload = json.loads(knowledge_trace["output"])
    planning_trace = next(trace for trace in traces if trace["name"] == "planning_agent")
    planning_payload = json.loads(planning_trace["output"])
    knowledge_sources = {citation["source"] for citation in knowledge_payload["citations"]}
    planning_sources = {item["source"] for item in planning_payload["used_knowledge"]}

    assert planning_payload["used_knowledge"]
    assert planning_sources == knowledge_sources
    assert any(source != "fallback" for source in planning_sources)


# ---------------------------------------------------------------------------
# P-03  Valid profile + schedule persisted to DB
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_valid_profile_creates_life_schedule():
    """P-03: A valid profile and schedule are created and saved to SQLite."""
    init_db()
    db = SessionLocal()
    try:
        result = run_phase2_life_schedule_flow(
            profile_input={
                "display_name": "Aigerim",
                "age": 21,
                "city": "Almaty",
                "timezone": "Asia/Almaty",
                "work_status": "student",
                "occupation": "student",
            },
            day_answers={
                "user_id": "user-positive",
                "schedule_name": "Positive flow",
                "sleep_start": "23:00",
                "sleep_end": "07:00",
                "work_start": "09:00",
                "work_end": "17:00",
                "commute_minutes_each_way": 20,
            },
            db=db,
        )

        assert result["schedule"]["weekday_blocks"]
        assert result["capacity"]["free_minutes"] > 0
        assert db.query(ProfileRecord).filter(ProfileRecord.id == result["profile_id"]).first()
        assert db.query(LifeScheduleRecord).filter(LifeScheduleRecord.id == result["schedule_id"]).first()
    finally:
        db.close()


# ---------------------------------------------------------------------------
# P-04  Profile fields persisted correctly
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_positive_profile_creation():
    """P-04: Profile display_name and ID are returned correctly after creation."""
    result = _run_epam_flow()

    assert result["profile"]["display_name"] == "Aigerim"
    assert result["profile_id"]


# ---------------------------------------------------------------------------
# P-05  Life schedule contains required block categories
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_positive_life_schedule_generation():
    """P-05: Generated life schedule always includes sleep, work, and commute blocks."""
    result = _run_epam_flow()

    categories = {block["category"] for block in result["schedule"]["weekday_blocks"]}
    assert {"sleep", "work", "commute"}.issubset(categories)


# ---------------------------------------------------------------------------
# P-06  Feasible goal scores correctly
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_positive_goal_feasibility():
    """P-06: A realistic goal gets feasibility_score >= 0.6 and low/medium overload risk."""
    result = _run_epam_flow()

    feasibility = result["vision"]["feasibility"]
    assert feasibility["feasibility_score"] >= 0.6
    assert feasibility["overload_risk"] in {"low", "medium"}
    assert "Goal is" in feasibility["recommendation"]


# ---------------------------------------------------------------------------
# P-07  Daily plan has all three effort tracks
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_positive_daily_plan_has_minimum_normal_overachievement():
    """P-07: Planning agent always returns minimum, normal, and overachievement daily tracks."""
    result = _run_epam_flow()

    daily_plan = result["planning"]["daily_plan"]
    assert daily_plan["minimum"]
    assert daily_plan["normal"]
    assert daily_plan["overachievement"]


# ---------------------------------------------------------------------------
# P-08  RAG returns cited knowledge sources
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_positive_rag_returns_citations():
    """P-08: KnowledgeAgent retrieves documents and returns source citations."""
    result = _run_epam_flow()

    assert result["knowledge"]["citations"]
    assert all("source" in citation for citation in result["knowledge"]["citations"])


# ---------------------------------------------------------------------------
# P-09  MCP weather context drives schedule change proposals
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_positive_weather_affects_plan():
    """P-09: Rain weather (from MCP context) triggers indoor-recovery plan and commute buffer proposal."""
    result = _run_epam_flow()

    normal_plan = " ".join(result["planning"]["daily_plan"]["normal"])
    assert "indoor recovery" in normal_plan.lower()
    assert any(proposal["change_type"] == "add_block" for proposal in result["planning"]["schedule_change_proposals"])


# ---------------------------------------------------------------------------
# P-10  Daily reflection saves to personal memory
# ---------------------------------------------------------------------------

@pytest.mark.positive
def test_positive_progress_updates_memory():
    """P-10: Daily reflection feedback is extracted and saved to personal memory (ChromaDB)."""
    init_db()
    db = SessionLocal()
    try:
        schedule = LifeSchedule(
            user_id="epam-user",
            schedule_name="EPAM schedule",
            timezone="Asia/Almaty",
            weekday_blocks=[
                ScheduleBlock(title="Work", category="work", start_time="09:00", end_time="17:00"),
            ],
        )
        result = run_daily_reflection_flow(
            life_schedule=schedule,
            feedback={
                "date": "2026-05-13",
                "completed_tasks": ["minimum"],
                "missed_tasks": ["evening study"],
                "energy_score": 2,
                "mood": "tired",
                "stress_score": 4,
                "sleep_quality": 2,
            },
            db=db,
        )
    finally:
        db.close()

    assert result["memory_persistence"]["saved"]
    assert retrieve_personal_memory("missed evening study low energy", top_k=1)[0]["source"] == "daily_reflection"
