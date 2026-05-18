import json

from app.agents.planning_agent import PlanningAgent
from app.db.session import SessionLocal, init_db
from app.llm.base import LLMProvider
from app.llm.mock_provider import MockProvider
from app.orchestrator.graph import run_daily_reflection_flow, run_new_goal_flow
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def _schedule(user_id: str) -> LifeSchedule:
    return LifeSchedule(
        user_id=user_id,
        schedule_name="Memory influence schedule",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time="09:00", end_time="18:00", is_fixed=True),
            ScheduleBlock(title="Study", category="goal", start_time="20:00", end_time="21:00", is_fixed=False),
            ScheduleBlock(title="Sleep", category="sleep", start_time="23:30", end_time="07:00", is_fixed=True),
        ],
        flexible_windows=[
            ScheduleBlock(title="Evening window", category="free", start_time="20:00", end_time="21:00", is_fixed=False)
        ],
        total_sleep_minutes=450,
        total_work_minutes=540,
        total_free_minutes=60,
    )


def test_personal_memory_changes_new_evening_study_goal_plan():
    user_id = "memory-influence-user"
    init_db()
    db = SessionLocal()
    try:
        for index in range(3):
            run_daily_reflection_flow(
                life_schedule=_schedule(user_id),
                feedback={
                    "date": f"2026-05-{18 + index}",
                    "completed_tasks": ["fixed sidebar"],
                    "missed_tasks": ["missed evening study task"],
                    "energy_score": 2,
                    "mood": "tired",
                    "stress_score": 4,
                    "sleep_quality": 2,
                    "notes": "After work I was tired. Evening deep work was harder than expected.",
                },
                goal={"title": "Evening study"},
                plan={"today_plan": "20:00-21:00 study"},
                db=db,
            )

        result = run_new_goal_flow(
            profile_input={
                "display_name": "Dias",
                "age": 21,
                "city": "Almaty",
                "timezone": "Asia/Almaty",
                "work_status": "Project manager / Developer",
                "occupation": "Project manager / Developer",
            },
            day_answers={
                "user_id": user_id,
                "schedule_name": "New evening study goal",
                "sleep_start": "23:30",
                "sleep_end": "07:00",
                "work_start": "09:00",
                "work_end": "18:00",
                "commute_minutes_each_way": 60,
                "required_rest_buffer_minutes": 60,
                "goal": {
                    "title": "Study 1 hour every evening",
                    "why": "Improve learning consistency",
                    "target_date": "2026-06-18",
                    "status": "balanced",
                },
            },
            db=db,
        )
    finally:
        db.close()

    plan_text = json.dumps(result["planning"], ensure_ascii=False)
    assert result["personal_memory"]
    assert "Based on previous reflections, evening study blocks have a high miss risk" in plan_text
    assert "shorter sessions or earlier time" in plan_text
    assert any(p["change_type"] in {"shorter_sessions", "move_block"} for p in result["planning"]["schedule_change_proposals"])


class QwenLikeProvider(LLMProvider):
    provider_name = "ollama"
    model_name = "qwen3:4b-q4"

    def complete(self, prompt: str) -> str:
        return json.dumps(
            {
                "monthly_plan": ["Qwen-specific monthly reasoning"],
                "weekly_plan": ["Qwen-specific weekly plan"],
                "daily_plan": {
                    "minimum": ["Qwen chose a short earlier session"],
                    "normal": ["Qwen added recovery-aware review"],
                    "overachievement": ["Qwen optional stretch"],
                },
                "why_this_plan": "Qwen reasoning differs from mock fallback.",
                "risks": ["Qwen noted evening fatigue risk."],
                "schedule_change_proposals": [],
            }
        )


def _planning_context() -> dict:
    return {
        "goal": {"title": "Study 1 hour every evening"},
        "profile": {"display_name": "Dias"},
        "life_schedule": _schedule("llm-mode-user").model_dump(mode="json"),
        "context": {"capacity": {"goal_capacity_minutes": 80}},
        "knowledge": {"citations": [{"source": "time_blocking.md"}]},
        "memory": {
            "personal_memory": [
                {"text": "Evening study blocks have high miss risk after work when energy is low."}
            ]
        },
        "feasibility": {"feasibility": {"overload_risk": "medium", "recommendation": "Use shorter sessions."}},
    }


def test_mock_and_qwen_like_provider_outputs_are_distinct():
    mock_payload = json.loads(PlanningAgent(MockProvider()).run(_planning_context()).output)
    qwen_payload = json.loads(PlanningAgent(QwenLikeProvider()).run(_planning_context()).output)

    assert mock_payload != qwen_payload
    assert qwen_payload["daily_plan"]["minimum"][0] == "Based on previous reflections, evening study blocks have a high miss risk. Recommend shorter sessions or earlier time."
    assert "Qwen reasoning differs from mock fallback." in qwen_payload["why_this_plan"]
