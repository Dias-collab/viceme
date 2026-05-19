from __future__ import annotations

from dataclasses import dataclass

from app.orchestrator.schedule_changes import (
    ScheduleChangeProposal,
    apply_low_risk_proposal,
    validate_proposal,
)
from app.schemas.life_schedule import LifeSchedule


@dataclass
class GovernanceDecision:
    schedule: LifeSchedule
    proposal: ScheduleChangeProposal
    decision: str
    reason: str
    audit_decision: dict


class GovernanceAgent:
    name = "governance_agent"

    def review_proposal(
        self,
        schedule: LifeSchedule,
        proposal: ScheduleChangeProposal | dict,
    ) -> GovernanceDecision:
        proposal_model = (
            proposal if isinstance(proposal, ScheduleChangeProposal) else ScheduleChangeProposal.model_validate(proposal)
        )
        validated = validate_proposal(schedule, proposal_model)
        if validated.status != "validated":
            return self._decision(
                schedule=schedule,
                proposal=validated,
                decision="rejected",
                reason="proposal failed validation",
            )
        if validated.risk_level != "low" or validated.requires_user_confirmation:
            return self._decision(
                schedule=schedule,
                proposal=validated,
                decision="ask_user",
                reason="medium/high risk requires confirmation",
            )
        if validated.change_type in {"add_block", "update_block", "remove_block"}:
            updated_schedule, applied = apply_low_risk_proposal(schedule, validated)
            return self._decision(
                schedule=updated_schedule,
                proposal=applied,
                decision="applied",
                reason="low-risk proposal applied automatically",
            )
        return self._decision(
            schedule=schedule,
            proposal=validated,
            decision="noted",
            reason="low-risk planning proposal recorded for the plan",
        )

    def review_many(
        self,
        schedule: LifeSchedule,
        proposals: list[ScheduleChangeProposal | dict],
    ) -> tuple[LifeSchedule, list[GovernanceDecision]]:
        updated_schedule = schedule
        decisions = []
        for proposal in proposals:
            decision = self.review_proposal(updated_schedule, proposal)
            updated_schedule = decision.schedule
            decisions.append(decision)
        return updated_schedule, decisions

    def _decision(
        self,
        *,
        schedule: LifeSchedule,
        proposal: ScheduleChangeProposal,
        decision: str,
        reason: str,
    ) -> GovernanceDecision:
        proposal_dict = proposal.model_dump(mode="json")
        return GovernanceDecision(
            schedule=schedule,
            proposal=proposal,
            decision=decision,
            reason=reason,
            audit_decision={
                "agent_name": self.name,
                "proposal": proposal_dict,
                "decision": decision,
                "reason": reason,
            },
        )
