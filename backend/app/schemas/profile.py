from pydantic import BaseModel, Field


class UserProfile(BaseModel):
    display_name: str = Field(min_length=1)
    age: int = Field(ge=13, le=100)
    city: str = Field(min_length=1)
    timezone: str = Field(min_length=1)
    work_status: str = Field(min_length=1)
    occupation: str = Field(min_length=1)
    gender: str | None = None
    height_cm: float | None = Field(default=None, gt=0)
    weight_kg: float | None = Field(default=None, gt=0)
    living_situation: str | None = None
    transport_mode: str | None = None
    assets: dict[str, str | int | float | bool | list[str]] = Field(default_factory=dict)
    preferences: dict[str, str | int | float | bool | list[str]] = Field(default_factory=dict)
    health_constraints: list[str] = Field(default_factory=list)
    privacy_settings: dict[str, bool] = Field(default_factory=dict)
