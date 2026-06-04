from datetime import date
from uuid import uuid4

from app.automation.scheduler import (
    build_scheduler,
    calendar_refresh_job,
    missed_checkin_job,
    morning_plan_job,
    weather_refresh_job,
)
from app.config import Settings
from app.db.models import BehaviorMemoryRecord, ProgressLogRecord, TraceRecord
from app.db.repository import save_life_schedule, save_plan_payload, save_progress_log, save_profile
from app.schemas.memory import ProgressLog
from app.db.session import SessionLocal, init_db
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock
from app.schemas.profile import UserProfile


def test_missed_checkin_creates_progress_log_without_completed_tasks():
    init_db()
    db = SessionLocal()
    try:
        user_id = f"auto-user-{uuid4()}"
        result = missed_checkin_job(user_id, db=db)

        log = db.query(ProgressLogRecord).filter_by(id=result["progress_log_id"]).first()
        assert result["created_progress_log"] is True
        assert log is not None
        assert log.source == "missed_checkin"
        assert log.completed_tasks == []
        assert log.missed_tasks == ["daily_checkin"]
        assert log.payload["source"] == "missed_checkin"
        assert result["schedule_change_proposal"]["change_type"] == "lower_intensity"
        assert result["schedule_change_proposal"]["risk_level"] == "low"
        proposal_types = {proposal["change_type"] for proposal in result["schedule_change_proposals"]}
        assert {"lower_intensity", "add_block", "update_block"} <= proposal_types
    finally:
        db.close()


def test_missed_checkin_updates_memory_and_logs_decision():
    init_db()
    db = SessionLocal()
    try:
        user_id = f"auto-memory-user-{uuid4()}"
        result = missed_checkin_job(user_id, db=db)

        memory = db.query(BehaviorMemoryRecord).filter_by(id=result["behavior_memory_id"]).first()
        trace = (
            db.query(TraceRecord)
            .filter(TraceRecord.trigger_type == "missed_checkin_job")
            .order_by(TraceRecord.id.desc())
            .first()
        )
        assert memory is not None
        assert memory.source == "missed_checkin"
        assert result["behavior_memory_ids"]
        assert trace is not None
        assert trace.agent_name == "autonomous_scheduler"
        assert "reduced tomorrow workload" in trace.output_summary
    finally:
        db.close()


def test_missed_checkin_after_morning_log_adapts_instead_of_silence():
    init_db()
    db = SessionLocal()
    try:
        user_id = f"auto-morning-user-{uuid4()}"
        save_progress_log(
            db,
            ProgressLog(
                user_id=user_id,
                date=date.today(),
                completed_tasks=[],
                missed_tasks=[],
                energy_score=3,
                mood="morning",
                stress_score=3,
                sleep_quality=3,
                notes="Morning check-in. Real available minutes: 45. Main focus: capstone.",
                source="morning_checkin",
            ),
        )
        save_plan_payload(
            db,
            user_id=user_id,
            title="Capstone plan",
            payload={
                "backend_result": {
                    "planning": {
                        "daily_plan": {
                            "minimum": ["Finish README section"],
                            "normal": ["Record demo"],
                        }
                    }
                }
            },
        )

        result = missed_checkin_job(user_id, db=db)

        assert result["created_progress_log"] is True
        assert result["task_to_move"] == "Finish README section"
        proposals = result["schedule_change_proposals"]
        assert any(item["change_type"] == "add_block" and item["proposed_change"]["category"] == "rest" for item in proposals)
        assert any(item["change_type"] == "lower_intensity" for item in proposals)
        assert any(item["change_type"] == "update_block" and "Finish README section" in item["proposed_change"]["title"] for item in proposals)
    finally:
        db.close()


def test_missed_checkin_does_not_duplicate_existing_today_log():
    init_db()
    db = SessionLocal()
    try:
        user_id = f"auto-once-user-{uuid4()}"
        first = missed_checkin_job(user_id, db=db)
        second = missed_checkin_job(user_id, db=db)

        count = db.query(ProgressLogRecord).filter(ProgressLogRecord.user_id == user_id).count()
        assert first["created_progress_log"] is True
        assert second["created_progress_log"] is False
        assert count == 1
    finally:
        db.close()


def test_morning_weather_and_calendar_jobs_log_autonomous_decisions():
    init_db()
    db = SessionLocal()
    try:
        user_id = f"auto-context-user-{uuid4()}"
        save_profile(
            db,
            UserProfile(
                display_name="Aigerim",
                age=21,
                city="Almaty",
                timezone="Asia/Almaty",
                work_status="student",
                occupation="student",
            ),
            user_id=user_id,
        )
        save_life_schedule(
            db,
            LifeSchedule(
                user_id=user_id,
                schedule_name="Automation schedule",
                timezone="Asia/Almaty",
                weekday_blocks=[
                    ScheduleBlock(title="Work", category="work", start_time="09:00", end_time="17:00"),
                ],
                flexible_windows=[
                    ScheduleBlock(title="Evening", category="free", start_time="19:30", end_time="20:15", is_fixed=False),
                ],
            ),
        )

        morning = morning_plan_job(user_id, db=db)
        weather = weather_refresh_job(user_id, db=db)
        calendar = calendar_refresh_job(user_id, db=db)

        assert morning["job"] == "morning_plan"
        assert weather["weather"]["city"] == "Almaty"
        assert "available_slots" in calendar["calendar"]
        trace_count = (
            db.query(TraceRecord)
            .filter(TraceRecord.agent_name == "autonomous_scheduler")
            .filter(TraceRecord.input_summary.contains(user_id))
            .count()
        )
        assert trace_count >= 3
    finally:
        db.close()


def test_build_scheduler_registers_autonomous_cron_jobs(monkeypatch):
    created = {}

    class FakeScheduler:
        def __init__(self, timezone):
            self.timezone = timezone
            self.jobs = []
            created["scheduler"] = self

        def add_job(self, func, trigger, hour, minute, args, id):
            self.jobs.append(
                {
                    "func": func.__name__,
                    "trigger": trigger,
                    "hour": hour,
                    "minute": minute,
                    "args": args,
                    "id": id,
                }
            )

    monkeypatch.setattr("app.automation.scheduler.BackgroundScheduler", FakeScheduler)

    scheduler = build_scheduler(["user-a"], timezone="Asia/Qyzylorda")

    assert scheduler.timezone == "Asia/Qyzylorda"
    assert [job["id"] for job in scheduler.jobs] == [
        "user-a:morning_plan",
        "user-a:weather",
        "user-a:calendar",
        "user-a:missed_checkin",
    ]
    assert [(job["hour"], job["minute"]) for job in scheduler.jobs] == [
        (8, 0),
        (12, 0),
        (12, 5),
        (22, 0),
    ]


def test_scheduler_user_ids_are_parsed_from_settings():
    settings = Settings(autonomous_scheduler_user_ids="user-a, user-b,")

    assert settings.scheduler_user_ids == ["user-a", "user-b"]
