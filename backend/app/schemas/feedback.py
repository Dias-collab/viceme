from pydantic import BaseModel, Field


class Feedback(BaseModel):
    goal_title: str
    rating: int = Field(ge=1, le=5)
    note: str = ""
