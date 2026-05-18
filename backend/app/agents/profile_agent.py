import json
from typing import Any

from app.agents.base import AgentResult, BaseAgent
from app.schemas.profile import UserProfile


class ProfileAgent(BaseAgent):
    name = "profile_agent"

    def run(self, context: dict) -> AgentResult:
        if "profile" not in context:
            return AgentResult(
                name=self.name,
                output=json.dumps({"profile": None, "message": "No profile provided."}, ensure_ascii=True),
            )

        profile = self.validate_and_normalize(context["profile"])
        return AgentResult(
            name=self.name,
            output=json.dumps({"profile": profile.model_dump(mode="json")}, ensure_ascii=True),
        )

    def validate_and_normalize(self, profile_input: UserProfile | dict[str, Any]) -> UserProfile:
        profile = profile_input if isinstance(profile_input, UserProfile) else UserProfile.model_validate(profile_input)
        normalized = profile.model_dump(mode="python")
        for field in ["display_name", "city", "timezone", "work_status", "occupation"]:
            normalized[field] = normalized[field].strip()
        if normalized.get("gender"):
            normalized["gender"] = normalized["gender"].strip().lower()
        return UserProfile.model_validate(normalized)
