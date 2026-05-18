from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
import requests

from app.agents.planning_agent import PlanningAgent
from app.db.session import SessionLocal, init_db
from app.llm.mock_provider import MockProvider
from app.llm.ollama_provider import OllamaProvider
from app.orchestrator.graph import run_daily_reflection_flow, run_new_goal_flow
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def _profile() -> dict:
    return {
        "display_name": "Dias",
        "age": 21,
        "city": "Almaty",
        "timezone": "Asia/Almaty",
        "work_status": "Project manager / Developer",
        "occupation": "Project manager / Developer",
        "preferences": {
            "energy_pattern": "Morning focus",
            "low_energy_window": "After work",
            "session_length": 35,
            "recovery_need": "High",
            "workload": "High",
        },
    }


def _goal_day_answers(user_id: str, goal_title: str = "Finish capstone project and record demo video in 7 days") -> dict:
    return {
        "user_id": user_id,
        "schedule_name": "Product evidence schedule",
        "sleep_start": "23:30",
        "sleep_end": "07:00",
        "work_start": "09:00",
        "work_end": "18:00",
        "commute_minutes_each_way": 60,
        "breakfast_start": "07:30",
        "breakfast_end": "08:00",
        "recovery_start": "21:30",
        "recovery_end": "22:30",
        "required_rest_buffer_minutes": 60,
        "goal": {
            "title": goal_title,
            "why": "app runs locally\ntests pass\nREADME complete\nvideo recorded\nsubmission txt prepared",
            "minimum_acceptable_result": "working demo\nbasic tests\nREADME\nvideo link",
            "status": "balanced",
            "target_date": (date.today() + timedelta(days=7)).isoformat(),
        },
    }


def _reflection_schedule(user_id: str) -> LifeSchedule:
    return LifeSchedule(
        user_id=user_id,
        schedule_name="Product evidence reflection schedule",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time="09:00", end_time="18:00", is_fixed=True),
            ScheduleBlock(title="Capstone", category="goal", start_time="20:00", end_time="20:35", is_fixed=False),
            ScheduleBlock(title="Review", category="goal", start_time="22:00", end_time="22:15", is_fixed=False),
            ScheduleBlock(title="Sleep", category="sleep", start_time="23:30", end_time="07:00", is_fixed=True),
        ],
        flexible_windows=[
            ScheduleBlock(title="Evening window", category="free", start_time="20:00", end_time="20:35", is_fixed=False),
            ScheduleBlock(title="Review window", category="free", start_time="22:00", end_time="22:15", is_fixed=False),
        ],
        total_sleep_minutes=450,
        total_work_minutes=540,
        total_free_minutes=50,
    )


def _bad_checkin_feedback(day: int = 18) -> dict:
    return {
        "date": f"2026-05-{day}",
        "completed_tasks": ["fixed sidebar", "reviewed profile page"],
        "missed_tasks": ["did not update goals page", "did not write README"],
        "energy_score": 2,
        "mood": "tired",
        "stress_score": 4,
        "sleep_quality": 2,
        "notes": "After work I was tired. Evening deep work was harder than expected.",
    }


@pytest.mark.smoke
def test_product_smoke_app_flow_is_alive():
    init_db()
    db = SessionLocal()
    try:
        goal_result = run_new_goal_flow(_profile(), _goal_day_answers("product-smoke-user"), db)
        reflection_result = run_daily_reflection_flow(
            life_schedule=LifeSchedule.model_validate(goal_result["schedule"]),
            feedback=_bad_checkin_feedback(),
            goal=goal_result["schedule"],
            plan=goal_result["planning"],
            db=db,
        )
    finally:
        db.close()

    assert goal_result["profile_id"]
    assert goal_result["schedule_id"]
    assert goal_result["planning"]["daily_plan"]["minimum"]
    assert goal_result["agent_traces"]
    assert reflection_result["memory_persistence"]["saved"]
    assert reflection_result["reflection"]["memory_updates"]


@pytest.mark.golden_path
def test_product_golden_path_new_user_to_memory_adaptation():
    init_db()
    db = SessionLocal()
    try:
        goal_result = run_new_goal_flow(_profile(), _goal_day_answers("product-golden-user"), db)
        reflection_result = run_daily_reflection_flow(
            life_schedule=_reflection_schedule("product-golden-user"),
            feedback=_bad_checkin_feedback(),
            goal={"title": "Finish capstone project and record demo video in 7 days"},
            plan=goal_result["planning"],
            db=db,
        )
    finally:
        db.close()

    assert goal_result["planning"]["daily_plan"]["minimum"]
    assert goal_result["warnings"]
    assert any(p["change_type"] == "add_block" for p in goal_result["planning"]["schedule_change_proposals"])
    assert any(trace["agent_name"] == "planning_agent" for trace in goal_result["agent_traces"])
    assert reflection_result["reflection"]["overload_level"] == "high"
    assert "25-35 minute block" in reflection_result["reflection"]["tomorrow_adjustment"]


@pytest.mark.real_llm
def test_product_real_qwen_provider_smoke_and_differs_from_mock():
    model = _available_qwen_model()
    provider = OllamaProvider(model=model, timeout_seconds=20)
    prompt = (
        "Return one short JSON object only: "
        '{"provider":"qwen","mode":"local","note":"local reasoning"}'
    )
    try:
        response = provider.complete(prompt)
    except requests.RequestException as exc:
        pytest.skip(f"Local Qwen generation did not complete: {exc}")

    mock_response = MockProvider().complete(prompt)

    assert provider.provider_name == "ollama"
    assert provider.model_name == model
    assert response.strip()
    assert response != mock_response


@pytest.mark.usefulness
def test_product_user_usefulness_capstone_plan_has_action_warning_sources_and_proposal():
    init_db()
    db = SessionLocal()
    try:
        result = run_new_goal_flow(_profile(), _goal_day_answers("product-usefulness-user"), db)
    finally:
        db.close()

    plan_text = json.dumps(result["planning"], ensure_ascii=False).lower()
    blocks = result["schedule"]["weekday_blocks"]
    proposals = result["planning"]["schedule_change_proposals"]

    assert result["planning"]["daily_plan"]["minimum"]
    assert result["planning"]["weekly_plan"]
    assert result["warnings"] or result["planning"]["risks"]
    assert proposals
    assert result["knowledge"]["citations"]
    assert result["planning"]["why_this_plan"]
    assert "20:00" in plan_text or "35" in plan_text or "focus" in plan_text
    assert all(not (block["category"] == "goal" and "09:00" <= block["start_time"] < "18:00") for block in blocks)


@pytest.mark.memory_influence
def test_product_memory_influence_evening_study_warning():
    user_id = "product-memory-user"
    init_db()
    db = SessionLocal()
    try:
        for offset in range(3):
            run_daily_reflection_flow(
                life_schedule=_reflection_schedule(user_id),
                feedback=_bad_checkin_feedback(18 + offset),
                goal={"title": "Evening study"},
                plan={"today_plan": "20:00-21:00 study"},
                db=db,
            )
        result = run_new_goal_flow(
            _profile(),
            _goal_day_answers(user_id, goal_title="Study 1 hour every evening"),
            db,
        )
    finally:
        db.close()

    plan_text = json.dumps(result["planning"], ensure_ascii=False)
    assert result["personal_memory"]
    assert "Based on previous reflections, evening study blocks have a high miss risk" in plan_text
    assert "shorter sessions or earlier time" in plan_text


def _available_qwen_model() -> str:
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=2)
        response.raise_for_status()
    except requests.RequestException as exc:
        pytest.skip(f"Ollama is not reachable: {exc}")
    models = [item.get("name", "") for item in response.json().get("models", [])]
    for model in models:
        if "qwen" in model.lower():
            return model
    pytest.skip("No local Qwen model found in Ollama.")
