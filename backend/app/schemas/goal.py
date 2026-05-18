from datetime import date

from pydantic import BaseModel, Field


class Goal(BaseModel):
    title: str = Field(min_length=3)
    why: str
    target_date: date
    metrics: list[str] = []
    status: str = "draft"
