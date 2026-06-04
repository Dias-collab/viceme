from datetime import date

from app.agents.reflection_agent import ReflectionAgent
from app.agents.planning_agent import PlanningAgent
from app.db.models import BehaviorMemoryRecord, MemoryEdgeRecord, MemoryNodeRecord, ProgressLogRecord
from app.db.repository import save_memory_edge
from app.db.session import SessionLocal, init_db
from app.llm.mock_provider import MockProvider
from app.memory.service import (
    behavior_memory_to_node,
    create_memory_edges,
    extract_behavior_memories,
    retrieve_personal_memory,
    save_behavior_memory,
    save_memory_node_record,
    save_progress_log,
    upsert_memory_to_chroma,
)
from app.orchestrator.graph import run_daily_reflection_flow
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock
from app.schemas.memory import ProgressLog


def test_progress_log_saved():
    init_db()
    db = SessionLocal()
    try:
        record = save_progress_log(db, _progress_log())

        assert db.query(ProgressLogRecord).filter_by(id=record.id).first()
    finally:
        db.close()


def test_reflection_extracts_behavior_memory():
    result = ReflectionAgent(MockProvider()).run(
        {
            "progress_feedback": {
                "completed_tasks": ["minimum"],
                "missed_tasks": ["evening study"],
                "energy_score": 2,
                "mood": "tired",
                "notes": "Missed evening study.",
            },
            "life_schedule": _schedule().model_dump(mode="json"),
            "plan": {"today": "study"},
            "previous_memory": {"pattern": "low energy after work"},
        }
    )

    assert "User missed evening study tasks when energy was low." in result.output
    assert "correlates_with" in result.output


def test_reflection_extracts_specific_habit_patterns():
    result = ReflectionAgent(MockProvider()).run(
        {
            "progress_feedback": {
                "completed_tasks": ["morning review"],
                "missed_tasks": ["long evening study task"],
                "energy_score": 2,
                "mood": "tired",
                "stress_score": 4,
                "sleep_quality": 2,
                "notes": "After work I missed a long evening deep work task. I work better in the morning. Sleep less than 6 hours.",
            },
            "life_schedule": _schedule().model_dump(mode="json"),
            "plan": {"today": "study"},
        }
    )

    assert "does not study after work" in result.output
    assert "works better in the morning" in result.output
    assert "minimum mode only" in result.output
    assert "Long tasks in the evening tend to fail" in result.output


def test_behavior_memory_saved_to_db():
    init_db()
    db = SessionLocal()
    try:
        memory = extract_behavior_memories(_progress_log())[0]
        record = save_behavior_memory(db, memory)

        assert db.query(BehaviorMemoryRecord).filter_by(id=record.id).first()
    finally:
        db.close()


def test_personal_memory_chroma_retrieves_pattern():
    memory = extract_behavior_memories(_progress_log())[0]
    upsert_memory_to_chroma(memory)

    results = retrieve_personal_memory("misses study tasks after work energy", top_k=1)

    assert results[0]["source"] == "progress_log"
    assert "misses study tasks" in results[0]["text"]


def test_memory_node_and_edge_created():
    init_db()
    db = SessionLocal()
    try:
        memories = extract_behavior_memories(_progress_log())
        nodes = [behavior_memory_to_node(memory) for memory in memories]
        for node in nodes:
            save_memory_node_record(db, node)
        edges = create_memory_edges(memories)
        for edge in edges:
            save_memory_edge(db, edge)

        assert db.query(MemoryNodeRecord).count() >= len(nodes)
        assert db.query(MemoryEdgeRecord).count() >= len(edges)
    finally:
        db.close()


def test_daily_reflection_flow_updates_memory():
    init_db()
    db = SessionLocal()
    try:
        result = run_daily_reflection_flow(
            life_schedule=_schedule(),
            feedback={
                "date": "2026-05-13",
                "completed_tasks": ["minimum"],
                "missed_tasks": ["evening study"],
                "energy_score": 2,
                "mood": "tired",
                "stress_score": 4,
                "sleep_quality": 2,
                "notes": "Missed evening study.",
            },
            plan={"today": "study"},
            previous_memory={"pattern": "low energy after work"},
            db=db,
        )

        assert result["memory_persistence"]["saved"]
        assert result["memory_persistence"]["behavior_memory_ids"]
        assert result["memory_persistence"]["chroma_upserts"]
    finally:
        db.close()


def test_daily_reflection_flow_db_memory_uses_today_when_feedback_date_missing():
    init_db()
    db = SessionLocal()
    try:
        result = run_daily_reflection_flow(
            life_schedule=_schedule(),
            feedback={
                "completed_tasks": ["minimum"],
                "missed_tasks": ["evening study"],
                "energy_score": 2,
                "mood": "tired",
                "stress_score": 4,
                "sleep_quality": 2,
            },
            db=db,
        )

        assert result["memory_persistence"]["saved"]
        saved = db.query(ProgressLogRecord).filter_by(id=result["memory_persistence"]["progress_log_id"]).first()
        assert saved is not None
        assert saved.date
    finally:
        db.close()


def test_retrieved_memory_informs_reflection_or_planning():
    memory = extract_behavior_memories(_progress_log())[0]
    upsert_memory_to_chroma(memory)
    retrieved = retrieve_personal_memory("low energy after work missed study", top_k=1)

    result = ReflectionAgent(MockProvider()).run(
        {
            "progress_feedback": {
                "completed_tasks": ["minimum"],
                "missed_tasks": ["evening study"],
                "energy_score": 2,
                "mood": "tired",
            },
            "life_schedule": _schedule().model_dump(mode="json"),
            "plan": {"today": "study"},
            "previous_memory": {"retrieved": retrieved},
        }
    )

    assert retrieved[0]["text"]
    assert '"previous_memory": true' in result.output


def test_personal_memory_changes_planning_rules():
    result = PlanningAgent(MockProvider()).run(
        {
            "goal": {"title": "Study 1 hour every evening"},
            "life_schedule": _schedule().model_dump(mode="json"),
            "knowledge": {"citations": [{"source": "habit_formation.md"}]},
            "memory": {
                "personal_memory": [
                    {
                        "observation": "User often does not study after work; after-work study blocks should be shorter or moved earlier."
                    },
                    {
                        "observation": "User works better in the morning; difficult focus tasks should prefer morning or earliest free windows."
                    },
                    {
                        "observation": "If sleep is less than 6 hours, the plan should use minimum mode only."
                    },
                    {
                        "observation": "Long tasks in the evening tend to fail; split them into 25-35 minute blocks or move them earlier."
                    },
                ]
            },
        }
    )

    output = result.output
    assert "after-work study blocks often fail" in output
    assert "earliest free window" in output
    assert "minimum mode only" in output
    assert "25-35 minute blocks" in output
    assert "morning_or_earliest_free_window" in output


def _progress_log() -> ProgressLog:
    return ProgressLog(
        user_id="user-1",
        date=date(2026, 5, 13),
        completed_tasks=["minimum"],
        missed_tasks=["evening study"],
        energy_score=2,
        mood="tired",
        stress_score=4,
        sleep_quality=2,
        notes="Missed evening study.",
    )


def _schedule() -> LifeSchedule:
    return LifeSchedule(
        user_id="user-1",
        schedule_name="Default",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time="09:00", end_time="17:00"),
        ],
    )
