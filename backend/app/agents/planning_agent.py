import json

from app.agents.base import AgentResult, BaseAgent
from app.agents.llm_utils import safe_llm_json_call
from app.agents.proposal_builder import ProposalBuilder


class PlanningAgent(BaseAgent):
    name = "planning_agent"

    def run(self, context: dict) -> AgentResult:
        knowledge = context.get("knowledge")
        if not knowledge:
            return super().run(context)
        if isinstance(knowledge, str):
            knowledge = json.loads(knowledge)
        sources = [citation["source"] for citation in knowledge.get("citations", [])]
        vision = context.get("feasibility") or context.get("vision")
        if isinstance(vision, str):
            try:
                vision = json.loads(vision)
            except json.JSONDecodeError:
                vision = {"raw": vision}
        feasibility = vision.get("feasibility", {}) if isinstance(vision, dict) else {}
        capacity = {}
        if isinstance(context.get("context"), dict):
            capacity = context["context"].get("capacity", {})
        external_context = context.get("context", {}) if isinstance(context.get("context"), dict) else {}
        calendar = external_context.get("calendar", {})
        weather = external_context.get("weather", {})
        city_recommendations = external_context.get("city_recommendations", [])
        goal_capacity = int(capacity.get("goal_capacity_minutes", capacity.get("daily_capacity_minutes", 120)))
        # < 30 min/day: below a single Pomodoro — meaningful learning cannot happen at this intensity
        # < 90 min/day: below recommended deep-work session minimum; medium risk of stall
        capacity_risk = "low"
        if goal_capacity < 30:
            capacity_risk = "high"
        elif goal_capacity < 90:
            capacity_risk = "medium"
        # FeasibilityAgent overload_risk always takes precedence — it accounts for goal complexity
        # beyond raw time (e.g. a 30-day language sprint is high-risk even with 2h free/day)
        if feasibility.get("overload_risk") == "high":
            capacity_risk = "high"
        builder = ProposalBuilder(agent_name=self.name)
        proposals = [
            *builder.goal_block(context=context, capacity_risk=capacity_risk),
            *builder.capacity_risk(capacity_risk),
            *builder.feasibility(feasibility),
            *builder.context(weather=weather, calendar=calendar),
        ]
        minimum_plan = ["Complete one 15-minute focused session"]
        normal_plan = ["Complete two focused sessions and log progress"]
        if calendar.get("busy_slots"):
            minimum_plan.append(f"Avoid calendar busy slots: {', '.join(calendar['busy_slots'])}")
        if city_recommendations:
            normal_plan.append(f"Optional recovery/learning activity: {city_recommendations[0]['title']}")
        if str(weather.get("condition", "")).lower() in {"rain", "snow", "storm"}:
            normal_plan.append("Use indoor recovery instead of outdoor rest")
        memory_warning = self._memory_warning(context.get("memory") or context.get("personal_memory"))
        memory_proposals = builder.memory(memory_warning)
        feedback = context.get("feedback") or {}
        if isinstance(feedback, dict) and (
            int(feedback.get("energy_score", 3)) <= 2
            or int(feedback.get("stress_score", 0)) >= 4
            or int(feedback.get("sleep_quality", 5)) <= 2
            or feedback.get("missed_tasks")
        ):
            minimum_plan = ["One 25-35 minute capstone block only, then recovery"]
            normal_plan = ["Move difficult work earlier if possible", "Keep evening review light"]
        if memory_warning:
            minimum_plan = [memory_warning, *minimum_plan]
            normal_plan = [*self._memory_plan_rules(memory_warning), *normal_plan]
            if capacity_risk == "low":
                capacity_risk = "medium"
        fallback_payload = {
            "summary": "Planning draft created from profile, schedule, feasibility, and retrieved knowledge.",
            "monthly_plan": ["Define the outcome", "Build weekly rhythm", "Review and adjust"],
            "weekly_plan": ["Choose 3 priority sessions", "Protect recovery", "Review progress"],
            "daily_plan": {
                "minimum": minimum_plan,
                "normal": normal_plan,
                "overachievement": ["Add one optional review block if energy stays high"],
            },
            "used_knowledge": [{"source": source} for source in sources],
            "capacity_risk": capacity_risk,
            "feasibility": feasibility,
            "why_this_plan": "This fallback plan respects capacity, calendar conflicts, weather, and retrieved knowledge.",
            "risks": [
                item
                for item in [
                    feasibility.get("recommendation") if feasibility.get("overload_risk") == "high" else None,
                    memory_warning,
                ]
                if item
            ],
            "schedule_change_proposals": [*proposals, *memory_proposals],
            "received": {
                "goal": "goal" in context,
                "profile": "profile" in context,
                "life_schedule": "life_schedule" in context,
                "context": "context" in context,
                "knowledge": bool(knowledge),
                "feasibility": bool(vision),
                "vision": bool(vision),
            },
        }
        llm_plan, llm_trace = safe_llm_json_call(
            self.llm,
            prompt=self._build_planning_prompt(context=context, fallback=fallback_payload),
            fallback=fallback_payload,
        )
        payload = self._merge_llm_plan(
            fallback=fallback_payload,
            llm_plan=llm_plan,
            deterministic_proposals=proposals,
            memory_proposals=memory_proposals,
            sources=sources,
            capacity_risk=capacity_risk,
            feasibility=feasibility,
        )
        return AgentResult(
            name=self.name,
            output=json.dumps(payload, ensure_ascii=True),
            llm_trace=llm_trace,
            cache_hit=bool(llm_trace.get("cache_hit")),
            cache_miss=bool(llm_trace.get("cache_miss")),
        )

    def _memory_warning(self, memory) -> str:
        if not memory:
            return ""
        if isinstance(memory, dict):
            items = memory.get("personal_memory") or memory.get("retrieved") or memory.get("behavior_memories") or []
        elif isinstance(memory, list):
            items = memory
        else:
            items = [memory]
        text = " ".join(
            str(item.get("text") or item.get("observation") or item)
            for item in items
            if item
        ).lower()
        # Compound behavioral pattern check FIRST — highest signal, must not be gated by single-keyword warnings.
        # These markers signal the user repeatedly schedules evening study but skips it.
        if (
            ("evening" in text and "deep work" in text)
            or ("evening" in text and "miss" in text and "study" in text)
            or ("evening" in text and "study" in text and "miss risk" in text)
            or ("after work" in text and "low energy" in text and ("study" in text or "task" in text))
            or ("after work" in text and "energy is low" in text and ("study" in text or "task" in text))
        ):
            return (
                "Based on previous reflections, evening study blocks have a high miss risk. "
                "Recommend shorter sessions or earlier time."
            )

        # Secondary single-keyword signals — collected and returned together.
        warnings = []
        if "does not study after work" in text or ("after work" in text and ("does not study" in text or "miss" in text)):
            warnings.append(
                "Personal memory: after-work study blocks often fail. Prefer morning or earlier free windows."
            )
        if "works better in the morning" in text or ("morning" in text and "better" in text):
            warnings.append(
                "Personal memory: user works better in the morning. Put the hardest task in the earliest realistic window."
            )
        if "sleep is less than 6" in text or ("minimum mode" in text and ("sleep" in text or "poor sleep" in text)):
            warnings.append(
                "Personal memory: if sleep is under 6 hours or sleep quality is poor, use minimum mode only."
            )
        if "long tasks in the evening" in text or ("long" in text and "evening" in text and "fail" in text):
            warnings.append(
                "Personal memory: long evening tasks tend to fail. Split work into 25-35 minute blocks or move it earlier."
            )
        if warnings:
            return " ".join(warnings)

        markers = ["evening", "after work", "low energy", "missed", "study"]
        if any(marker in text for marker in markers) and "miss" in text:
            return (
                "Based on personal memory, this goal has an elevated evening miss risk. "
                "Use shorter sessions or move difficult work earlier."
            )
        return ""

    def _memory_plan_rules(self, memory_warning: str) -> list[str]:
        text = memory_warning.lower()
        rules = []
        if "after-work" in text or "after work" in text:
            rules.append("Avoid heavy after-work study; use a short 25-minute block or move it earlier.")
        if "morning" in text:
            rules.append("Place the hardest focus task in the morning or earliest free window.")
        if "sleep" in text and "minimum" in text:
            rules.append("If sleep is below 6 hours or sleep quality is poor, run minimum mode only.")
        if "long evening" in text or "25-35" in text:
            rules.append("Split long evening tasks into 25-35 minute blocks.")
        if not rules:
            rules.append("Recommend shorter sessions or earlier time based on memory.")
        return rules

    def _build_planning_prompt(self, context: dict, fallback: dict) -> str:
        external_ctx = context.get("context") or {}
        if isinstance(external_ctx, str):
            import json as _json
            try:
                external_ctx = _json.loads(external_ctx)
            except Exception:
                external_ctx = {}

        city_recs = external_ctx.get("city_recommendations", [])
        city_recs_summary = [
            {"title": r.get("title", ""), "type": r.get("type", ""), "reason": r.get("reason", "")}
            for r in (city_recs[:3] if isinstance(city_recs, list) else [])
        ]

        prompt_context = _json_safe(
            {
                "goal": context.get("goal"),
                "profile": context.get("profile"),
                "life_schedule": context.get("life_schedule"),
                "weather": external_ctx.get("weather"),
                "calendar": external_ctx.get("calendar"),
                "city_activities_from_mcp": city_recs_summary,
                "knowledge": context.get("knowledge"),
                "feasibility": context.get("feasibility") or context.get("vision"),
                "personal_memory": context.get("memory") or context.get("personal_memory"),
                "fallback_shape": fallback,
            }
        )
        return (
            "You are VICEME Planning Agent. Return ONLY valid JSON with keys: "
            "monthly_plan, weekly_plan, daily_plan, why_this_plan, risks, schedule_change_proposals. "
            "daily_plan must contain minimum, normal, overachievement arrays. "
            "Use weather, calendar, city_activities_from_mcp (fetched via MCP), "
            "RAG knowledge, feasibility, and personal memory to create a grounded plan. "
            "If city_activities_from_mcp is non-empty, suggest relevant ones in the overachievement track. "
            "Do not directly modify the schedule; only propose ScheduleChangeProposal-like objects. "
            f"Planning context: {json.dumps(prompt_context, ensure_ascii=True, default=str)[:6500]}."
        )

    def _merge_llm_plan(
        self,
        fallback: dict,
        llm_plan: dict,
        deterministic_proposals: list[dict],
        memory_proposals: list[dict],
        sources: list[str],
        capacity_risk: str,
        feasibility: dict,
    ) -> dict:
        daily_plan = llm_plan.get("daily_plan") if isinstance(llm_plan.get("daily_plan"), dict) else {}
        merged = {
            **fallback,
            "monthly_plan": _string_list(llm_plan.get("monthly_plan")) or fallback["monthly_plan"],
            "weekly_plan": _string_list(llm_plan.get("weekly_plan")) or fallback["weekly_plan"],
            "daily_plan": {
                "minimum": _merge_with_memory_guardrail(
                    fallback["daily_plan"]["minimum"],
                    _string_list(daily_plan.get("minimum")),
                ),
                "normal": _merge_with_memory_guardrail(
                    fallback["daily_plan"]["normal"],
                    _string_list(daily_plan.get("normal")),
                ),
                "overachievement": _string_list(daily_plan.get("overachievement"))
                or fallback["daily_plan"]["overachievement"],
            },
            "why_this_plan": str(llm_plan.get("why_this_plan") or fallback["why_this_plan"]),
            "risks": list(dict.fromkeys([*fallback["risks"], *_string_list(llm_plan.get("risks"))])),
            "used_knowledge": [{"source": source} for source in sources],
            "capacity_risk": capacity_risk,
            "feasibility": feasibility,
        }
        llm_proposals = llm_plan.get("schedule_change_proposals")
        if not isinstance(llm_proposals, list):
            llm_proposals = []
        # Deterministic proposals first — safety rules before LLM suggestions.
        # Memory proposals second — behavioral evidence before LLM creativity.
        merged["schedule_change_proposals"] = [*deterministic_proposals, *memory_proposals, *llm_proposals]
        return merged


def _string_list(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)]


def _merge_with_memory_guardrail(fallback_items: list[str], llm_items: list[str]) -> list[str]:
    # Memory-derived warnings (e.g. "evening miss risk") must survive LLM rewriting.
    # If the LLM returns a cleaner plan that drops the warning, users miss actionable feedback.
    guardrails = [item for item in fallback_items if "Based on" in item and "memory" in item or "previous reflections" in item]
    if guardrails:
        return _merge_lists(guardrails, llm_items or fallback_items)
    return llm_items or fallback_items


def _merge_lists(*groups: list[str]) -> list[str]:
    merged: list[str] = []
    seen = set()
    for group in groups:
        for item in group:
            if item and item not in seen:
                merged.append(item)
                seen.add(item)
    return merged


def _json_safe(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


