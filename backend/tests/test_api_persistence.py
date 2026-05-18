from datetime import date

from fastapi.testclient import TestClient

from app.db.models import GoalRecord, LifeScheduleRecord, ProfileRecord, TraceRecord
from app.db.session import SessionLocal, init_db
from app.main import app


client = TestClient(app)


def test_profile_goal_and_traces_are_saved_to_sqlite():
    init_db()

    profile_response = client.post(
        "/profile",
        json={
            "display_name": "Aigerim",
            "age": 21,
            "city": "Almaty",
            "timezone": "Asia/Almaty",
            "work_status": "student",
            "occupation": "student",
            "gender": "female",
            "transport_mode": "bus",
            "assets": {"laptop": True},
            "preferences": {"study_time": "morning"},
            "health_constraints": ["avoid late caffeine"],
            "privacy_settings": {"share_calendar": False},
        },
    )
    assert profile_response.status_code == 200
    assert profile_response.json()["status"] == "saved"

    goal_payload = {
        "title": "Improve study routine",
        "why": "Pass capstone",
        "target_date": date(2026, 6, 1).isoformat(),
        "metrics": ["two deep work blocks daily"],
        "status": "active",
    }
    goal_response = client.post("/goals", json=goal_payload)
    assert goal_response.status_code == 200
    assert goal_response.json()["status"] == "saved"

    schedule_response = client.post(
        "/life-schedule",
        json={
            "user_id": "user-1",
            "schedule_name": "Default",
            "timezone": "Asia/Almaty",
            "weekday_blocks": [
                {
                    "title": "Study",
                    "category": "goal",
                    "start_time": "09:00:00",
                    "end_time": "11:00:00",
                    "is_fixed": True,
                    "energy_level": 4,
                    "location": "Library",
                    "notes": "Capstone focus",
                }
            ],
            "weekend_blocks": [],
            "flexible_windows": [],
            "total_sleep_minutes": 480,
            "total_work_minutes": 240,
            "total_free_minutes": 180,
            "overload_threshold_minutes": 600,
            "warnings": [],
        },
    )
    assert schedule_response.status_code == 200
    assert schedule_response.json()["status"] == "saved"
    schedule_id = schedule_response.json()["id"]

    plan_response = client.post("/plans/generate", json=goal_payload)
    assert plan_response.status_code == 200
    agent_names = {trace["name"] for trace in plan_response.json()["agent_traces"]}
    assert {"profile_agent", "feasibility_agent"}.issubset(agent_names)

    db = SessionLocal()
    try:
        assert db.query(ProfileRecord).count() >= 1
        assert db.query(GoalRecord).count() >= 1
        schedule = db.query(LifeScheduleRecord).filter(LifeScheduleRecord.id == schedule_id).first()
        assert schedule is not None
        assert schedule.blocks_json["weekday_blocks"][0]["title"] == "Study"
        assert schedule.metrics_json["total_sleep_minutes"] == 480
        assert db.query(TraceRecord).count() >= 2
    finally:
        db.close()
