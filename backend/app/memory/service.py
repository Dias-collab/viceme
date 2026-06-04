from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.repository import (
    save_behavior_memory as save_behavior_memory_record,
    save_memory_edge,
    save_memory_node,
    save_progress_log as save_progress_log_record,
)
from app.rag.personal_memory_store import get_personal_memory_store
from app.rag.retriever import Retriever
from app.schemas.memory import BehaviorMemory, MemoryEdge, MemoryNode, ProgressLog


def save_progress_log(db: Session, progress_log: ProgressLog):
    return save_progress_log_record(db, progress_log)


def extract_behavior_memories(progress_log: ProgressLog) -> list[BehaviorMemory]:
    memories: list[BehaviorMemory] = []
    text = " ".join(
        [
            progress_log.notes,
            " ".join(progress_log.completed_tasks),
            " ".join(progress_log.missed_tasks),
            progress_log.mood,
        ]
    ).lower()
    missed_text = " ".join(progress_log.missed_tasks).lower()

    if progress_log.missed_tasks and ("after work" in text or "после работы" in text):
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="User often does not study after work; after-work study blocks should be shorter or moved earlier.",
                category="pattern",
                confidence=0.86,
                source="progress_log",
            )
        )
    if ("morning" in text or "утром" in text) and (progress_log.completed_tasks or "focus" in text):
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="User works better in the morning; difficult focus tasks should prefer morning or earliest free windows.",
                category="preference",
                confidence=0.78,
                source="progress_log",
            )
        )
    if "sleep less than 6" in text or "сон меньше 6" in text or "less than 6 hours" in text:
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="If sleep is less than 6 hours, the plan should use minimum mode only.",
                category="constraint",
                confidence=0.9,
                source="progress_log",
            )
        )
    if progress_log.missed_tasks and (
        "long" in text
        or "deep work" in text
        or "длин" in text
        or "сложн" in text
        or any(len(task.split()) >= 5 for task in progress_log.missed_tasks)
    ) and ("evening" in text or "вечер" in text or "after work" in text):
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="Long tasks in the evening tend to fail; split them into 25-35 minute blocks or move them earlier.",
                category="risk",
                confidence=0.84,
                source="progress_log",
            )
        )
    if progress_log.energy_score <= 2 and progress_log.missed_tasks:
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="User often misses study tasks after work when energy_score <= 2.",
                category="pattern",
                confidence=0.82,
                source="progress_log",
            )
        )
    if progress_log.sleep_quality <= 2:
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="Low sleep quality appears to reduce next-day planning capacity; use minimum mode after poor sleep.",
                category="risk",
                confidence=0.74,
                source="progress_log",
            )
        )
    if progress_log.stress_score >= 4:
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="High stress days should include recovery blocks before additional goal work.",
                category="constraint",
                confidence=0.7,
                source="progress_log",
            )
        )
    if not memories:
        memories.append(
            BehaviorMemory(
                user_id=progress_log.user_id,
                observation="User completed progress check-in without strong risk signals.",
                category="event",
                confidence=0.55,
                source="progress_log",
            )
        )
    return memories


def save_behavior_memory(db: Session, memory: BehaviorMemory):
    return save_behavior_memory_record(db, memory)


def upsert_memory_to_chroma(memory: BehaviorMemory) -> dict:
    store = get_personal_memory_store()
    document_id = f"{memory.user_id}-{memory.category}-{abs(hash(memory.observation))}"
    store.add_document(
        document_id=document_id,
        text=memory.observation,
        metadata={
            "user_id": memory.user_id,
            "category": memory.category,
            "source": memory.source,
            "confidence": memory.confidence,
            "created_at": memory.created_at.isoformat(),
        },
    )
    return {"collection_name": store.collection_name, "document_id": document_id, "count": store.count()}


def create_memory_edges(memories: list[BehaviorMemory]) -> list[MemoryEdge]:
    edges: list[MemoryEdge] = []
    for source in memories:
        for target in memories:
            if source is target:
                continue
            relation = _infer_relation(source, target)
            if relation:
                edges.append(
                    MemoryEdge(
                        source_node_id=_memory_node_id(source),
                        target_node_id=_memory_node_id(target),
                        relation_type=relation,
                        confidence=round(min(source.confidence, target.confidence), 2),
                    )
                )
    return edges


def behavior_memory_to_node(memory: BehaviorMemory) -> MemoryNode:
    return MemoryNode(
        id=_memory_node_id(memory),
        user_id=memory.user_id,
        type=memory.category,
        text=memory.observation,
        confidence=memory.confidence,
        created_at=memory.created_at,
    )


def memory_update_from_reflection(user_id: str, update: dict) -> BehaviorMemory:
    return BehaviorMemory(
        user_id=user_id,
        observation=update["observation"],
        category=update["category"],
        confidence=update["confidence"],
        source=update.get("source", "daily_reflection"),
    )


def memory_edge_from_reflection(user_id: str, edge: dict) -> tuple[MemoryNode, MemoryNode, MemoryEdge]:
    source = MemoryNode(
        id=f"{user_id}:event:{abs(hash(edge['source']))}",
        user_id=user_id,
        type="event",
        text=edge["source"],
        confidence=edge["confidence"],
    )
    target = MemoryNode(
        id=f"{user_id}:pattern:{abs(hash(edge['target']))}",
        user_id=user_id,
        type="pattern",
        text=edge["target"],
        confidence=edge["confidence"],
    )
    relation = MemoryEdge(
        source_node_id=source.id,
        target_node_id=target.id,
        relation_type=edge["relation_type"],
        confidence=edge["confidence"],
    )
    return source, target, relation


def save_memory_node_record(db: Session, node: MemoryNode):
    return save_memory_node(db, node)


def retrieve_personal_memory(query: str, top_k: int = 3) -> list[dict]:
    store = get_personal_memory_store()
    return Retriever(store).retrieve(query, top_k=top_k)


def persist_memory_edges(db: Session, edges: list[MemoryEdge]):
    return [save_memory_edge(db, edge) for edge in edges]


def _infer_relation(source: BehaviorMemory, target: BehaviorMemory) -> str | None:
    if source.category == "pattern" and target.category == "risk":
        return "correlates_with"
    if source.category == "constraint" and target.category == "risk":
        return "prevents"
    if source.category == "habit" and target.category == "risk":
        return "conflicts_with"
    return None


def _memory_node_id(memory: BehaviorMemory) -> str:
    return f"{memory.user_id}:{memory.category}:{abs(hash(memory.observation))}"
