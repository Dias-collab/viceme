from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Iterator

from sqlalchemy.orm import Session

from app.config import get_settings

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except ImportError:  # pragma: no cover - keeps tests importable before optional install.
    BackgroundScheduler = None

from app.db.repository import (
    load_latest_life_schedule,
    load_latest_plan,
    load_latest_profile,
    load_latest_progress_log,
    save_behavior_memory,
    save_progress_log,
    save_trace,
)
from app.db.session import SessionLocal, init_db
from app.mcp.calendar_client import get_calendar_availability
from app.mcp.weather_client import get_weather
from app.memory.service import behavior_memory_to_node, save_memory_node_record, upsert_memory_to_chroma
from app.orchestrator.schedule_changes import create_proposal
from app.schemas.agent import AgentTrace
from app.schemas.life_schedule import LifeSchedule
from app.schemas.memory import BehaviorMemory, ProgressLog


def build_scheduler(user_ids: list[str], timezone: str = "Asia/Qyzylorda"):
    if BackgroundScheduler is None:
        raise RuntimeError("APScheduler is not installed. Install backend dependencies first.")

    scheduler = BackgroundScheduler(timezone=timezone)
    for user_id in user_ids:
        scheduler.add_job(morning_plan_job, "cron", hour=8, minute=0, args=[user_id], id=f"{user_id}:morning_plan")
        scheduler.add_job(weather_refresh_job, "cron", hour=12, minute=0, args=[user_id], id=f"{user_id}:weather")
        scheduler.add_job(calendar_refresh_job, "cron", hour=12, minute=5, args=[user_id], id=f"{user_id}:calendar")
        scheduler.add_job(missed_checkin_job, "cron", hour=22, minute=0, args=[user_id], id=f"{user_id}:missed_checkin")
    return scheduler


def build_scheduler_from_settings():
    settings = get_settings()
    return build_scheduler(settings.scheduler_user_ids, timezone=settings.autonomous_scheduler_timezone)


def start_scheduler_from_settings():
    scheduler = build_scheduler_from_settings()
    scheduler.start()
    return scheduler


def morning_plan_job(user_id: str, db: Session | None = None) -> dict:
    with _session_scope(db) as session:
        schedule = _load_schedule(session, user_id)
        latest_plan = load_latest_plan(session, user_id)
        decision = {
            "job": "morning_plan",
            "user_id": user_id,
            "has_schedule": schedule is not None,
            "has_existing_plan": latest_plan is not None,
            "recommendation": "Use the latest plan and keep the minimum tier visible for today.",
        }
        _log_autonomous_decision(session, "morning_plan_job", decision)
        return decision


def weather_refresh_job(user_id: str, db: Session | None = None) -> dict:
    with _session_scope(db) as session:
        profile = load_latest_profile(session, user_id)
        city = "Almaty"
        if profile and profile.profile_json:
            city = profile.profile_json.get("city", city)
        weather = get_weather(city, target_date=date.today().isoformat())
        decision = {
            "job": "weather_refresh",
            "user_id": user_id,
            "weather": weather,
            "autonomous_decision": "Weather checked; planning should prefer indoor recovery during bad weather.",
        }
        _log_autonomous_decision(session, "weather_refresh_job", decision)
        return decision


def calendar_refresh_job(user_id: str, db: Session | None = None) -> dict:
    with _session_scope(db) as session:
        schedule = _load_schedule(session, user_id)
        if schedule is None:
            decision = {
                "job": "calendar_refresh",
                "user_id": user_id,
                "calendar": {"busy_slots": [], "available_slots": []},
                "autonomous_decision": "No schedule found; calendar refresh skipped.",
            }
        else:
            calendar = get_calendar_availability(date.today(), schedule)
            decision = {
                "job": "calendar_refresh",
                "user_id": user_id,
                "calendar": calendar,
                "autonomous_decision": "Calendar checked; avoid busy slots in next plan.",
            }
        _log_autonomous_decision(session, "calendar_refresh_job", decision)
        return decision


def missed_checkin_job(user_id: str, db: Session | None = None) -> dict:
    with _session_scope(db) as session:
        latest_log = load_latest_progress_log(session, user_id)
        today = date.today()
        if latest_log and latest_log.date == today.isoformat():
            decision = {
                "job": "missed_checkin",
                "user_id": user_id,
                "created_progress_log": False,
                "autonomous_decision": "Check-in already exists for today; no conservative adaptation needed.",
            }
            _log_autonomous_decision(session, "missed_checkin_job", decision)
            return decision

        progress_log = ProgressLog(
            user_id=user_id,
            date=today,
            completed_tasks=[],
            missed_tasks=["daily_checkin"],
            energy_score=3,
            mood="unknown",
            stress_score=3,
            sleep_quality=3,
            notes="Autonomous missed check-in event. Do not invent completed tasks.",
            source="missed_checkin",
        )
        progress_record = save_progress_log(session, progress_log)
        memory = BehaviorMemory(
            user_id=user_id,
            observation="User missed the daily check-in; tomorrow's workload should be reduced slightly.",
            category="event",
            confidence=0.68,
            source="missed_checkin",
        )
        memory_record = save_behavior_memory(session, memory)
        save_memory_node_record(session, behavior_memory_to_node(memory))
        chroma = upsert_memory_to_chroma(memory)
        proposal = create_proposal(
            agent_name="autonomous_scheduler",
            change_type="lower_intensity",
            proposed_change={"tomorrow_workload": "slightly_reduced", "do_not_invent_completed_tasks": True},
            reason="No check-in was received by 22:00, so tomorrow should be planned conservatively.",
            confidence=0.72,
            risk_level="low",
        )
        decision = {
            "job": "missed_checkin",
            "user_id": user_id,
            "created_progress_log": True,
            "progress_log_id": progress_record.id,
            "behavior_memory_id": memory_record.id,
            "chroma_upsert": chroma,
            "schedule_change_proposal": proposal.model_dump(mode="json"),
            "autonomous_decision": "Created missed check-in event and reduced tomorrow workload slightly.",
        }
        _log_autonomous_decision(session, "missed_checkin_job", decision)
        return decision


@contextmanager
def _session_scope(db: Session | None = None) -> Iterator[Session]:
    if db is not None:
        yield db
        return
    init_db()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _load_schedule(db: Session, user_id: str) -> LifeSchedule | None:
    record = load_latest_life_schedule(db, user_id)
    if record is None:
        return None
    return LifeSchedule(
        user_id=record.user_id,
        schedule_name=record.schedule_name,
        timezone=record.timezone,
        weekday_blocks=record.blocks_json.get("weekday_blocks", []),
        weekend_blocks=record.blocks_json.get("weekend_blocks", []),
        flexible_windows=record.blocks_json.get("flexible_windows", []),
        total_sleep_minutes=record.metrics_json.get("total_sleep_minutes", 0),
        total_work_minutes=record.metrics_json.get("total_work_minutes", 0),
        total_free_minutes=record.metrics_json.get("total_free_minutes", 0),
        overload_threshold_minutes=record.metrics_json.get("overload_threshold_minutes", 600),
        warnings=record.metrics_json.get("warnings", []),
    )


def _log_autonomous_decision(db: Session, job_name: str, decision: dict) -> None:
    output_summary = f"{decision.get('autonomous_decision', 'Autonomous job completed.')} {decision}"[:500]
    save_trace(
        db,
        AgentTrace(
            agent_name="autonomous_scheduler",
            trigger_type=job_name,
            input_summary=f"scheduled check for user_id={decision.get('user_id')}",
            output_summary=output_summary,
            latency_ms=0.0,
            status="success",
            error=None,
            tokens_estimated=max(1, len(output_summary.split())),
            created_at=datetime.now(UTC),
        ),
    )
