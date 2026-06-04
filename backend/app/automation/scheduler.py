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
        if latest_log and latest_log.date == today.isoformat() and latest_log.source not in {"morning_checkin"}:
            decision = {
                "job": "missed_checkin",
                "user_id": user_id,
                "created_progress_log": False,
                "autonomous_decision": "Evening check-in already exists for today; no conservative adaptation needed.",
            }
            _log_autonomous_decision(session, "missed_checkin_job", decision)
            return decision

        latest_plan = load_latest_plan(session, user_id)
        task_to_move = _task_to_move_from_plan(latest_plan)
        progress_log = ProgressLog(
            user_id=user_id,
            date=today,
            completed_tasks=[],
            missed_tasks=["daily_checkin"],
            energy_score=3,
            mood="unknown",
            stress_score=3,
            sleep_quality=3,
            notes=(
                "Autonomous missed check-in event. Do not invent completed tasks. "
                f"Unmarked task to carry forward: {task_to_move}."
            ),
            source="missed_checkin",
        )
        progress_record = save_progress_log(session, progress_log)
        memories = [
            BehaviorMemory(
                user_id=user_id,
                observation="User missed the daily check-in; tomorrow's workload should be reduced slightly.",
                category="event",
                confidence=0.68,
                source="missed_checkin",
            ),
            BehaviorMemory(
                user_id=user_id,
                observation=(
                    "When tasks are not marked by evening, carry one task forward, lower intensity, "
                    "and add recovery instead of assuming completion."
                ),
                category="pattern",
                confidence=0.76,
                source="missed_checkin",
            ),
        ]
        memory_records = []
        chroma_records = []
        for memory in memories:
            memory_record = save_behavior_memory(session, memory)
            memory_records.append(memory_record.id)
            save_memory_node_record(session, behavior_memory_to_node(memory))
            chroma_records.append(upsert_memory_to_chroma(memory))
        proposals = _missed_checkin_proposals(task_to_move)
        decision = {
            "job": "missed_checkin",
            "user_id": user_id,
            "created_progress_log": True,
            "progress_log_id": progress_record.id,
            "behavior_memory_id": memory_records[0],
            "behavior_memory_ids": memory_records,
            "chroma_upsert": chroma_records[0],
            "chroma_upserts": chroma_records,
            "task_to_move": task_to_move,
            "schedule_change_proposal": proposals[0].model_dump(mode="json"),
            "schedule_change_proposals": [proposal.model_dump(mode="json") for proposal in proposals],
            "autonomous_decision": (
                "Created missed check-in event, carried one task forward, reduced tomorrow workload, "
                "proposed recovery, and recorded the pattern."
            ),
        }
        _log_autonomous_decision(session, "missed_checkin_job", decision)
        return decision


def _task_to_move_from_plan(latest_plan) -> str:
    if latest_plan is None:
        return "unconfirmed planned task"
    payload = latest_plan.payload if isinstance(latest_plan.payload, dict) else {}
    backend_result = payload.get("backend_result") if isinstance(payload.get("backend_result"), dict) else {}
    planning = backend_result.get("planning", {}) if isinstance(backend_result, dict) else {}
    daily = planning.get("daily_plan", {}) if isinstance(planning, dict) else {}
    for key in ("minimum", "normal", "overachievement"):
        items = daily.get(key, []) if isinstance(daily, dict) else []
        if items:
            return str(items[0])
    return str(payload.get("goal") or latest_plan.title or "unconfirmed planned task")


def _missed_checkin_proposals(task_to_move: str):
    return [
        create_proposal(
            agent_name="autonomous_scheduler",
            change_type="lower_intensity",
            proposed_change={"tomorrow_workload": "minimum", "do_not_invent_completed_tasks": True},
            reason="No evening task confirmation was received, so tomorrow should be planned conservatively.",
            confidence=0.78,
            risk_level="low",
        ),
        create_proposal(
            agent_name="autonomous_scheduler",
            change_type="add_block",
            proposed_change={
                "title": "Recovery after missed check-in",
                "category": "rest",
                "start_time": "18:30",
                "end_time": "19:00",
                "is_fixed": False,
                "notes": "Added because the system did not receive evening progress confirmation.",
            },
            reason="Missing check-in can signal fatigue or overload; protect recovery before adding work.",
            confidence=0.72,
            risk_level="low",
        ),
        create_proposal(
            agent_name="autonomous_scheduler",
            change_type="update_block",
            target_block_id="Goal task",
            proposed_change={
                "title": task_to_move,
                "notes": "Carried forward automatically because it was not confirmed complete.",
            },
            reason="The planned task was not marked complete, so it should be moved to tomorrow rather than forgotten.",
            confidence=0.7,
            risk_level="medium",
        )
    ]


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
