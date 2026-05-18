from app.mcp.calendar_client import get_busy_slots, suggest_free_slots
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

    assert result == {
        "busy_slots": ["09:00-12:00", "14:00-15:00"],
        "available_slots": ["07:30-08:00", "19:30-20:15"],
    }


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
