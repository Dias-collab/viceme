from datetime import time

from app.orchestrator.capacity import calculate_capacity, find_free_windows
from app.schemas.life_schedule import ScheduleBlock


def test_capacity_calculates_goal_capacity_and_overload_score():
    blocks = [
        ScheduleBlock(title="Sleep", category="sleep", start_time=time(23), end_time=time(6), is_fixed=True),
        ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17), is_fixed=True),
        ScheduleBlock(title="Commute", category="commute", start_time=time(8, 30), end_time=time(9), is_fixed=True),
    ]
    capacity = calculate_capacity(blocks, required_rest_buffer=60, overload_threshold_minutes=600)
    assert capacity.sleep_minutes == 420
    assert capacity.work_minutes == 480
    assert capacity.commute_minutes == 30
    assert capacity.goal_capacity_minutes == 450
    assert capacity.overload_score == 1.0


def test_find_free_windows_between_fixed_blocks():
    blocks = [
        ScheduleBlock(title="Work", category="work", start_time=time(9), end_time=time(17), is_fixed=True),
    ]
    windows = find_free_windows(blocks, day_start=time(8), day_end=time(18))
    assert windows[0].start_time == time(8)
    assert windows[0].end_time == time(9)
    assert windows[1].start_time == time(17)
    assert windows[1].end_time == time(18)
