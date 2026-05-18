from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.schemas.agent import AgentTrace
from app.schemas.feedback import Feedback
from app.schemas.goal import Goal
from app.schemas.life_schedule import LifeSchedule
from app.schemas.profile import UserProfile
from app.safety.pii import redact_pii


TriggerType = Literal[
    "new_goal_submitted",
    "life_schedule_created",
    "daily_feedback_submitted",
    "low_energy_detected",
    "overload_detected",
    "weather_changed",
]


class AgentTrigger(BaseModel):
    trigger_type: TriggerType
    payload: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AgentState(BaseModel):
    request_id: str = Field(default_factory=lambda: str(uuid4()))
    user_profile: UserProfile | dict | None = None
    life_schedule: LifeSchedule | dict | None = None
    goal: Goal | dict | None = None
    context: dict = Field(default_factory=dict)
    knowledge: dict = Field(default_factory=dict)
    feasibility: dict | str | None = None
    vision: dict | str | None = None
    plan: dict = Field(default_factory=dict)
    feedback: Feedback | dict | None = None
    memory: dict = Field(default_factory=dict)
    schedule_change_proposals: list[dict] = Field(default_factory=list)
    traces: list[dict] = Field(default_factory=list)
    errors: list[dict] = Field(default_factory=list)

    def add_trace(self, trace: AgentTrace | dict) -> None:
        if isinstance(trace, AgentTrace):
            self.traces.append(trace.model_dump(mode="json"))
            return
        agent_name = trace.get("agent_name", trace.get("name", "unknown_agent"))
        output = str(trace.get("output", trace.get("output_summary", "")))
        input_summary = str(trace.get("input_summary", self.context.get("flow", "agent workflow")))
        llm_trace = trace.get("llm_trace") or {}
        normalized = AgentTrace(
            agent_name=agent_name,
            trigger_type=self.context.get("trigger_type"),
            input_summary=input_summary[:500],
            output_summary=output[:500],
            latency_ms=float(trace.get("latency_ms", 0.0)),
            status=str(trace.get("status", "success")),
            error=trace.get("error"),
            tokens_estimated=int(trace.get("tokens_estimated", max(1, len(input_summary.split()) + len(output.split())))),
            llm_used=bool(llm_trace.get("llm_used", trace.get("llm_used", False))),
            llm_provider=llm_trace.get("provider", trace.get("llm_provider")),
            llm_model=llm_trace.get("model", trace.get("llm_model")),
            llm_latency_ms=float(llm_trace.get("latency_ms", trace.get("llm_latency_ms", 0.0))),
            llm_prompt_preview=redact_pii(str(llm_trace.get("prompt_preview", trace.get("llm_prompt_preview", ""))))[:500],
            llm_response_preview=redact_pii(str(llm_trace.get("response_preview", trace.get("llm_response_preview", ""))))[:500],
            llm_fallback_used=bool(llm_trace.get("fallback_used", trace.get("llm_fallback_used", False))),
            llm_error=llm_trace.get("error", trace.get("llm_error")),
            cache_hit=bool(llm_trace.get("cache_hit", trace.get("cache_hit", False))),
            cache_miss=bool(llm_trace.get("cache_miss", trace.get("cache_miss", False))),
            created_at=trace.get("created_at", datetime.now(UTC)),
        )
        payload = normalized.model_dump(mode="json")
        payload["name"] = agent_name
        payload["output"] = output
        self.traces.append(payload)

    def add_error(self, source: str, message: str) -> None:
        self.errors.append({"source": source, "message": message})

    def add_schedule_change_proposal(self, proposal: dict) -> None:
        self.schedule_change_proposals.append(proposal)

    def log_decision(self, proposal: dict, decision: str, reason: str) -> None:
        self.memory.setdefault("proposal_decisions", []).append(
            {
                "proposal": proposal,
                "decision": decision,
                "reason": reason,
                "created_at": datetime.now(UTC).isoformat(),
            }
        )

    def to_agent_context(self) -> dict:
        context = {
            "request_id": self.request_id,
            "profile": self.user_profile,
            "life_schedule": self.life_schedule,
            "goal": self.goal,
            "context": self.context,
            "knowledge": self.knowledge,
            "feasibility": self.feasibility,
            "vision": self.vision,
            "plan": self.plan,
            "feedback": self.feedback,
            "memory": self.memory,
            "schedule_change_proposals": self.schedule_change_proposals,
            "traces": self.traces,
            "errors": self.errors,
        }
        return {key: value for key, value in context.items() if value is not None}


ViceMeState = AgentState
