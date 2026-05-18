from pydantic import BaseModel, Field


class VoiceTranscript(BaseModel):
    text: str = Field(min_length=1)
    language: str = Field(min_length=2)
    confidence: float = Field(ge=0, le=1)
    provider: str = Field(min_length=1)
    duration_seconds: float = Field(ge=0)
