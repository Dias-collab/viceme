import json
from datetime import time

import pytest
from pydantic import ValidationError

from app.agents.life_schedule_agent import LifeScheduleAgent
from app.llm.mock_provider import MockProvider
from app.orchestrator.capacity import calculate_capacity, find_free_windows
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock
from app.schemas.profile import UserProfile


def test_life_schedule_accepts_blocks():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(
                title="Study",
                category="goal",
                start_time=time(9),
                end_time=time(11),
                is_fixed=True,
                energy_level=4,
                location="Library",
            )
        ],
    )
    assert schedule.weekday_blocks[0].title == "Study"


def test_schedule_includes_sleep_work_commute_and_free_blocks():
    agent = LifeScheduleAgent(MockProvider())
    result = agent.run(
        {
            "profile": _valid_profile(),
            "day_answers": {
                "user_id": "user-1",
                "sleep_start": "23:00",
                "sleep_end": "07:00",
                "work_start": "09:00",
                "work_end": "17:00",
                "commute_minutes_each_way": 30,
            },
        }
    )

    payload = json.loads(result.output)
    weekday_categories = {block["category"] for block in payload["schedule"]["weekday_blocks"]}
    flexible_categories = {block["category"] for block in payload["schedule"]["flexible_windows"]}

    assert {"sleep", "work", "commute"}.issubset(weekday_categories)
    assert "free" in flexible_categories


def test_free_time_is_calculated_correctly():
    blocks = [
        ScheduleBlock(title="Sleep", category="sleep", start_time=time(23), end_time=time(7), is_fixed=True),
        ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17), is_fixed=True),
        ScheduleBlock(title="Commute", category="commute", start_time=time(8, 30), end_time=time(9), is_fixed=True),
        ScheduleBlock(title="Commute", category="commute", start_time=time(17), end_time=time(17, 30), is_fixed=True),
    ]

    capacity = calculate_capacity(blocks, required_rest_buffer=60)

    assert capacity.fixed_minutes == 1020
    assert capacity.free_minutes == 420
    assert capacity.goal_capacity_minutes == 360


def test_low_sleep_creates_warning():
    agent = LifeScheduleAgent(MockProvider())
    result = agent.run(
        {
            "profile": _valid_profile(),
            "day_answers": {
                "sleep_start": "01:00",
                "sleep_end": "06:00",
                "work_start": "09:00",
                "work_end": "17:00",
            },
        }
    )

    assert "Sleep duration is below recommended minimum." in result.output


def test_overloaded_schedule_creates_high_risk():
    blocks = [
        ScheduleBlock(title="Sleep", category="sleep", start_time=time(23), end_time=time(6), is_fixed=True),
        ScheduleBlock(title="Work", category="work", start_time=time(7), end_time=time(20), is_fixed=True),
    ]

    capacity = calculate_capacity(blocks, overload_threshold_minutes=600)

    assert capacity.overload_score >= 0.9


def test_find_free_windows_returns_expected_gap():
    blocks = [
        ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17), is_fixed=True),
    ]

    windows = find_free_windows(blocks, day_start=time(8), day_end=time(18))

    assert [(window.start_time, window.end_time) for window in windows] == [(time(8), time(9)), (time(17), time(18))]


def test_invalid_time_range_is_rejected():
    with pytest.raises(ValidationError):
        ScheduleBlock(title="Invalid", category="custom", start_time=time(9), end_time=time(9))


def _valid_profile() -> UserProfile:
    return UserProfile(
        display_name="Aigerim",
        age=21,
        city="Almaty",
        timezone="Asia/Almaty",
        work_status="student",
        occupation="student",
    )
