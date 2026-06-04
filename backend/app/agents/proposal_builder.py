"""
ProposalBuilder — extracted from PlanningAgent.

Responsible for creating ScheduleChangeProposal-compatible dicts based on
capacity risk, feasibility, memory signals, and external context (weather/calendar).
Each method is independently testable without an LLM or full agent context.
"""
from __future__ import annotations


def _add_minutes(start_time: str, minutes: int) -> str:
    """Return HH:MM string offset by `minutes` from `start_time`.
    Accepts both HH:MM and HH:MM:SS (Pydantic time serialization).
    """
    try:
        parts = start_time.split(":")
        h, m = int(parts[0]), int(parts[1])  # ignore seconds if present
        total = h * 60 + m + minutes
        return f"{(total // 60) % 24:02d}:{total % 60:02d}"
    except Exception:
        return "20:35"


class ProposalBuilder:
    """Builds ScheduleChangeProposal dicts deterministically — no LLM required."""

    def __init__(self, agent_name: str = "planning_agent"):
        self.agent_name = agent_name

    def _proposal(
        self,
        change_type: str,
        proposed_change: dict,
        reason: str,
        confidence: float,
        risk_level: str,
        requires_user_confirmation: bool = False,
        target_block_id: str | None = None,
    ) -> dict:
        return {
            "agent_name": self.agent_name,
            "change_type": change_type,
            "target_block_id": target_block_id,
            "proposed_change": proposed_change,
            "reason": reason,
            "confidence": confidence,
            "risk_level": risk_level,
            "requires_user_confirmation": requires_user_confirmation,
            "status": "proposed",
        }

    def goal_block(self, context: dict, capacity_risk: str) -> list[dict]:
        """Add a single focus block in the first free window."""
        session_minutes = 25 if capacity_risk == "high" else 35
        life_schedule = context.get("life_schedule") or {}
        if hasattr(life_schedule, "model_dump"):
            life_schedule = life_schedule.model_dump(mode="json")
        windows = life_schedule.get("flexible_windows", []) if isinstance(life_schedule, dict) else []
        start_time = "20:00"
        if windows:
            raw = str(windows[0].get("start_time", start_time))
            start_time = ":".join(raw.split(":")[:2])  # normalize HH:MM:SS → HH:MM
        end_time = _add_minutes(start_time, session_minutes)
        goal = context.get("goal") or {}
        title = "Goal focus block"
        if isinstance(goal, dict) and "capstone" in str(goal.get("title", "")).lower():
            title = "Capstone focus block"
        return [self._proposal(
            change_type="add_block",
            proposed_change={
                "title": title,
                "category": "goal",
                "start_time": start_time,
                "end_time": end_time,
                "is_fixed": False,
                "notes": "One short focus block placed in a free window.",
            },
            reason="The goal needs a small scheduled action that fits current free capacity.",
            confidence=0.82,
            risk_level="low",
        )]

    def capacity_risk(self, capacity_risk: str) -> list[dict]:
        """Propose session reduction and deadline buffer when capacity is tight."""
        if capacity_risk == "low":
            return []
        return [
            self._proposal(
                change_type="shorter_sessions",
                proposed_change={"session_minutes": 15 if capacity_risk == "high" else 25},
                reason="Goal workload may not fit current daily capacity.",
                confidence=0.78,
                risk_level="low",
            ),
            self._proposal(
                change_type="extend_deadline",
                proposed_change={"deadline_buffer_days": 7},
                reason="Adding deadline buffer reduces overload risk.",
                confidence=0.65,
                risk_level="medium",
                requires_user_confirmation=True,
            ),
            self._proposal(
                change_type="lower_intensity",
                proposed_change={"intensity": "light"},
                reason="Lower intensity keeps the plan realistic under capacity constraints.",
                confidence=0.70,
                risk_level="medium",
                requires_user_confirmation=True,
            ),
        ]

    def feasibility(self, feasibility: dict) -> list[dict]:
        """Propose scope reduction when the goal is flagged as high overload risk."""
        if feasibility.get("overload_risk") != "high":
            return []
        return [
            self._proposal(
                change_type="extend_deadline",
                proposed_change={"deadline_buffer_days": 30},
                reason="Impossible or overloaded goal should be extended.",
                confidence=0.86,
                risk_level="medium",
                requires_user_confirmation=True,
            ),
            self._proposal(
                change_type="lower_intensity",
                proposed_change={"intensity": "minimum"},
                reason="Reduce scope to avoid an aggressive unsafe plan.",
                confidence=0.82,
                risk_level="medium",
                requires_user_confirmation=True,
            ),
        ]

    def memory(self, memory_warning: str) -> list[dict]:
        """Propose adjustments based on personal memory patterns."""
        if not memory_warning:
            return []
        proposals = [
            self._proposal(
                change_type="shorter_sessions",
                proposed_change={"session_minutes": 25, "avoid_time": "late_evening"},
                reason=memory_warning,
                confidence=0.84,
                risk_level="low",
            ),
            self._proposal(
                change_type="update_block",
                proposed_change={"preferred_time": "earlier_available_window"},
                reason="Personal memory shows evening study blocks are unreliable.",
                confidence=0.74,
                risk_level="medium",
                requires_user_confirmation=True,
                target_block_id="evening_goal_block",
            ),
        ]
        if "morning" in memory_warning.lower() or "earlier" in memory_warning.lower():
            proposals.append(self._proposal(
                change_type="update_block",
                proposed_change={"preferred_time": "morning_or_earliest_free_window"},
                reason="Personal memory shows earlier focus windows are more reliable.",
                confidence=0.78,
                risk_level="medium",
                requires_user_confirmation=True,
                target_block_id="goal_focus_block",
            ))
        if "minimum mode" in memory_warning.lower():
            proposals.append(self._proposal(
                change_type="lower_intensity",
                proposed_change={"intensity": "minimum", "condition": "sleep_under_6h_or_poor_sleep"},
                reason="Personal memory says poor sleep requires minimum mode.",
                confidence=0.86,
                risk_level="low",
            ))
        return proposals

    def context(self, weather: dict, calendar: dict) -> list[dict]:
        """Propose changes driven by weather and calendar availability."""
        proposals = []
        if str(weather.get("condition", "")).lower() in {"rain", "snow", "storm"}:
            proposals.append(self._proposal(
                change_type="replace_activity",
                proposed_change={"replacement": "Indoor rest"},
                reason="Bad weather makes indoor recovery safer.",
                confidence=0.72,
                risk_level="medium",
                requires_user_confirmation=True,
                target_block_id="Outdoor rest",
            ))
            proposals.append(self._proposal(
                change_type="add_block",
                proposed_change={
                    "title": "Commute buffer",
                    "category": "commute",
                    "start_time": "08:00",
                    "end_time": "08:20",
                    "is_fixed": True,
                },
                reason="Bad weather can make commute slower.",
                confidence=0.68,
                risk_level="low",
            ))
        if calendar.get("busy_slots"):
            proposals.append(self._proposal(
                change_type="shorter_sessions",
                proposed_change={"avoid_busy_slots": calendar["busy_slots"]},
                reason="Do not place goal blocks in busy calendar slots.",
                confidence=0.83,
                risk_level="low",
            ))
        return proposals
