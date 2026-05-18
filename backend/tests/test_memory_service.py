from datetime import date

from app.memory.service import (
    create_memory_edges,
    extract_behavior_memories,
    retrieve_personal_memory,
    save_behavior_memory,
    save_progress_log,
    upsert_memory_to_chroma,
)
from app.rag.personal_memory_store import PERSONAL_MEMORY_COLLECTION, get_personal_memory_store
from app.schemas.memory import ProgressLog
from app.db.session import SessionLocal, init_db


def test_extract_behavior_memories_from_low_energy_progress_log():
    log = ProgressLog(
        user_id="user-1",
        date=date(2026, 5, 13),
        completed_tasks=["minimum"],
        missed_tasks=["normal study"],
        energy_score=2,
        mood="tired",
        stress_score=4,
        sleep_quality=2,
        notes="Only did minimum.",
    )

    memories = extract_behavior_memories(log)

    assert any("energy_score <= 2" in memory.observation for memory in memories)
    assert {memory.category for memory in memories} >= {"pattern", "risk", "constraint"}


def test_upsert_memory_to_personal_chroma_and_retrieve():
    store = get_personal_memory_store()
    assert store.collection_name == PERSONAL_MEMORY_COLLECTION
    memory = extract_behavior_memories(
        ProgressLog(
            user_id="user-1",
            date=date(2026, 5, 13),
            completed_tasks=[],
            missed_tasks=["study"],
            energy_score=2,
            mood="tired",
            stress_score=3,
            sleep_quality=3,
        )
    )[0]

    result = upsert_memory_to_chroma(memory)
    retrieved = retrieve_personal_memory("misses study tasks after work energy", top_k=1)

    assert result["collection_name"] == PERSONAL_MEMORY_COLLECTION
    assert retrieved[0]["source"] == "progress_log"
    assert "misses study tasks" in retrieved[0]["text"]


def test_create_memory_edges_between_related_memories():
    log = ProgressLog(
        user_id="user-1",
        date=date(2026, 5, 13),
        completed_tasks=[],
        missed_tasks=["study"],
        energy_score=2,
        mood="tired",
        stress_score=4,
        sleep_quality=2,
    )

    edges = create_memory_edges(extract_behavior_memories(log))

    assert any(edge.relation_type == "correlates_with" for edge in edges)


def test_memory_service_saves_progress_and_behavior_memory_to_db():
    init_db()
    db = SessionLocal()
    try:
        log = ProgressLog(
            user_id="user-1",
            date=date(2026, 5, 13),
            completed_tasks=[],
            missed_tasks=["study"],
            energy_score=2,
            mood="tired",
            stress_score=4,
            sleep_quality=2,
        )
        progress_record = save_progress_log(db, log)
        memory_record = save_behavior_memory(db, extract_behavior_memories(log)[0])

        assert progress_record.id
        assert memory_record.id
    finally:
        db.close()
