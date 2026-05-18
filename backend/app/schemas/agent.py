from datetime import UTC, datetime

from pydantic import BaseModel, Field


class AgentTrace(BaseModel):
    agent_name: str
    trigger_type: str | None = None
    input_summary: str
    output_summary: str
    latency_ms: float = 0.0
    status: str = "success"
    error: str | None = None
    tokens_estimated: int = 0
    llm_used: bool = False
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_latency_ms: float = 0.0
    llm_prompt_preview: str = ""
    llm_response_preview: str = ""
    llm_fallback_used: bool = False
    llm_error: str | None = None
    cache_hit: bool = False
    cache_miss: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
