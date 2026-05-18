from datetime import time

from app.ui.components.schedule_view import (
    _build_schedule,
    _duration,
    _free_windows,
    _schedule_analysis,
    _to_minutes,
)


def test_real_day_capacity_limits_deep_work_for_high_load_day():
    inputs = {
        "wake_time": time(7, 0),
        "sleep_time": time(23, 30),
        "work_start": time(9, 0),
        "work_end": time(18, 0),
        "commute_minutes": 60,
        "breakfast_minutes": 30,
        "lunch_minutes": 45,
        "dinner_minutes": 60,
        "rest_minutes": 60,
    }
    blocks = _build_schedule(**inputs)
    wake = _to_minutes(inputs["wake_time"])
    sleep = _to_minutes(inputs["sleep_time"])
    windows = _free_windows(blocks, wake, sleep)

    awake_minutes = _duration(wake, sleep)
    sleep_minutes = 24 * 60 - awake_minutes
    work_minutes = _duration(_to_minutes(inputs["work_start"]), _to_minutes(inputs["work_end"]))
    fixed_minutes = (
        work_minutes
        + inputs["commute_minutes"] * 2
        + inputs["breakfast_minutes"]
        + inputs["lunch_minutes"]
        + inputs["dinner_minutes"]
        + inputs["rest_minutes"]
    )
    free_minutes = sum(_duration(int(window["start"]), int(window["end"])) for window in windows)

    analysis = _schedule_analysis(
        awake_minutes=awake_minutes,
        sleep_minutes=sleep_minutes,
        fixed_minutes=fixed_minutes,
        free_minutes=free_minutes,
        windows=windows,
        session_length=35,
    )

    assert awake_minutes == 990
    assert fixed_minutes == 855
    assert free_minutes == 150
    assert analysis["overload_risk"] == "High"
    assert analysis["capacity_band"] == "about 1-2 hours"
    assert analysis["usable_capacity_minutes"] == 120
    assert analysis["heavy_blocks"] == 1
    assert analysis["recommended_focus_minutes"] == 35
    assert "Do not add more than one demanding task" in analysis["recommendation"]
    assert analysis["weekly_capacity_minutes"] == 600
    assert analysis["monthly_capacity_minutes"] == 2580
