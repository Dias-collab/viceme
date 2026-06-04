from app.mcp.calendar_client import export_planned_blocks_ics, get_busy_slots, move_tasks_to_free_slots, suggest_free_slots
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def test_get_busy_slots_returns_mock_calendar_events_for_date(tmp_path):
    calendar = tmp_path / "calendar.json"
    calendar.write_text(
        """
        [
          {"title": "Meeting", "start": "2026-05-12T09:00:00", "end": "2026-05-12T12:00:00"},
          {"title": "Call", "start": "2026-05-12T14:00:00", "end": "2026-05-12T15:00:00"}
        ]
        """,
        encoding="utf-8",
    )

    assert get_busy_slots("2026-05-12", calendar_path=calendar) == {
        "busy_slots": ["09:00-12:00", "14:00-15:00"]
    }


def test_suggest_free_slots_returns_available_windows():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[],
        flexible_windows=[
            ScheduleBlock(title="Morning", category="free", start_time="07:30", end_time="08:00", is_fixed=False),
            ScheduleBlock(title="Evening", category="free", start_time="19:30", end_time="20:15", is_fixed=False),
        ],
    )

    result = suggest_free_slots(schedule, ["09:00-12:00", "14:00-15:00"])

    assert result["busy_slots"] == ["09:00-12:00", "14:00-15:00"]
    assert result["available_slots"] == ["07:30-08:00", "19:30-20:15"]


def test_suggest_free_slots_excludes_busy_overlap():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        flexible_windows=[
            ScheduleBlock(title="Overlap", category="free", start_time="09:30", end_time="10:00", is_fixed=False),
            ScheduleBlock(title="Evening", category="free", start_time="19:30", end_time="20:15", is_fixed=False),
        ],
    )

    result = suggest_free_slots(schedule, ["09:00-12:00"])

    assert result["available_slots"] == ["19:30-20:15"]


def test_suggest_free_slots_splits_partial_busy_overlap_and_blocks_work_commute_sleep():
    schedule = LifeSchedule(
        user_id="user-1",
        schedule_name="Real day",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time="09:00", end_time="18:00", is_fixed=True),
            ScheduleBlock(title="Commute", category="commute", start_time="18:00", end_time="19:00", is_fixed=True),
            ScheduleBlock(title="Sleep", category="sleep", start_time="23:00", end_time="07:00", is_fixed=True),
        ],
        flexible_windows=[
            ScheduleBlock(title="Evening", category="free", start_time="19:00", end_time="21:00", is_fixed=False),
            ScheduleBlock(title="Bad overlap", category="free", start_time="17:30", end_time="18:30", is_fixed=False),
        ],
    )

    result = suggest_free_slots(schedule, ["19:30-20:00"])

    assert result["available_slots"] == ["19:00-19:30", "20:00-21:00"]
    assert "09:00-18:00" in result["blocked_slots"]
    assert "18:00-19:00" in result["blocked_slots"]


def test_move_tasks_to_free_slots_and_export_ics():
    planned = move_tasks_to_free_slots(["Write README", "Record demo"], ["19:00-19:30", "20:00-21:00"])

    assert planned == [
        {"title": "Write README", "start_time": "19:00", "end_time": "19:25", "source_slot": "19:00-19:30"},
        {"title": "Record demo", "start_time": "20:00", "end_time": "20:25", "source_slot": "20:00-21:00"},
    ]
    ics = export_planned_blocks_ics(planned, "2026-05-23")
    assert "BEGIN:VCALENDAR" in ics
    assert "SUMMARY:Write README" in ics
    assert "DTSTART:20260523T190000" in ics
