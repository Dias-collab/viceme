from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


ChangeType = Literal[
    "add_block",
    "update_block",
    "remove_block",
    "shorter_sessions",
    "extend_deadline",
    "lower_intensity",
    "replace_activity",
]
RiskLevel = Literal["low", "medium", "high"]
ProposalStatus = Literal["proposed", "validated", "applied", "rejected"]


class ScheduleChangeProposal(BaseModel):
    agent_name: str = Field(min_length=1)
    change_type: ChangeType
    target_block_id: str | None = None
    proposed_change: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)
    risk_level: RiskLevel = "low"
    requires_user_confirmation: bool = False
    status: ProposalStatus = "proposed"

    @model_validator(mode="after")
    def validate_target_for_change(self) -> "ScheduleChangeProposal":
        if self.change_type in {"update_block", "remove_block"} and not self.target_block_id:
            raise ValueError("target_block_id is required for update_block and remove_block")
        return self


def add_block(schedule: LifeSchedule, block: ScheduleBlock) -> LifeSchedule:
    return schedule.model_copy(update={"weekday_blocks": [*schedule.weekday_blocks, block]})


def remove_block(schedule: LifeSchedule, title: str) -> LifeSchedule:
    blocks = [block for block in schedule.weekday_blocks if block.title != title]
    return schedule.model_copy(update={"weekday_blocks": blocks})


def create_proposal(
    agent_name: str,
    change_type: ChangeType,
    proposed_change: dict[str, Any],
    reason: str,
    confidence: float,
    risk_level: RiskLevel = "low",
    target_block_id: str | None = None,
    requires_user_confirmation: bool | None = None,
) -> ScheduleChangeProposal:
    return ScheduleChangeProposal(
        agent_name=agent_name,
        change_type=change_type,
        target_block_id=target_block_id,
        proposed_change=proposed_change,
        reason=reason,
        confidence=confidence,
        risk_level=risk_level,
        requires_user_confirmation=requires_user_confirmation
        if requires_user_confirmation is not None
        else risk_level != "low",
    )


def validate_proposal(schedule: LifeSchedule, proposal: ScheduleChangeProposal) -> ScheduleChangeProposal:
    if proposal.status == "rejected":
        return proposal

    if proposal.change_type not in {"add_block", "update_block", "remove_block"}:
        return proposal.model_copy(update={"status": "validated"})

    if proposal.change_type == "add_block":
        try:
            ScheduleBlock.model_validate(proposal.proposed_change)
        except ValueError:
            return proposal.model_copy(update={"status": "rejected"})
        return proposal.model_copy(update={"status": "validated"})

    target = _find_weekday_block(schedule, proposal.target_block_id)
    if target is None:
        return proposal.model_copy(update={"status": "rejected"})

    if proposal.change_type == "update_block":
        merged = target.model_dump(mode="python") | proposal.proposed_change
        try:
            ScheduleBlock.model_validate(merged)
        except ValueError:
            return proposal.model_copy(update={"status": "rejected"})

    return proposal.model_copy(update={"status": "validated"})


def apply_low_risk_proposal(
    schedule: LifeSchedule,
    proposal: ScheduleChangeProposal,
) -> tuple[LifeSchedule, ScheduleChangeProposal]:
    proposal = validate_proposal(schedule, proposal)
    if proposal.status != "validated":
        return schedule, proposal
    if proposal.risk_level != "low" or proposal.requires_user_confirmation:
        return schedule, proposal

    if proposal.change_type == "add_block":
        block = ScheduleBlock.model_validate(proposal.proposed_change)
        return add_block(schedule, block), proposal.model_copy(update={"status": "applied"})

    if proposal.change_type == "remove_block":
        return remove_block(schedule, proposal.target_block_id or ""), proposal.model_copy(update={"status": "applied"})

    if proposal.change_type == "update_block":
        blocks = [
            _updated_block(block, proposal.proposed_change)
            if block.title == proposal.target_block_id
            else block
            for block in schedule.weekday_blocks
        ]
        return schedule.model_copy(update={"weekday_blocks": blocks}), proposal.model_copy(update={"status": "applied"})

    return schedule, proposal.model_copy(update={"status": "rejected"})


def reject_invalid_proposal(
    schedule: LifeSchedule,
    proposal: ScheduleChangeProposal,
) -> ScheduleChangeProposal:
    validated = validate_proposal(schedule, proposal)
    if validated.status == "validated":
        return validated
    return validated.model_copy(update={"status": "rejected"})


def _find_weekday_block(schedule: LifeSchedule, target_block_id: str | None) -> ScheduleBlock | None:
    if not target_block_id:
        return None
    return next((block for block in schedule.weekday_blocks if block.title == target_block_id), None)


def _updated_block(block: ScheduleBlock, proposed_change: dict[str, Any]) -> ScheduleBlock:
    return ScheduleBlock.model_validate(block.model_dump(mode="python") | proposed_change)
