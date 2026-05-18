import json

from app.agents.life_schedule_agent import LifeScheduleAgent
from app.llm.mock_provider import MockProvider
from app.schemas.profile import UserProfile


def test_life_schedule_agent_builds_schedule_capacity_and_warnings():
    profile = UserProfile(
        display_name="Aigerim",
        age=21,
        city="Almaty",
        timezone="Asia/Almaty",
        work_status="part_time",
        occupation="student",
        transport_mode="bus",
    )
    agent = LifeScheduleAgent(MockProvider())
    result = agent.run(
        {
            "profile": profile,
            "day_answers": {
                "user_id": "user-1",
                "sleep_start": "01:00",
                "sleep_end": "06:30",
                "work_start": "09:00",
                "work_end": "17:00",
                "commute_minutes_each_way": 30,
                "required_rest_buffer_minutes": 60,
            },
        }
    )

    payload = json.loads(result.output)
    assert result.name == "life_schedule_agent"
    assert payload["schedule"]["timezone"] == "Asia/Almaty"
    assert payload["capacity"]["weekday"]["sleep_minutes"] == 330
    assert payload["capacity"]["weekday"]["commute_minutes"] == 60
    assert payload["capacity"]["daily_capacity_minutes"] > 0
    assert payload["capacity"]["weekly_capacity_minutes"] == (
        payload["capacity"]["weekday"]["goal_capacity_minutes"] * 5
        + payload["capacity"]["weekend"]["goal_capacity_minutes"] * 2
    )
    assert "Sleep duration is below recommended minimum." in payload["warnings"]
    assert "No recovery block after work." in payload["warnings"]
