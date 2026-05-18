from datetime import date
import json

from app.db.models import LifeScheduleRecord, ProfileRecord
from app.db.session import SessionLocal, init_db
from app.memory.service import retrieve_personal_memory
from app.orchestrator.graph import run_goal_planning_graph
from app.orchestrator.graph import run_phase2_life_schedule_flow
from app.orchestrator.graph import run_daily_reflection_flow
from app.schemas.goal import Goal
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def test_goal_planning_graph_returns_agent_traces():
    goal = Goal(title="Improve study routine", why="Pass capstone", target_date=date(2026, 6, 1))
    traces = run_goal_planning_graph({"goal": goal.model_dump()})
    assert {trace["name"] for trace in traces} >= {"profile_agent", "feasibility_agent"}


def test_goal_planning_graph_passes_knowledge_to_planning_agent():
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


def test_valid_profile_creates_life_schedule():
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


def test_positive_profile_creation():
    result = _run_epam_flow()

    assert result["profile"]["display_name"] == "Aigerim"
    assert result["profile_id"]


def test_positive_life_schedule_generation():
    result = _run_epam_flow()

    categories = {block["category"] for block in result["schedule"]["weekday_blocks"]}
    assert {"sleep", "work", "commute"}.issubset(categories)


def test_positive_goal_feasibility():
    result = _run_epam_flow()

    feasibility = result["vision"]["feasibility"]
    assert feasibility["feasibility_score"] >= 0.6
    assert feasibility["overload_risk"] in {"low", "medium"}
    assert "Goal is" in feasibility["recommendation"]


def test_positive_daily_plan_has_minimum_normal_overachievement():
    result = _run_epam_flow()

    daily_plan = result["planning"]["daily_plan"]
    assert daily_plan["minimum"]
    assert daily_plan["normal"]
    assert daily_plan["overachievement"]


def test_positive_rag_returns_citations():
    result = _run_epam_flow()

    assert result["knowledge"]["citations"]
    assert all("source" in citation for citation in result["knowledge"]["citations"])


def test_positive_weather_affects_plan():
    result = _run_epam_flow()

    normal_plan = " ".join(result["planning"]["daily_plan"]["normal"])
    assert "indoor recovery" in normal_plan.lower()
    assert any(proposal["change_type"] == "add_block" for proposal in result["planning"]["schedule_change_proposals"])


def test_positive_progress_updates_memory():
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
