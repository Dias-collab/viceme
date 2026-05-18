from datetime import date, timedelta

from app.db.repository import (
    load_latest_run_metrics,
    load_response_feedback,
    load_run_metric_summary,
    save_response_feedback,
)
from app.db.session import SessionLocal, init_db
from app.observability.run_metrics import get_resource_snapshot
from app.orchestrator.graph import run_new_goal_flow


def test_run_metrics_are_saved_for_new_goal_flow():
    init_db()
    db = SessionLocal()
    try:
        result = run_new_goal_flow(
            profile_input={
                "display_name": "Dias",
                "age": 21,
                "city": "Almaty",
                "timezone": "Asia/Almaty",
                "occupation": "Developer",
                "work_status": "employed",
            },
            day_answers={
                "user_id": "monitoring-user",
                "schedule_name": "Monitoring schedule",
                "sleep_start": "23:30",
                "sleep_end": "07:00",
                "work_start": "09:00",
                "work_end": "18:00",
                "commute_minutes_each_way": 60,
                "goal": {
                    "title": "Finish capstone project and prepare demo video",
                    "target_date": (date.today() + timedelta(days=7)).isoformat(),
                },
            },
            db=db,
        )
        records = load_latest_run_metrics(db, limit=5)
        matching = [record for record in records if record.request_id == result["request_id"]]
    finally:
        db.close()

    assert result["run_metrics"]["request_id"] == result["request_id"]
    assert matching
    assert matching[0].flow_name == "new_goal_flow"
    assert matching[0].agent_count >= 5
    assert matching[0].llm_call_count >= 1
    assert matching[0].resource_snapshot["memory_mb"] >= 0


def test_response_feedback_is_saved_and_summary_reports_runs():
    init_db()
    db = SessionLocal()
    try:
        save_response_feedback(
            db,
            request_id="monitoring-feedback-request",
            plan_id=42,
            rating=5,
            usefulness_score=4,
            realism_score=4,
            comment="Useful and realistic enough for demo.",
        )
        feedback = load_response_feedback(db, limit=5)
        summary = load_run_metric_summary(db)
    finally:
        db.close()

    assert any(record.request_id == "monitoring-feedback-request" for record in feedback)
    assert {"run_count", "average_latency_ms", "success_rate", "llm_call_count", "fallback_count"}.issubset(
        summary.keys()
    )


def test_resource_snapshot_contains_cpu_memory_and_quota_estimate():
    snapshot = get_resource_snapshot(tokens_estimated=1200)

    assert {"cpu_percent", "memory_mb", "api_quota_estimate"}.issubset(snapshot.keys())
    assert snapshot["tokens_estimated"] == 1200
    assert snapshot["api_quota_estimate"]["estimated_cost_usd"] >= 0
