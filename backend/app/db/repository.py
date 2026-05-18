from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    BehaviorMemoryRecord,
    ConsentRecord,
    FeedbackRecord,
    GoalRecord,
    LifeScheduleRecord,
    MemoryEdgeRecord,
    MemoryNodeRecord,
    ProfileRecord,
    ProgressLogRecord,
    ResponseFeedbackRecord,
    RunMetricRecord,
    TraceRecord,
    UserRecord,
)
from app.schemas.consent import Consent
from app.schemas.agent import AgentTrace
from app.schemas.feedback import Feedback
from app.schemas.goal import Goal
from app.schemas.life_schedule import LifeSchedule
from app.schemas.memory import BehaviorMemory, MemoryEdge, MemoryNode, ProgressLog
from app.schemas.profile import UserProfile


def save_profile(db: Session, profile: UserProfile, user_id: str | None = None) -> ProfileRecord:
    record = ProfileRecord(
        user_id=user_id,
        display_name=profile.display_name,
        age=profile.age,
        city=profile.city,
        timezone=profile.timezone,
        occupation=profile.occupation,
        work_status=profile.work_status,
        profile_json=profile.model_dump(mode="json"),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_goal(db: Session, goal: Goal, user_id: str | None = None) -> GoalRecord:
    record = GoalRecord(user_id=user_id, title=goal.title, payload=goal.model_dump(mode="json"))
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_life_schedule(db: Session, schedule: LifeSchedule) -> LifeScheduleRecord:
    blocks_json = {
        "weekday_blocks": [block.model_dump(mode="json") for block in schedule.weekday_blocks],
        "weekend_blocks": [block.model_dump(mode="json") for block in schedule.weekend_blocks],
        "flexible_windows": [block.model_dump(mode="json") for block in schedule.flexible_windows],
    }
    metrics_json = {
        "total_sleep_minutes": schedule.total_sleep_minutes,
        "total_work_minutes": schedule.total_work_minutes,
        "total_free_minutes": schedule.total_free_minutes,
        "overload_threshold_minutes": schedule.overload_threshold_minutes,
        "warnings": schedule.warnings,
    }
    record = LifeScheduleRecord(
        user_id=schedule.user_id,
        schedule_name=schedule.schedule_name,
        timezone=schedule.timezone,
        blocks_json=blocks_json,
        metrics_json=metrics_json,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_feedback(db: Session, feedback: Feedback) -> FeedbackRecord:
    record = FeedbackRecord(goal_title=feedback.goal_title, payload=feedback.model_dump(mode="json"))
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_plan_payload(db: Session, user_id: str, title: str, payload: dict) -> GoalRecord:
    record = GoalRecord(user_id=user_id, title=title, payload=payload)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def load_latest_profile(db: Session, user_id: str) -> ProfileRecord | None:
    return (
        db.query(ProfileRecord)
        .filter(ProfileRecord.user_id == user_id)
        .order_by(ProfileRecord.id.desc())
        .first()
    )


def load_latest_life_schedule(db: Session, user_id: str) -> LifeScheduleRecord | None:
    return (
        db.query(LifeScheduleRecord)
        .filter(LifeScheduleRecord.user_id == user_id)
        .order_by(LifeScheduleRecord.id.desc())
        .first()
    )


def load_latest_plan(db: Session, user_id: str) -> GoalRecord | None:
    return (
        db.query(GoalRecord)
        .filter(GoalRecord.user_id == user_id)
        .order_by(GoalRecord.id.desc())
        .first()
    )


def load_latest_progress_log(db: Session, user_id: str) -> ProgressLogRecord | None:
    return (
        db.query(ProgressLogRecord)
        .filter(ProgressLogRecord.user_id == user_id)
        .order_by(ProgressLogRecord.id.desc())
        .first()
    )


def load_behavior_memories(db: Session, user_id: str) -> list[BehaviorMemoryRecord]:
    return (
        db.query(BehaviorMemoryRecord)
        .filter(BehaviorMemoryRecord.user_id == user_id)
        .order_by(BehaviorMemoryRecord.id.desc())
        .all()
    )


def create_user(db: Session, email: str, password_hash: str) -> UserRecord:
    record = UserRecord(email=email.strip().lower(), password_hash=password_hash)
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValueError("User already exists") from None
    db.refresh(record)
    return record


def get_user_by_email(db: Session, email: str) -> UserRecord | None:
    return db.query(UserRecord).filter(UserRecord.email == email.strip().lower()).first()


def save_progress_log(db: Session, progress_log: ProgressLog) -> ProgressLogRecord:
    payload = progress_log.model_dump(mode="json")
    record = ProgressLogRecord(
        user_id=progress_log.user_id,
        date=progress_log.date.isoformat(),
        completed_tasks=progress_log.completed_tasks,
        missed_tasks=progress_log.missed_tasks,
        energy_score=progress_log.energy_score,
        mood=progress_log.mood,
        stress_score=progress_log.stress_score,
        sleep_quality=progress_log.sleep_quality,
        notes=progress_log.notes,
        source=progress_log.source,
        payload=payload,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_behavior_memory(db: Session, memory: BehaviorMemory) -> BehaviorMemoryRecord:
    record = BehaviorMemoryRecord(
        user_id=memory.user_id,
        observation=memory.observation,
        category=memory.category,
        confidence=_confidence_to_int(memory.confidence),
        source=memory.source,
        created_at=memory.created_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_memory_node(db: Session, node: MemoryNode) -> MemoryNodeRecord:
    existing = db.get(MemoryNodeRecord, node.id)
    if existing:
        existing.user_id = node.user_id
        existing.type = node.type
        existing.text = node.text
        existing.confidence = _confidence_to_int(node.confidence)
        existing.created_at = node.created_at
        db.commit()
        db.refresh(existing)
        return existing
    record = MemoryNodeRecord(
        id=node.id,
        user_id=node.user_id,
        type=node.type,
        text=node.text,
        confidence=_confidence_to_int(node.confidence),
        created_at=node.created_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_memory_edge(db: Session, edge: MemoryEdge) -> MemoryEdgeRecord:
    record = MemoryEdgeRecord(
        source_node_id=edge.source_node_id,
        target_node_id=edge.target_node_id,
        relation_type=edge.relation_type,
        confidence=_confidence_to_int(edge.confidence),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_trace(db: Session, trace: AgentTrace) -> TraceRecord:
    record = TraceRecord(**trace.model_dump(mode="python"))
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def save_run_metrics(db: Session, metrics: dict) -> RunMetricRecord:
    record = RunMetricRecord(**metrics)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def load_latest_run_metrics(db: Session, limit: int = 20) -> list[RunMetricRecord]:
    return db.query(RunMetricRecord).order_by(RunMetricRecord.id.desc()).limit(limit).all()


def load_run_metric_summary(db: Session, limit: int = 50) -> dict:
    records = load_latest_run_metrics(db, limit=limit)
    if not records:
        return {
            "run_count": 0,
            "average_latency_ms": 0,
            "success_rate": 0,
            "llm_call_count": 0,
            "fallback_count": 0,
            "cache_hit_count": 0,
            "cache_miss_count": 0,
            "tokens_estimated": 0,
            "latest_resource_snapshot": {},
        }
    successes = sum(1 for record in records if record.status == "success")
    total_duration = sum(record.duration_ms for record in records)
    return {
        "run_count": len(records),
        "average_latency_ms": round(total_duration / len(records)),
        "success_rate": round(successes / len(records), 2),
        "llm_call_count": sum(record.llm_call_count for record in records),
        "fallback_count": sum(record.fallback_count for record in records),
        "cache_hit_count": sum(getattr(record, "cache_hit_count", 0) for record in records),
        "cache_miss_count": sum(getattr(record, "cache_miss_count", 0) for record in records),
        "tokens_estimated": sum(record.tokens_estimated for record in records),
        "latest_resource_snapshot": records[0].resource_snapshot or {},
    }


def save_response_feedback(
    db: Session,
    request_id: str,
    plan_id: int | None,
    rating: int,
    usefulness_score: int,
    realism_score: int,
    comment: str = "",
) -> ResponseFeedbackRecord:
    record = ResponseFeedbackRecord(
        request_id=request_id,
        plan_id=plan_id,
        rating=rating,
        usefulness_score=usefulness_score,
        realism_score=realism_score,
        comment=comment,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def load_response_feedback(db: Session, limit: int = 50) -> list[ResponseFeedbackRecord]:
    return db.query(ResponseFeedbackRecord).order_by(ResponseFeedbackRecord.id.desc()).limit(limit).all()


def save_consent(db: Session, consent: Consent) -> ConsentRecord:
    record = ConsentRecord(**consent.model_dump(mode="python"))
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def load_latest_consents(db: Session, user_id: str) -> dict[str, ConsentRecord]:
    records = (
        db.query(ConsentRecord)
        .filter(ConsentRecord.user_id == user_id)
        .order_by(ConsentRecord.id.desc())
        .all()
    )
    latest: dict[str, ConsentRecord] = {}
    for record in records:
        latest.setdefault(record.consent_type, record)
    return latest


def clear_traces(db: Session) -> int:
    count = db.query(TraceRecord).delete()
    db.commit()
    return count


def delete_personal_memory(db: Session, user_id: str) -> dict[str, int]:
    counts = {
        "behavior_memories": db.query(BehaviorMemoryRecord).filter(BehaviorMemoryRecord.user_id == user_id).delete(),
        "memory_edges": 0,
        "memory_nodes": db.query(MemoryNodeRecord).filter(MemoryNodeRecord.user_id == user_id).delete(),
        "progress_logs": db.query(ProgressLogRecord).filter(ProgressLogRecord.user_id == user_id).delete(),
    }
    db.commit()
    return counts


def export_user_data(db: Session, user_id: str) -> dict:
    return {
        "profiles": [record.profile_json for record in db.query(ProfileRecord).filter(ProfileRecord.user_id == user_id).all()],
        "life_schedules": [
            {
                "schedule_name": record.schedule_name,
                "timezone": record.timezone,
                "blocks_json": record.blocks_json,
                "metrics_json": record.metrics_json,
            }
            for record in db.query(LifeScheduleRecord).filter(LifeScheduleRecord.user_id == user_id).all()
        ],
        "goals": [record.payload for record in db.query(GoalRecord).filter(GoalRecord.user_id == user_id).all()],
        "progress_logs": [record.payload for record in db.query(ProgressLogRecord).filter(ProgressLogRecord.user_id == user_id).all()],
        "behavior_memories": [
            {
                "observation": record.observation,
                "category": record.category,
                "confidence": record.confidence,
                "source": record.source,
                "created_at": record.created_at.isoformat() if record.created_at else None,
            }
            for record in db.query(BehaviorMemoryRecord).filter(BehaviorMemoryRecord.user_id == user_id).all()
        ],
        "consents": [
            {
                "consent_type": record.consent_type,
                "granted": record.granted,
                "timestamp": record.timestamp.isoformat(),
            }
            for record in db.query(ConsentRecord).filter(ConsentRecord.user_id == user_id).all()
        ],
    }


def _confidence_to_int(confidence: float) -> int:
    return round(confidence * 100)
