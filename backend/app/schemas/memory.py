from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, Field


MemoryCategory = Literal["habit", "preference", "event", "constraint", "pattern", "risk"]
MemoryRelationType = Literal["causes", "correlates_with", "prevents", "improves", "conflicts_with"]


class ProgressLog(BaseModel):
    user_id: str = Field(min_length=1)
    date: date
    completed_tasks: list[str] = Field(default_factory=list)
    missed_tasks: list[str] = Field(default_factory=list)
    energy_score: int = Field(ge=1, le=5)
    mood: str = Field(min_length=1)
    stress_score: int = Field(ge=1, le=5)
    sleep_quality: int = Field(ge=1, le=5)
    notes: str = ""
    source: str = "manual"


class BehaviorMemory(BaseModel):
    user_id: str = Field(min_length=1)
    observation: str = Field(min_length=1)
    category: MemoryCategory
    confidence: float = Field(ge=0, le=1)
    source: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class MemoryNode(BaseModel):
    id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    type: MemoryCategory
    text: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class MemoryEdge(BaseModel):
    source_node_id: str = Field(min_length=1)
    target_node_id: str = Field(min_length=1)
    relation_type: MemoryRelationType
    confidence: float = Field(ge=0, le=1)
