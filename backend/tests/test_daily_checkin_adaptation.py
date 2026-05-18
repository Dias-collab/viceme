from app.db.models import BehaviorMemoryRecord, ProgressLogRecord
from app.db.session import SessionLocal, init_db
from app.orchestrator.graph import run_daily_reflection_flow
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


def _capstone_schedule() -> LifeSchedule:
    return LifeSchedule(
        user_id="dias-checkin-test",
        schedule_name="Capstone daily plan",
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


def test_daily_checkin_creates_memory_and_adapts_tomorrow_plan():
    init_db()
    db = SessionLocal()
    try:
        result = run_daily_reflection_flow(
            life_schedule=_capstone_schedule(),
            feedback={
                "date": "2026-05-18",
                "completed_tasks": ["fixed sidebar", "reviewed profile page"],
                "missed_tasks": ["did not update goals page", "did not write README"],
                "energy_score": 2,
                "mood": "tired",
                "stress_score": 4,
                "sleep_quality": 2,
                "notes": "After work I was tired. Evening deep work was harder than expected.",
            },
            goal={"title": "Finish capstone project and prepare demo video"},
            plan={"today_plan": "20:00-20:35 work on capstone\n22:00-22:15 review"},
            previous_memory={},
            db=db,
        )

        reflection = result["reflection"]
        assert reflection["adherence_score"] == 0.5
        assert reflection["overload_signal"] is True
        assert reflection["overload_level"] == "high"
        assert "25-35 minute block" in reflection["tomorrow_adjustment"]
        assert any(
            update["observation"] == "Evening deep work after high-stress workdays has low reliability."
            for update in reflection["memory_updates"]
        )
        assert result["schedule_change_proposals"]
        assert result["memory_persistence"]["saved"]
        assert db.query(ProgressLogRecord).filter_by(id=result["memory_persistence"]["progress_log_id"]).first()
        assert db.query(BehaviorMemoryRecord).filter(
            BehaviorMemoryRecord.observation == "Evening deep work after high-stress workdays has low reliability."
        ).first()
        daily_plan_text = " ".join(result["planning"]["daily_plan"]["minimum"] + result["planning"]["daily_plan"]["normal"])
        assert "25-35 minute" in daily_plan_text
    finally:
        db.close()
