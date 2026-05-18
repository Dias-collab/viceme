from datetime import date

import pytest
from pydantic import ValidationError

from app.db.models import ProgressLogRecord
from app.db.models import BehaviorMemoryRecord, MemoryEdgeRecord, MemoryNodeRecord
from app.db.repository import save_behavior_memory, save_memory_edge, save_memory_node, save_progress_log
from app.db.session import SessionLocal, init_db
from app.schemas.memory import BehaviorMemory, MemoryEdge, MemoryNode, ProgressLog


def test_progress_log_schema_accepts_mvp_fields():
    log = ProgressLog(
        user_id="user-1",
        date=date(2026, 5, 13),
        completed_tasks=["minimum review"],
        missed_tasks=["normal session"],
        energy_score=3,
        mood="tired",
        stress_score=4,
        sleep_quality=2,
        notes="Needed more recovery.",
    )

    assert log.user_id == "user-1"
    assert log.date.isoformat() == "2026-05-13"


def test_progress_log_rejects_invalid_scores():
    with pytest.raises(ValidationError):
        ProgressLog(
            user_id="user-1",
            date=date(2026, 5, 13),
            energy_score=6,
            mood="ok",
            stress_score=3,
            sleep_quality=3,
        )


def test_save_progress_log_to_sqlite():
    init_db()
    db = SessionLocal()
    try:
        log = ProgressLog(
            user_id="user-1",
            date=date(2026, 5, 13),
            completed_tasks=["minimum review"],
            missed_tasks=[],
            energy_score=4,
            mood="focused",
            stress_score=2,
            sleep_quality=4,
            notes="Good day.",
        )

        record = save_progress_log(db, log)

        saved = db.query(ProgressLogRecord).filter(ProgressLogRecord.id == record.id).first()
        assert saved is not None
        assert saved.user_id == "user-1"
        assert saved.date == "2026-05-13"
        assert saved.payload["mood"] == "focused"
    finally:
        db.close()


def test_behavior_memory_schema_accepts_categories():
    memory = BehaviorMemory(
        user_id="user-1",
        observation="User often has low energy after evening work.",
        category="pattern",
        confidence=0.82,
        source="reflection_agent",
    )

    assert memory.category == "pattern"
    assert memory.confidence == 0.82


def test_memory_node_and_edge_schema_accept_graph_relation():
    source = MemoryNode(id="node-1", user_id="user-1", type="habit", text="Studies at night", confidence=0.7)
    target = MemoryNode(id="node-2", user_id="user-1", type="risk", text="Low sleep quality", confidence=0.8)
    edge = MemoryEdge(source_node_id=source.id, target_node_id=target.id, relation_type="correlates_with", confidence=0.75)

    assert edge.relation_type == "correlates_with"


def test_save_behavior_memory_nodes_and_edges_to_sqlite():
    init_db()
    db = SessionLocal()
    try:
        memory = BehaviorMemory(
            user_id="user-1",
            observation="Rainy commute increases stress.",
            category="risk",
            confidence=0.9,
            source="context_agent",
        )
        source = MemoryNode(id="rainy-commute", user_id="user-1", type="event", text="Rainy commute", confidence=0.8)
        target = MemoryNode(id="stress-risk", user_id="user-1", type="risk", text="Higher stress", confidence=0.9)
        edge = MemoryEdge(
            source_node_id=source.id,
            target_node_id=target.id,
            relation_type="causes",
            confidence=0.72,
        )

        memory_record = save_behavior_memory(db, memory)
        source_record = save_memory_node(db, source)
        target_record = save_memory_node(db, target)
        edge_record = save_memory_edge(db, edge)

        assert db.query(BehaviorMemoryRecord).filter_by(id=memory_record.id).first()
        assert db.query(MemoryNodeRecord).filter_by(id=source_record.id).first()
        assert db.query(MemoryNodeRecord).filter_by(id=target_record.id).first()
        assert db.query(MemoryEdgeRecord).filter_by(id=edge_record.id).first()
        assert memory_record.confidence == 90
        assert edge_record.confidence == 72
    finally:
        db.close()
