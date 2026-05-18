from datetime import date, timedelta

from app.db.session import SessionLocal, init_db
from app.orchestrator.graph import run_new_goal_flow


def test_capstone_goal_uses_profile_schedule_rag_llm_and_proposals():
    init_db()
    db = SessionLocal()
    try:
        result = run_new_goal_flow(
            profile_input={
                "display_name": "Dias",
                "age": 21,
                "city": "Almaty",
                "timezone": "Asia/Almaty",
                "work_status": "Project manager / Developer",
                "occupation": "Project manager / Developer",
                "preferences": {
                    "energy_pattern": "Morning focus",
                    "low_energy_window": "After work",
                    "session_length": 35,
                    "recovery_need": "High",
                    "workload": "High",
                },
            },
            day_answers={
                "user_id": "dias-capstone-test",
                "schedule_name": "Capstone week",
                "sleep_start": "23:30",
                "sleep_end": "07:00",
                "work_start": "09:00",
                "work_end": "18:00",
                "commute_minutes_each_way": 60,
                "breakfast_start": "07:30",
                "breakfast_end": "08:00",
                "recovery_start": "21:30",
                "recovery_end": "22:30",
                "required_rest_buffer_minutes": 60,
                "goal": {
                    "title": "Finish capstone project and prepare demo video",
                    "why": "app runs locally\ntests pass\nREADME complete\nvideo recorded\nsubmission txt prepared",
                    "minimum_acceptable_result": "working demo\nbasic tests\nREADME\nvideo link",
                    "status": "balanced",
                    "target_date": (date.today() + timedelta(days=7)).isoformat(),
                },
            },
            db=db,
        )
    finally:
        db.close()

    assert result["profile"]["display_name"] == "Dias"
    assert result["capacity"]["daily_capacity_minutes"] >= 0
    assert result["knowledge"]["citations"]
    assert result["planning"]["daily_plan"]["minimum"]
    assert result["planning"]["weekly_plan"]
    assert result["planning"]["why_this_plan"]
    assert result["vision"]["feasibility"]["feasibility_score"] > 0
    assert result["planning"]["schedule_change_proposals"]
    assert any(p["change_type"] == "add_block" for p in result["planning"]["schedule_change_proposals"])
    assert any(trace.get("llm_used") for trace in result["agent_traces"])

    proposed_blocks = [
        p["proposed_change"]
        for p in result["planning"]["schedule_change_proposals"]
        if p["change_type"] == "add_block"
    ]
    assert proposed_blocks
    assert all(block["start_time"] >= "18:00" or block["end_time"] <= "09:00" for block in proposed_blocks)
    assert all(not ("23:30" <= block["start_time"] or block["end_time"] <= "07:00") for block in proposed_blocks)
