from pydantic import BaseModel, Field


class PlanStep(BaseModel):
    title: str
    effort_minutes: int = Field(gt=0)
    depends_on: list[str] = []


class Plan(BaseModel):
    goal_title: str
    steps: list[PlanStep] = Field(default_factory=list)
    risks: list[str] = []
