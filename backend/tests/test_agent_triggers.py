from datetime import datetime

import pytest

from app.db.session import SessionLocal, init_db
from app.orchestrator.graph import run_agent_trigger
from app.orchestrator.state import AgentTrigger
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def test_agent_trigger_has_expected_shape():
    trigger = AgentTrigger(trigger_type="low_energy_detected", payload={"energy": 2})

    assert trigger.trigger_type == "low_energy_detected"
    assert trigger.payload == {"energy": 2}
    assert isinstance(trigger.created_at, datetime)


def test_new_goal_submitted_trigger_runs_new_goal_flow():
    init_db()
    db = SessionLocal()
    try:
        result = run_agent_trigger(
            AgentTrigger(
                trigger_type="new_goal_submitted",
                payload={
                    "profile": {
                        "display_name": "Aigerim",
                        "age": 21,
                        "city": "Almaty",
                        "timezone": "Asia/Almaty",
                        "work_status": "student",
                        "occupation": "student",
                    },
                    "day_answers": {
                        "user_id": "trigger-user",
                        "schedule_name": "Trigger schedule",
                        "sleep_start": "23:00",
                        "sleep_end": "07:00",
                        "work_start": "09:00",
                        "work_end": "17:00",
                        "goal": {"title": "Study consistently"},
                    },
                },
            ),
            db=db,
        )
    finally:
        db.close()

    assert result["flow"] == "new_goal"
    assert result["result"]["planning"]["used_knowledge"]


def test_daily_feedback_submitted_trigger_runs_reflection_flow():
    schedule = _schedule()

    result = run_agent_trigger(
        {
            "trigger_type": "daily_feedback_submitted",
            "payload": {
                "life_schedule": schedule.model_dump(mode="json"),
                "feedback": {"rating": 2, "note": "Low energy"},
                "plan": {"today": "Study"},
                "previous_memory": {"pattern": "tired after work"},
            },
        }
    )

    assert result["flow"] == "daily_reflection"
    assert result["result"]["reflection"]["received"]["progress_feedback"]
    assert result["result"]["schedule_change_proposals"]


def test_low_energy_detected_trigger_applies_low_risk_proposal():
    result = run_agent_trigger(
        AgentTrigger(
            trigger_type="low_energy_detected",
            payload={"life_schedule": _schedule().model_dump(mode="json")},
        )
    )

    assert result["flow"] == "schedule_update"
    assert result["result"]["action"] == "applied"


def test_overload_detected_trigger_asks_user():
    result = run_agent_trigger(
        AgentTrigger(
            trigger_type="overload_detected",
            payload={"life_schedule": _schedule().model_dump(mode="json")},
        )
    )

    assert result["flow"] == "schedule_update"
    assert result["result"]["action"] == "ask_user"


def test_weather_changed_trigger_asks_user_for_medium_risk_update():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Commute to work", category="commute", start_time="08:30", end_time="09:00"),
        ],
    )

    result = run_agent_trigger(
        AgentTrigger(
            trigger_type="weather_changed",
            payload={
                "life_schedule": schedule.model_dump(mode="json"),
                "target_block_id": "Commute to work",
                "weather_summary": "heavy rain",
            },
        )
    )

    assert result["result"]["action"] == "ask_user"


def test_new_goal_trigger_requires_db():
    with pytest.raises(ValueError):
        run_agent_trigger(
            AgentTrigger(
                trigger_type="new_goal_submitted",
                payload={"profile": {}, "day_answers": {}},
            )
        )


def _schedule() -> LifeSchedule:
    return LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time="09:00", end_time="17:00"),
        ],
    )
