import json
from datetime import date
from typing import Any

from app.agents.base import AgentResult, BaseAgent
from app.mcp.calendar_client import get_busy_slots, get_calendar_cache_state, suggest_free_slots
from app.mcp.mcp_client import get_city_activities_via_mcp, get_weather_via_mcp
from app.mcp.weather_client import get_weather_cache_state
from app.schemas.life_schedule import LifeSchedule


class ContextAgent(BaseAgent):
    name = "context_agent"

    def run(self, context: dict) -> AgentResult:
        profile = context.get("profile") or context.get("user_profile") or {}
        goal = context.get("goal") or {}
        life_schedule = self._parse_schedule(context.get("life_schedule"))
        request_context = context.get("context", {}) if isinstance(context.get("context"), dict) else {}
        day_answers = request_context.get("day_answers", {}) if isinstance(request_context.get("day_answers"), dict) else {}

        city = self._city(profile, request_context)
        target_date = request_context.get("date") or day_answers.get("date") or date.today().isoformat()
        weather = request_context.get("weather") or day_answers.get("weather") or get_weather_via_mcp(city, date=target_date)
        goal_text = self._goal_text(goal)
        city_recommendations = get_city_activities_via_mcp(city=city, goal=goal_text, weather=weather)
        busy_slots = request_context.get("busy_slots") or day_answers.get("busy_slots") or get_busy_slots(target_date)["busy_slots"]
        calendar = suggest_free_slots(life_schedule=life_schedule, busy_slots=busy_slots) if life_schedule else {
            "busy_slots": busy_slots,
            "available_slots": [],
        }
        warnings = self._build_context_warnings(weather=weather, calendar=calendar)
        proposals = self._build_schedule_change_proposals(weather=weather, calendar=calendar)
        payload = {
            "weather": weather,
            "city_recommendations": city_recommendations,
            "calendar": calendar,
            "context_warnings": warnings,
            "schedule_change_proposals": proposals,
        }
        weather_cache = get_weather_cache_state()
        calendar_cache = get_calendar_cache_state()
        cache_hit = bool(weather_cache.get("cache_hit") or calendar_cache.get("cache_hit"))
        cache_miss = bool(weather_cache.get("cache_miss") or calendar_cache.get("cache_miss"))
        return AgentResult(
            name=self.name,
            output=json.dumps(payload, ensure_ascii=True),
            cache_hit=cache_hit,
            cache_miss=cache_miss,
        )

    def _parse_schedule(self, value: Any) -> LifeSchedule | None:
        if value is None:
            return None
        if isinstance(value, LifeSchedule):
            return value
        return LifeSchedule.model_validate(value)

    def _city(self, profile: Any, context: dict) -> str:
        if context.get("city"):
            return str(context["city"])
        if hasattr(profile, "city"):
            return profile.city
        if isinstance(profile, dict):
            return str(profile.get("city", "Almaty"))
        return "Almaty"

    def _goal_text(self, goal: Any) -> str:
        if isinstance(goal, str):
            return goal
        if hasattr(goal, "model_dump"):
            goal = goal.model_dump(mode="json")
        if isinstance(goal, dict):
            return " ".join(str(value) for key, value in goal.items() if key in {"title", "why", "status"} and value)
        return ""

    def _build_context_warnings(self, weather: dict, calendar: dict) -> list[str]:
        warnings = []
        if str(weather.get("condition", "")).lower() in {"rain", "snow", "storm"}:
            warnings.append("Bad weather may affect commute or outdoor recovery.")
        if not calendar.get("available_slots"):
            warnings.append("Calendar has no available goal-friendly slots.")
        return warnings

    def _build_schedule_change_proposals(self, weather: dict, calendar: dict) -> list[dict]:
        proposals = []
        if str(weather.get("condition", "")).lower() in {"rain", "snow", "storm"}:
            proposals.append(
                {
                    "agent_name": self.name,
                    "change_type": "replace_activity",
                    "target_block_id": "Outdoor activity",
                    "proposed_change": {"replacement": "Indoor recovery", "weather": weather},
                    "reason": "Bad weather detected; outdoor recovery should have an indoor option.",
                    "confidence": 0.74,
                    "risk_level": "medium",
                    "requires_user_confirmation": True,
                    "status": "proposed",
                }
            )
            proposals.append(
                {
                    "agent_name": self.name,
                    "change_type": "add_block",
                    "target_block_id": None,
                    "proposed_change": {
                        "title": "Commute buffer",
                        "category": "commute",
                        "start_time": "08:00",
                        "end_time": "08:20",
                        "is_fixed": True,
                        "notes": weather.get("recommendation", "Add commute buffer."),
                    },
                    "reason": "Bad weather can increase commute time.",
                    "confidence": 0.7,
                    "risk_level": "low",
                    "requires_user_confirmation": False,
                    "status": "proposed",
                }
            )
        if not calendar.get("available_slots"):
            proposals.append(
                {
                    "agent_name": self.name,
                    "change_type": "shorter_sessions",
                    "target_block_id": None,
                    "proposed_change": {"session_minutes": 15},
                    "reason": "Calendar is busy; shorter goal sessions are more realistic.",
                    "confidence": 0.76,
                    "risk_level": "low",
                    "requires_user_confirmation": False,
                    "status": "proposed",
                }
            )
        return proposals
