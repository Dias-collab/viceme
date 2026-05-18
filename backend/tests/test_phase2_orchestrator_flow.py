from app.db.models import LifeScheduleRecord, ProfileRecord
from app.db.session import SessionLocal, init_db
from app.orchestrator.graph import run_phase2_life_schedule_flow


def test_phase2_flow_normalizes_creates_schedule_and_saves_records():
    init_db()
    db = SessionLocal()
    try:
        result = run_phase2_life_schedule_flow(
            profile_input={
                "display_name": "  Aigerim  ",
                "age": 21,
                "city": "  Almaty ",
                "timezone": "Asia/Almaty",
                "work_status": "student",
                "occupation": " student ",
            },
            day_answers={
                "user_id": "user-1",
                "schedule_name": "Phase 2 schedule",
                "sleep_start": "01:00",
                "sleep_end": "06:30",
                "work_start": "09:00",
                "work_end": "17:00",
                "commute_minutes_each_way": 25,
            },
            db=db,
        )

        assert result["profile"]["display_name"] == "Aigerim"
        assert result["schedule"]["schedule_name"] == "Phase 2 schedule"
        assert result["capacity"]["sleep_minutes"] == 330
        assert result["capacity"]["daily_capacity_minutes"] > 0
        assert result["capacity"]["weekly_capacity_minutes"] > result["capacity"]["daily_capacity_minutes"]
        assert "Sleep duration is below recommended minimum." in result["warnings"]
        assert {trace["name"] for trace in result["agent_traces"]} == {
            "profile_agent",
            "life_schedule_agent",
            "context_agent",
            "feasibility_agent",
            "knowledge_agent",
            "planning_agent",
        }
        assert result["planning"]["used_knowledge"]
        assert db.query(ProfileRecord).filter(ProfileRecord.id == result["profile_id"]).first()
        saved_schedule = db.query(LifeScheduleRecord).filter(LifeScheduleRecord.id == result["schedule_id"]).first()
        assert saved_schedule is not None
        assert saved_schedule.blocks_json["weekday_blocks"]
    finally:
        db.close()
