import json

from app.agents.feasibility_agent import FeasibilityAgent
from app.agents.planning_agent import PlanningAgent
from app.llm.base import LLMProvider


class StaticLLM(LLMProvider):
    provider_name = "static"
    model_name = "json-model"

    def __init__(self, payload: dict | str):
        self.payload = payload
        self.calls = 0

    def complete(self, prompt: str) -> str:
        self.calls += 1
        if isinstance(self.payload, str):
            return self.payload
        return json.dumps(self.payload)


def test_feasibility_agent_uses_llm_reasoning():
    llm = StaticLLM(
        {
            "feasibility_score": 0.7,
            "overload_risk": "medium",
            "reasoning": "The goal can fit if sessions remain short.",
            "missing_information": ["deadline"],
            "recommended_scope_change": "Keep daily sessions under 30 minutes.",
        }
    )

    result = FeasibilityAgent(llm).run(
        {
            "goal": {"title": "Improve English speaking"},
            "context": {"capacity": {"goal_capacity_minutes": 60, "sleep_minutes": 480}},
        }
    )
    payload = json.loads(result.output)

    assert llm.calls == 1
    assert result.llm_trace["llm_used"] is True
    assert payload["feasibility"]["reasoning"] == "The goal can fit if sessions remain short."
    assert payload["feasibility"]["missing_information"] == ["deadline"]


def test_impossible_goal_remains_high_risk_even_if_llm_says_possible():
    llm = StaticLLM(
        {
            "feasibility_score": 0.95,
            "overload_risk": "low",
            "reasoning": "This is easy.",
            "missing_information": [],
            "recommended_scope_change": "No change.",
        }
    )

    result = FeasibilityAgent(llm).run(
        {
            "goal": {"title": "Become fluent in Japanese in 3 days"},
            "context": {"capacity": {"goal_capacity_minutes": 120, "sleep_minutes": 480}},
        }
    )
    payload = json.loads(result.output)

    assert payload["feasibility"]["overload_risk"] == "high"
    assert payload["feasibility"]["feasibility_score"] == 0.12
    assert "Goal appears impossible" in payload["warnings"][0]


def test_three_free_days_capacity_signal_is_not_marked_impossible():
    llm = StaticLLM(
        {
            "feasibility_score": 0.82,
            "overload_risk": "low",
            "reasoning": "The user has useful available time.",
            "missing_information": [],
            "recommended_scope_change": "Use the free days for focused sessions.",
        }
    )

    result = FeasibilityAgent(llm).run(
        {
            "goal": {"title": "I have 3 days free to study Python basics"},
            "context": {"capacity": {"goal_capacity_minutes": 120, "sleep_minutes": 480}},
        }
    )
    payload = json.loads(result.output)

    assert payload["feasibility"]["overload_risk"] == "low"
    assert payload["feasibility"]["feasibility_score"] == 0.82
    assert not any("impossible" in warning.lower() for warning in payload["warnings"])


def test_planning_agent_uses_llm_daily_plan_shape():
    llm = StaticLLM(
        {
            "monthly_plan": ["Month from LLM"],
            "weekly_plan": ["Week from LLM"],
            "daily_plan": {
                "minimum": ["Minimum from LLM"],
                "normal": ["Normal from LLM"],
                "overachievement": ["Stretch from LLM"],
            },
            "why_this_plan": "It uses capacity and RAG.",
            "risks": ["Low energy"],
            "schedule_change_proposals": [],
        }
    )

    result = PlanningAgent(llm).run(
        {
            "goal": {"title": "Study"},
            "profile": {"display_name": "Aigerim"},
            "life_schedule": {"weekday_blocks": []},
            "context": {"capacity": {"goal_capacity_minutes": 90}},
            "knowledge": {"citations": [{"source": "smart_goals.md"}]},
            "feasibility": {"feasibility": {"overload_risk": "low"}},
        }
    )
    payload = json.loads(result.output)

    assert llm.calls == 1
    assert payload["daily_plan"]["minimum"] == ["Minimum from LLM"]
    assert payload["daily_plan"]["normal"] == ["Normal from LLM"]
    assert payload["daily_plan"]["overachievement"] == ["Stretch from LLM"]
    assert payload["why_this_plan"] == "It uses capacity and RAG."


def test_planning_agent_falls_back_when_llm_returns_invalid_json():
    result = PlanningAgent(StaticLLM("not json")).run(
        {
            "goal": {"title": "Study"},
            "context": {"capacity": {"goal_capacity_minutes": 90}},
            "knowledge": {"citations": [{"source": "smart_goals.md"}]},
            "feasibility": {"feasibility": {"overload_risk": "low"}},
        }
    )
    payload = json.loads(result.output)

    assert result.llm_trace["fallback_used"] is True
    assert payload["daily_plan"]["minimum"]
    assert payload["daily_plan"]["normal"]
    assert payload["daily_plan"]["overachievement"]
