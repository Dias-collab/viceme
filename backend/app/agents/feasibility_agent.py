import json

from app.agents.base import AgentResult, BaseAgent
from app.agents.llm_utils import safe_llm_json_call


class FeasibilityAgent(BaseAgent):
    name = "feasibility_agent"

    def run(self, context: dict) -> AgentResult:
        life_schedule = context.get("life_schedule") or {}
        schedule_warnings = []
        if hasattr(life_schedule, "warnings"):
            schedule_warnings = life_schedule.warnings
        elif isinstance(life_schedule, dict):
            schedule_warnings = life_schedule.get("warnings", [])

        warnings = list(schedule_warnings)
        context_payload = context.get("context", {})
        capacity = context_payload.get("capacity", {}) if isinstance(context_payload, dict) else {}
        if capacity.get("goal_capacity_minutes", 999) < 30:
            warnings.append("Goal planning capacity is low.")
        goal_text = self._goal_text(context.get("goal", ""))
        feasibility = self._evaluate_feasibility(goal_text=goal_text, capacity=capacity)
        warnings.extend(feasibility["warnings"])
        fallback = {
            "feasibility_score": feasibility["feasibility_score"],
            "overload_risk": feasibility["overload_risk"],
            "reasoning": feasibility["recommendation"],
            "missing_information": [],
            "recommended_scope_change": feasibility["recommendation"],
        }
        llm_payload, llm_trace = safe_llm_json_call(
            self.llm,
            prompt=self._build_prompt(context=context, baseline=feasibility, warnings=warnings),
            fallback=fallback,
        )
        merged_feasibility = self._merge_with_safety_baseline(
            baseline=feasibility,
            llm_payload=llm_payload,
        )

        payload = {
            "feasibility_statement": "Build a realistic plan that respects schedule capacity and recovery.",
            "warnings": warnings,
            "feasibility": {
                "feasibility_score": merged_feasibility["feasibility_score"],
                "overload_risk": merged_feasibility["overload_risk"],
                "recommendation": merged_feasibility["recommended_scope_change"],
                "reasoning": merged_feasibility["reasoning"],
                "missing_information": merged_feasibility["missing_information"],
            },
            "llm_reasoning": merged_feasibility["reasoning"],
            "safety_baseline": feasibility,
            "received": {
                "profile": "profile" in context,
                "life_schedule": "life_schedule" in context,
                "context": "context" in context,
            },
        }
        return AgentResult(
            name=self.name,
            output=json.dumps(payload, ensure_ascii=True),
            llm_trace=llm_trace,
            cache_hit=bool(llm_trace.get("cache_hit")),
            cache_miss=bool(llm_trace.get("cache_miss")),
        )

    def _goal_text(self, goal) -> str:
        if isinstance(goal, str):
            return goal
        if hasattr(goal, "model_dump"):
            goal = goal.model_dump(mode="json")
        if isinstance(goal, dict):
            return " ".join(str(value) for value in goal.values() if value)
        return ""

    def _evaluate_feasibility(self, goal_text: str, capacity: dict) -> dict:
        normalized = goal_text.lower()
        goal_capacity = int(capacity.get("goal_capacity_minutes", capacity.get("daily_capacity_minutes", 120)))

        if _is_unrealistic_scope_with_short_deadline(normalized):
            return {
                "feasibility_score": 0.12,
                "overload_risk": "high",
                "recommendation": "Goal scope is unrealistic; extend the deadline and reduce intensity.",
                "warnings": ["Goal appears impossible within the requested timeframe."],
            }
        if goal_capacity < 30:
            return {
                "feasibility_score": 0.35,
                "overload_risk": "high",
                "recommendation": "Goal is only possible with very short sessions or a deadline extension.",
                "warnings": ["Available goal capacity is too low for an aggressive plan."],
            }
        if capacity.get("sleep_minutes", 999) < 420 or capacity.get("work_minutes", 0) > 720:
            return {
                "feasibility_score": 0.4,
                "overload_risk": "high",
                "recommendation": "Goal should be reduced until sleep and fixed commitments are safer.",
                "warnings": ["Schedule is overloaded or sleep is below safe planning baseline."],
            }
        if goal_capacity < 90:
            return {
                "feasibility_score": 0.62,
                "overload_risk": "medium",
                "recommendation": "Goal is possible if daily sessions stay under 30 minutes.",
                "warnings": [],
            }
        return {
            "feasibility_score": 0.82,
            "overload_risk": "low",
            "recommendation": "Goal is feasible with a normal daily practice rhythm.",
            "warnings": [],
        }

    def _build_prompt(self, context: dict, baseline: dict, warnings: list[str]) -> str:
        return (
            "You are VICEME Feasibility Agent. Return ONLY valid JSON with keys: "
            "feasibility_score, overload_risk, reasoning, missing_information, recommended_scope_change. "
            "Use overload_risk only as low, medium, or high. Do not ignore safety warnings. "
            f"Context JSON: {json.dumps(_json_safe(context), ensure_ascii=True, default=str)[:3000]}. "
            f"Deterministic safety baseline: {json.dumps(baseline, ensure_ascii=True)}. "
            f"Warnings: {json.dumps(warnings, ensure_ascii=True)}."
        )

    def _merge_with_safety_baseline(self, baseline: dict, llm_payload: dict) -> dict:
        risk_rank = {"low": 0, "medium": 1, "high": 2}
        baseline_risk = baseline.get("overload_risk", "medium")
        llm_risk = str(llm_payload.get("overload_risk", baseline_risk)).lower()
        if llm_risk not in risk_rank:
            llm_risk = baseline_risk
        final_risk = baseline_risk if risk_rank[baseline_risk] >= risk_rank[llm_risk] else llm_risk
        baseline_score = float(baseline.get("feasibility_score", 0.5))
        llm_score = _clamp_float(llm_payload.get("feasibility_score", baseline_score))
        final_score = min(baseline_score, llm_score) if baseline_risk == "high" else llm_score
        return {
            "feasibility_score": round(final_score, 2),
            "overload_risk": final_risk,
            "reasoning": str(llm_payload.get("reasoning") or baseline.get("recommendation", "")),
            "missing_information": list(llm_payload.get("missing_information") or []),
            "recommended_scope_change": str(
                llm_payload.get("recommended_scope_change") or baseline.get("recommendation", "")
            ),
        }


def _clamp_float(value) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.5


def _json_safe(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _is_unrealistic_scope_with_short_deadline(normalized_goal: str) -> bool:
    """Detect obviously unrealistic goal/deadline pairs without flagging benign time phrases.

    The previous implementation treated any phrase such as "3 days" as impossible.
    That is brittle: "I have 3 days free to study" is a useful capacity signal, not
    an impossible goal. This classifier requires both a short-deadline expression
    and an ambitious scope marker.
    """
    import re

    benign_time_contexts = [
        r"\bi\s+have\s+[1-3]\s+days?\s+(?:free|off|available)\b",
        r"\b[1-3]\s+days?\s+(?:free|off|available|per\s+week|a\s+week)\b",
    ]
    if any(re.search(pattern, normalized_goal) for pattern in benign_time_contexts):
        return False

    short_deadline_patterns = [
        r"\bin\s+[1-3]\s+(?:day|hour)s?\b",
        r"\bin\s+one\s+night\b",
        r"\bovernight\b",
        r"\bby\s+tomorrow(?:\s+morning)?\b",
    ]
    ambitious_scope_patterns = [
        r"\bfluent\b",
        r"\bsenior[-\s]?level\b",
        r"\bfrom\s+scratch\s+to\s+(?:conversational|advanced|professional)\b",
        r"\bbuild\b.*\b(?:ai\s+)?product\b",
        r"\bmaster\b",
        r"\bexpert\b",
        r"\b5000\s+words\b",
    ]
    has_short_deadline = any(re.search(pattern, normalized_goal) for pattern in short_deadline_patterns)
    has_ambitious_scope = any(re.search(pattern, normalized_goal) for pattern in ambitious_scope_patterns)
    return has_short_deadline and has_ambitious_scope
