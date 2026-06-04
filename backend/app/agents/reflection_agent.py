import json

from app.agents.base import AgentResult, BaseAgent
from app.agents.llm_utils import safe_llm_json_call


class ReflectionAgent(BaseAgent):
    name = "reflection_agent"

    def run(self, context: dict) -> AgentResult:
        feedback = context.get("progress_feedback") or context.get("feedback") or {}
        memory = context.get("previous_memory") or context.get("memory") or {}
        completed_tasks = feedback.get("completed_tasks", [])
        missed_tasks = feedback.get("missed_tasks", [])
        energy_score = int(feedback.get("energy_score", feedback.get("rating", 3)))
        stress_score = int(feedback.get("stress_score", 3))
        sleep_quality = int(feedback.get("sleep_quality", 3))
        mood = feedback.get("mood", "neutral")
        notes = feedback.get("notes", feedback.get("note", ""))
        total_tasks = len(completed_tasks) + len(missed_tasks)
        adherence_score = round(len(completed_tasks) / total_tasks, 2) if total_tasks else 0.0
        overload_signal = (
            energy_score <= 2
            or stress_score >= 4
            or sleep_quality <= 2
            or len(missed_tasks) > len(completed_tasks)
        )
        overload_level = self._overload_level(
            energy_score=energy_score,
            stress_score=stress_score,
            sleep_quality=sleep_quality,
            missed_tasks=missed_tasks,
            completed_tasks=completed_tasks,
        )
        proposals = self._build_schedule_change_proposals(overload_signal, adherence_score)
        memory_updates = self._build_memory_updates(
            completed_tasks=completed_tasks,
            missed_tasks=missed_tasks,
            energy_score=energy_score,
            stress_score=stress_score,
            sleep_quality=sleep_quality,
            notes=notes,
            overload_signal=overload_signal,
        )
        memory_edges = self._build_memory_edges(memory_updates)
        tomorrow_adjustment = self._tomorrow_adjustment(overload_level=overload_level, notes=notes)
        fallback_reflection = {
            "reflection_summary": (
                "Low energy, stress, sleep quality, and missed tasks indicate tomorrow should be reduced."
                if overload_signal
                else "Use progress feedback to adjust the next planning cycle."
            ),
            "behavior_patterns": [item["observation"] for item in memory_updates],
            "memory_updates": memory_updates,
            "tomorrow_adjustment": tomorrow_adjustment,
        }
        llm_reflection, llm_trace = safe_llm_json_call(
            self.llm,
            prompt=self._build_reflection_prompt(
                context=context,
                adherence_score=adherence_score,
                overload_signal=overload_signal,
                fallback=fallback_reflection,
            ),
            fallback=fallback_reflection,
        )
        llm_memory_updates = _memory_updates_from_llm(llm_reflection.get("memory_updates"))
        combined_memory_updates = [*memory_updates, *llm_memory_updates]
        payload = {
            "reflection": str(llm_reflection.get("reflection_summary") or fallback_reflection["reflection_summary"]),
            "reflection_summary": str(llm_reflection.get("reflection_summary") or fallback_reflection["reflection_summary"]),
            "adherence_score": adherence_score,
            "overload_signal": overload_signal,
            "overload_level": overload_level,
            "behavior_patterns": _string_list(llm_reflection.get("behavior_patterns")),
            "memory_updates": combined_memory_updates,
            "memory_edges": memory_edges,
            "schedule_change_proposals": proposals,
            "tomorrow_adjustment": str(
                llm_reflection.get("tomorrow_adjustment") or fallback_reflection["tomorrow_adjustment"]
            ),
            "received": {
                "plan": "plan" in context,
                "progress_feedback": bool(feedback),
                "life_schedule": "life_schedule" in context,
                "previous_memory": bool(memory),
            },
            "feedback_summary": feedback,
            "memory_summary": memory,
        }
        return AgentResult(
            name=self.name,
            output=json.dumps(payload, ensure_ascii=True),
            llm_trace=llm_trace,
            cache_hit=bool(llm_trace.get("cache_hit")),
            cache_miss=bool(llm_trace.get("cache_miss")),
        )

    def _build_memory_updates(
        self,
        completed_tasks: list[str],
        missed_tasks: list[str],
        energy_score: int,
        stress_score: int,
        sleep_quality: int,
        notes: str,
        overload_signal: bool,
    ) -> list[dict]:
        updates = []
        normalized_notes = notes.lower()
        if missed_tasks and energy_score <= 2 and stress_score >= 4 and (
            "after work" in normalized_notes or "evening" in normalized_notes
        ):
            updates.append(
                {
                    "observation": "Evening deep work after high-stress workdays has low reliability.",
                    "category": "pattern",
                    "confidence": 0.84,
                    "source": "daily_reflection",
                }
            )
        if missed_tasks and ("after work" in normalized_notes or "после работы" in normalized_notes):
            updates.append(
                {
                    "observation": "User often does not study after work; after-work study blocks should be shorter or moved earlier.",
                    "category": "pattern",
                    "confidence": 0.86,
                    "source": "daily_reflection",
                }
            )
        if ("morning" in normalized_notes or "утром" in normalized_notes) and completed_tasks:
            updates.append(
                {
                    "observation": "User works better in the morning; difficult focus tasks should prefer morning or earliest free windows.",
                    "category": "preference",
                    "confidence": 0.78,
                    "source": "daily_reflection",
                }
            )
        if (
            "sleep less than 6" in normalized_notes
            or "less than 6 hours" in normalized_notes
            or "сон меньше 6" in normalized_notes
            or sleep_quality <= 2
        ):
            updates.append(
                {
                    "observation": "If sleep is less than 6 hours, the plan should use minimum mode only.",
                    "category": "constraint",
                    "confidence": 0.88,
                    "source": "daily_reflection",
                }
            )
        if missed_tasks and ("evening" in normalized_notes or "вечер" in normalized_notes) and (
            "long" in normalized_notes or "deep work" in normalized_notes or "длин" in normalized_notes
        ):
            updates.append(
                {
                    "observation": "Long tasks in the evening tend to fail; split them into 25-35 minute blocks or move them earlier.",
                    "category": "risk",
                    "confidence": 0.84,
                    "source": "daily_reflection",
                }
            )
        if missed_tasks and energy_score <= 2:
            updates.append(
                {
                    "observation": "User missed evening study tasks when energy was low.",
                    "category": "pattern",
                    "confidence": 0.78,
                    "source": "daily_reflection",
                }
            )
        if overload_signal:
            updates.append(
                {
                    "observation": "Low energy after work can increase missed goal tasks.",
                    "category": "risk",
                    "confidence": 0.72,
                    "source": "daily_reflection",
                }
            )
        if completed_tasks and not missed_tasks:
            updates.append(
                {
                    "observation": "User completed planned tasks when workload stayed manageable.",
                    "category": "pattern",
                    "confidence": 0.66,
                    "source": "daily_reflection",
                }
            )
        return updates

    def _overload_level(
        self,
        energy_score: int,
        stress_score: int,
        sleep_quality: int,
        missed_tasks: list[str],
        completed_tasks: list[str],
    ) -> str:
        if energy_score <= 2 and (stress_score >= 4 or sleep_quality <= 2 or missed_tasks):
            return "high"
        if stress_score >= 4 or sleep_quality <= 2 or len(missed_tasks) > len(completed_tasks):
            return "medium"
        return "low"

    def _tomorrow_adjustment(self, overload_level: str, notes: str) -> str:
        if overload_level == "high":
            return (
                "Move difficult capstone tasks earlier or reduce evening work to one 25-35 minute block."
            )
        if overload_level == "medium":
            return "Keep only one demanding task tomorrow and add recovery before evening work."
        return "Keep tomorrow plan stable and preserve the successful routine."

    def _build_memory_edges(self, memory_updates: list[dict]) -> list[dict]:
        observations = {item["observation"] for item in memory_updates}
        edges = []
        if "User often does not study after work; after-work study blocks should be shorter or moved earlier." in observations:
            edges.append(
                {
                    "source": "After-work low energy",
                    "target": "Missed study block",
                    "relation_type": "correlates_with",
                    "confidence": 0.78,
                }
            )
        if "Long tasks in the evening tend to fail; split them into 25-35 minute blocks or move them earlier." in observations:
            edges.append(
                {
                    "source": "Long evening task",
                    "target": "Missed goal task",
                    "relation_type": "causes",
                    "confidence": 0.72,
                }
            )
        if "Evening deep work after high-stress workdays has low reliability." in observations:
            edges.append(
                {
                    "source": "High-stress workday with low energy",
                    "target": "Evening deep work missed",
                    "relation_type": "correlates_with",
                    "confidence": 0.76,
                }
            )
        if {
            "User missed evening study tasks when energy was low.",
            "Low energy after work can increase missed goal tasks.",
        }.issubset(observations):
            edges.append(
                {
                    "source": "Low energy after work",
                    "target": "Missed evening study task",
                    "relation_type": "correlates_with",
                    "confidence": 0.72,
                }
            )
        return edges

    def _build_schedule_change_proposals(self, overload_signal: bool, adherence_score: float) -> list[dict]:
        if not overload_signal and adherence_score >= 0.6:
            return []
        return [
            {
                "agent_name": self.name,
                "change_type": "add_block",
                "target_block_id": None,
                "proposed_change": {
                    "title": "Recovery",
                    "category": "rest",
                    "start_time": "18:00",
                    "end_time": "18:30",
                    "is_fixed": True,
                    "notes": "Recovery block proposed from reflection feedback.",
                },
                "reason": "Low energy suggests recovery should be protected.",
                "confidence": 0.76,
                "risk_level": "low",
                "requires_user_confirmation": False,
                "status": "proposed",
            },
            {
                "agent_name": self.name,
                "change_type": "lower_intensity",
                "target_block_id": None,
                "proposed_change": {"tomorrow_workload": "minimum"},
                "reason": "User was tired and completed only the minimum or missed planned tasks.",
                "confidence": 0.8,
                "risk_level": "medium",
                "requires_user_confirmation": True,
                "status": "proposed",
            },
            {
                "agent_name": self.name,
                "change_type": "update_block",
                "target_block_id": "Goal task",
                "proposed_change": {"start_time": "09:00", "notes": "Move goal task earlier while energy is higher."},
                "reason": "Earlier goal work may improve adherence.",
                "confidence": 0.64,
                "risk_level": "medium",
                "requires_user_confirmation": True,
                "status": "proposed",
            },
        ]

    def _build_reflection_prompt(
        self,
        context: dict,
        adherence_score: float,
        overload_signal: bool,
        fallback: dict,
    ) -> str:
        return (
            "You are VICEME Reflection Agent. Return ONLY valid JSON with keys: "
            "reflection_summary, behavior_patterns, memory_updates, tomorrow_adjustment. "
            "memory_updates must be objects with observation, category, confidence, source. "
            "Use source='daily_reflection'. Be conservative and do not invent completed tasks. "
            f"Context: {json.dumps(_json_safe(context), ensure_ascii=True, default=str)[:5000]}. "
            f"Adherence score: {adherence_score}. Overload signal: {overload_signal}. "
            f"Rule fallback: {json.dumps(fallback, ensure_ascii=True)}."
        )


def _memory_updates_from_llm(value) -> list[dict]:
    if not isinstance(value, list):
        return []
    allowed = {"habit", "preference", "event", "constraint", "pattern", "risk"}
    updates = []
    for item in value:
        if not isinstance(item, dict):
            continue
        observation = str(item.get("observation", "")).strip()
        category = str(item.get("category", "pattern"))
        if not observation or category not in allowed:
            continue
        try:
            confidence = max(0.0, min(1.0, float(item.get("confidence", 0.6))))
        except (TypeError, ValueError):
            confidence = 0.6
        updates.append(
            {
                "observation": observation,
                "category": category,
                "confidence": confidence,
                "source": str(item.get("source") or "daily_reflection"),
            }
        )
    return updates


def _string_list(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    return [str(value)]


def _json_safe(value):
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value
