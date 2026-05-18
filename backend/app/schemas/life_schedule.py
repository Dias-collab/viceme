from datetime import time
from typing import Literal

from pydantic import BaseModel, Field, model_validator


ScheduleCategory = Literal[
    "sleep",
    "work",
    "commute",
    "meal",
    "rest",
    "routine",
    "free",
    "goal",
    "custom",
]


class ScheduleBlock(BaseModel):
    title: str = Field(min_length=1)
    category: ScheduleCategory
    start_time: time
    end_time: time
    is_fixed: bool = True
    energy_level: int | None = Field(default=None, ge=1, le=5)
    location: str | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def validate_time_range(self) -> "ScheduleBlock":
        if self.start_time == self.end_time:
            raise ValueError("start_time and end_time must be different")
        return self


class LifeSchedule(BaseModel):
    user_id: str = Field(min_length=1)
    schedule_name: str = Field(min_length=1)
    timezone: str = Field(min_length=1)
    weekday_blocks: list[ScheduleBlock] = Field(default_factory=list)
    weekend_blocks: list[ScheduleBlock] = Field(default_factory=list)
    flexible_windows: list[ScheduleBlock] = Field(default_factory=list)
    total_sleep_minutes: int = Field(default=0, ge=0)
    total_work_minutes: int = Field(default=0, ge=0)
    total_free_minutes: int = Field(default=0, ge=0)
    overload_threshold_minutes: int = Field(default=600, ge=0)
    warnings: list[str] = Field(default_factory=list)
