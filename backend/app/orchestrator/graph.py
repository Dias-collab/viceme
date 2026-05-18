import json
from datetime import date

from sqlalchemy.orm import Session

from app.agents.context_agent import ContextAgent
from app.agents.knowledge_agent import KnowledgeAgent
from app.agents.life_schedule_agent import LifeScheduleAgent
from app.agents.planning_agent import PlanningAgent
from app.agents.profile_agent import ProfileAgent
from app.agents.reflection_agent import ReflectionAgent
from app.agents.feasibility_agent import FeasibilityAgent
from app.db.repository import save_life_schedule, save_profile
from app.db.repository import save_memory_edge
from app.llm.provider_factory import get_llm_provider
from app.memory.service import (
    behavior_memory_to_node,
    memory_edge_from_reflection,
    memory_update_from_reflection,
    save_behavior_memory as save_behavior_memory_service,
    save_memory_node_record,
    save_progress_log as save_progress_log_service,
    retrieve_personal_memory,
    upsert_memory_to_chroma,
)
from app.observability.run_metrics import record_run_metrics, start_timer
from app.orchestrator.capacity import calculate_capacity
from app.orchestrator.schedule_changes import (
    ScheduleChangeProposal,
    apply_low_risk_proposal,
    create_proposal,
    validate_proposal,
)
from app.orchestrator.state import AgentState, AgentTrigger
from app.schemas.life_schedule import LifeSchedule
from app.schemas.memory import ProgressLog
from app.schemas.profile import UserProfile


def run_goal_planning_graph(context: dict) -> list[dict[str, str]]:
    llm = get_llm_provider()
    state = AgentState(
        user_profile=context.get("profile"),
        life_schedule=context.get("life_schedule"),
        goal=context.get("goal"),
        context=context,
    )
    profile_agent = ProfileAgent(llm)
    feasibility_agent = FeasibilityAgent(llm)
    context_agent = ContextAgent(llm)
    knowledge_agent = KnowledgeAgent(llm)
    planning_agent = PlanningAgent(llm)

    # Agent chain: Profile → Context → Feasibility → Knowledge → Planning
    # Profile first: all downstream agents need validated, normalized user data.
    # Context runs before Feasibility so weather/calendar influence the overload assessment.
    # Knowledge runs after Feasibility: retrieval query is enriched by the feasibility score.
    # Planning runs last: it synthesises all prior outputs into a single actionable plan.
    profile_trace = profile_agent.run(state.to_agent_context()).__dict__
    state.add_trace(profile_trace)
    context_trace = context_agent.run(
        {
            **state.to_agent_context(),
            "profile_trace": profile_trace["output"],
        }
    ).__dict__
    state.context["context_agent_output"] = context_trace["output"]
    state.add_trace(context_trace)
    vision_trace = feasibility_agent.run(
        {
            **state.to_agent_context(),
            "profile_trace": profile_trace["output"],
        }
    ).__dict__
    vision_payload = json.loads(vision_trace["output"])
    state.feasibility = vision_payload
    state.vision = vision_payload
    state.add_trace(vision_trace)
    knowledge_trace = knowledge_agent.run(
        {
            **state.to_agent_context(),
            "profile_trace": profile_trace["output"],
            "vision_trace": vision_trace["output"],
            "context_trace": context_trace["output"],
            "feasibility": vision_payload,
            "vision": vision_payload,
        }
    ).__dict__
    knowledge_payload = json.loads(knowledge_trace["output"])
    state.knowledge = knowledge_payload
    state.add_trace(knowledge_trace)
    planning_trace = planning_agent.run(
        {
            **state.to_agent_context(),
            "profile_trace": profile_trace["output"],
            "vision_trace": vision_trace["output"],
            "context_trace": context_trace["output"],
            "knowledge": knowledge_payload,
            "feasibility": vision_payload,
            "vision": vision_payload,
        }
    ).__dict__
    state.plan = json.loads(planning_trace["output"])
    state.add_trace(planning_trace)
    return state.traces


def run_phase2_life_schedule_flow(
    profile_input: UserProfile | dict,
    day_answers: dict,
    db: Session,
) -> dict:
    return run_new_goal_flow(profile_input=profile_input, day_answers=day_answers, db=db)


def run_new_goal_flow(
    profile_input: UserProfile | dict,
    day_answers: dict,
    db: Session,
) -> dict:
    started_at, timer_started_at = start_timer()
    flow_name = str(day_answers.get("flow_name", "new_goal_flow"))
    llm = get_llm_provider()
    state = AgentState(user_profile=profile_input, context={"day_answers": day_answers}, goal=day_answers.get("goal"))
    profile_agent = ProfileAgent(llm)
    life_schedule_agent = LifeScheduleAgent(llm)
    context_agent = ContextAgent(llm)
    feasibility_agent = FeasibilityAgent(llm)
    knowledge_agent = KnowledgeAgent(llm)
    planning_agent = PlanningAgent(llm)

    normalized_profile = profile_agent.validate_and_normalize(profile_input)
    state.user_profile = normalized_profile
    profile_trace = profile_agent.run({"profile": normalized_profile}).__dict__
    state.add_trace(profile_trace)
    schedule_trace = life_schedule_agent.run(
        {
            "profile": normalized_profile,
            "day_answers": day_answers,
        }
    ).__dict__
    schedule_payload = json.loads(schedule_trace["output"])
    schedule = LifeSchedule.model_validate(schedule_payload["schedule"])
    state.life_schedule = schedule
    state.add_trace(schedule_trace)
    # Capacity is computed deterministically from the schedule — not left to the LLM.
    # Hard rules (sleep < 6.5 h → reject) run here before any agent sees the data.
    capacity = calculate_capacity(
        schedule.weekday_blocks,
        required_rest_buffer=int(day_answers.get("required_rest_buffer_minutes", 60)),
        overload_threshold_minutes=schedule.overload_threshold_minutes,
    )
    agent_capacity = schedule_payload.get("capacity", {})

    profile_record = save_profile(db, normalized_profile)
    schedule_record = save_life_schedule(
        db,
        schedule.model_copy(
            update={
                "total_sleep_minutes": capacity.sleep_minutes,
                "total_work_minutes": capacity.work_minutes,
                "total_free_minutes": capacity.free_minutes,
            }
        ),
    )
    goal = day_answers.get("goal", {})
    try:
        context_trace = context_agent.run(
            {
                **state.to_agent_context(),
                "profile": normalized_profile.model_dump(mode="json"),
                "life_schedule": schedule.model_dump(mode="json"),
                "context": {**state.context, "capacity": capacity.model_dump()},
            }
        ).__dict__
        context_payload = json.loads(context_trace["output"])
    except Exception as exc:
        context_trace = {
            "name": "context_agent",
            "output": "",
            "status": "error",
            "error": str(exc),
            "input_summary": "new goal context assembly",
        }
        context_payload = {"schedule_change_proposals": []}
        state.add_error("context_agent", str(exc))
    state.context["context_agent_output"] = context_trace["output"]
    state.context["capacity"] = capacity.model_dump()
    state.context["weather"] = context_payload.get("weather", {})
    state.context["city_recommendations"] = context_payload.get("city_recommendations", [])
    state.context["calendar"] = context_payload.get("calendar", {})
    state.context["context_warnings"] = context_payload.get("context_warnings", [])
    state.add_trace(context_trace)
    # Personal memory is fetched before FeasibilityAgent so behavior patterns
    # (e.g. "user consistently misses evening sessions") can inform the overload assessment.
    state.memory["personal_memory"] = _retrieve_personal_memory_for_goal(
        user_id=schedule.user_id,
        goal=goal,
    )
    vision_trace = feasibility_agent.run(
        {
            "profile": normalized_profile.model_dump(mode="json"),
            "life_schedule": schedule.model_dump(mode="json"),
            "context": state.context,
            "memory": state.memory,
            "goal": goal,
        }
    ).__dict__
    vision_payload = json.loads(vision_trace["output"])
    state.feasibility = vision_payload
    state.vision = vision_payload
    state.add_trace(vision_trace)
    knowledge_trace = knowledge_agent.run(
        {
            "profile": normalized_profile,
            "life_schedule": schedule,
            "context": state.context,
            "feasibility": vision_payload,
            "vision": vision_payload,
            "goal": goal,
            "top_k": int(day_answers.get("knowledge_top_k", 3)),
        }
    ).__dict__
    knowledge_payload = json.loads(knowledge_trace["output"])
    state.knowledge = knowledge_payload
    state.add_trace(knowledge_trace)
    planning_trace = planning_agent.run(
        {
            "profile": normalized_profile.model_dump(mode="json"),
            "life_schedule": schedule.model_dump(mode="json"),
            "feasibility": vision_payload,
            "vision": vision_payload,
            "knowledge": knowledge_payload,
            "context": state.context,
            "memory": state.memory,
            "goal": goal,
        }
    ).__dict__
    planning_payload = json.loads(planning_trace["output"])
    state.plan = planning_payload
    state.add_trace(planning_trace)
    # Context proposals are applied first (weather/calendar adjustments are lower-level).
    # Planning proposals come second; they may reference the schedule already modified by context.
    schedule, context_decisions = _process_schedule_change_proposals(
        state,
        schedule,
        context_payload.get("schedule_change_proposals", []),
    )
    schedule, planning_decisions = _process_schedule_change_proposals(
        state,
        schedule,
        planning_payload.get("schedule_change_proposals", []),
    )

    result = {
        "request_id": state.request_id,
        "profile_id": profile_record.id,
        "schedule_id": schedule_record.id,
        "profile": normalized_profile.model_dump(mode="json"),
        "schedule": schedule.model_dump(mode="json"),
        "capacity": {
            **capacity.model_dump(),
            "daily_capacity_minutes": agent_capacity.get(
                "daily_capacity_minutes",
                capacity.goal_capacity_minutes,
            ),
            "weekly_capacity_minutes": agent_capacity.get(
                "weekly_capacity_minutes",
                capacity.goal_capacity_minutes * 5,
            ),
        },
        "warnings": schedule.warnings,
        "feasibility": vision_payload,
        "vision": vision_payload,
        "knowledge": knowledge_payload,
        "personal_memory": state.memory.get("personal_memory", []),
        "context": state.context,
        "planning": planning_payload,
        "proposal_decisions": context_decisions + planning_decisions,
        "agent_traces": state.traces,
        "errors": state.errors,
        "schedule_change_proposals": state.schedule_change_proposals,
    }
    result["run_metrics"] = record_run_metrics(
        db,
        flow_name=flow_name,
        started_at=started_at,
        timer_started_at=timer_started_at,
        result=result,
    )
    return result


def run_daily_reflection_flow(
    life_schedule: LifeSchedule | dict,
    feedback: dict,
    goal: dict | None = None,
    plan: dict | None = None,
    previous_memory: dict | None = None,
    db: Session | None = None,
) -> dict:
    started_at, timer_started_at = start_timer()
    llm = get_llm_provider()
    state = AgentState(
        life_schedule=life_schedule,
        feedback=feedback,
        goal=goal or {},
        plan=plan or {},
        memory=previous_memory or {},
        context={"flow": "daily_reflection"},
    )
    schedule = life_schedule if isinstance(life_schedule, LifeSchedule) else LifeSchedule.model_validate(life_schedule)
    context_agent = ContextAgent(llm)
    reflection_agent = ReflectionAgent(llm)
    planning_agent = PlanningAgent(llm)

    context_trace = context_agent.run(state.to_agent_context()).__dict__
    state.add_trace(context_trace)
    reflection_trace = reflection_agent.run(
        {
            **state.to_agent_context(),
            "progress_feedback": feedback,
            "previous_memory": state.memory,
            "context_trace": context_trace["output"],
        }
    ).__dict__
    reflection_payload = json.loads(reflection_trace["output"])
    state.add_trace(reflection_trace)
    memory_persistence = _persist_reflection_memory(
        db=db,
        user_id=schedule.user_id,
        feedback=feedback,
        reflection_payload=reflection_payload,
    )
    updated_schedule, proposal_decisions = _process_schedule_change_proposals(
        state,
        schedule,
        reflection_payload.get("schedule_change_proposals", []),
    )
    state.life_schedule = updated_schedule

    planning_trace = planning_agent.run(
        {
            **state.to_agent_context(),
            "knowledge": {
                "citations": [{"source": "daily_reflection"}],
                "planning_principles": ["Adjust tomorrow's plan from reflection feedback."],
            },
        }
    ).__dict__
    state.plan = json.loads(planning_trace["output"])
    state.add_trace(planning_trace)

    result = {
        "request_id": state.request_id,
        "schedule": updated_schedule.model_dump(mode="json"),
        "schedule_change_proposals": state.schedule_change_proposals,
        "proposal_decisions": proposal_decisions,
        "planning": state.plan,
        "reflection": reflection_payload,
        "memory_persistence": memory_persistence,
        "agent_traces": state.traces,
        "errors": state.errors,
    }
    result["run_metrics"] = record_run_metrics(
        db,
        flow_name="daily_reflection_flow",
        started_at=started_at,
        timer_started_at=timer_started_at,
        result=result,
    )
    return result


def run_schedule_update_flow(
    life_schedule: LifeSchedule | dict,
    proposal: ScheduleChangeProposal | dict,
) -> dict:
    schedule = life_schedule if isinstance(life_schedule, LifeSchedule) else LifeSchedule.model_validate(life_schedule)
    proposal_model = (
        proposal if isinstance(proposal, ScheduleChangeProposal) else ScheduleChangeProposal.model_validate(proposal)
    )
    validated = validate_proposal(schedule, proposal_model)
    if validated.status != "validated":
        decision = {"decision": "rejected", "reason": "proposal failed validation"}
        return {
            "schedule": schedule.model_dump(mode="json"),
            "proposal": validated.model_dump(mode="json"),
            "action": "rejected",
            "decision_log": [decision],
        }
    if validated.risk_level != "low" or validated.requires_user_confirmation:
        decision = {"decision": "ask_user", "reason": "medium/high risk requires confirmation"}
        return {
            "schedule": schedule.model_dump(mode="json"),
            "proposal": validated.model_dump(mode="json"),
            "action": "ask_user",
            "decision_log": [decision],
        }

    updated_schedule, applied = apply_low_risk_proposal(schedule, validated)
    decision = {"decision": "applied", "reason": "low-risk proposal applied automatically"}
    return {
        "schedule": updated_schedule.model_dump(mode="json"),
        "proposal": applied.model_dump(mode="json"),
        "action": "applied",
        "decision_log": [decision],
    }


def run_agent_trigger(trigger: AgentTrigger | dict, db: Session | None = None) -> dict:
    trigger_model = trigger if isinstance(trigger, AgentTrigger) else AgentTrigger.model_validate(trigger)
    payload = trigger_model.payload

    if trigger_model.trigger_type == "new_goal_submitted":
        _require_db(db, trigger_model.trigger_type)
        return {
            "trigger": trigger_model.model_dump(mode="json"),
            "flow": "new_goal",
            "result": run_new_goal_flow(
                profile_input=payload["profile"],
                day_answers=payload["day_answers"],
                db=db,
            ),
        }

    if trigger_model.trigger_type == "life_schedule_created":
        schedule = LifeSchedule.model_validate(payload["life_schedule"])
        capacity = calculate_capacity(schedule.weekday_blocks)
        return {
            "trigger": trigger_model.model_dump(mode="json"),
            "flow": "life_schedule_context",
            "result": {
                "schedule": schedule.model_dump(mode="json"),
                "capacity": capacity.model_dump(),
                "warnings": schedule.warnings,
            },
        }

    if trigger_model.trigger_type == "daily_feedback_submitted":
        return {
            "trigger": trigger_model.model_dump(mode="json"),
            "flow": "daily_reflection",
            "result": run_daily_reflection_flow(
                life_schedule=payload["life_schedule"],
                feedback=payload["feedback"],
                goal=payload.get("goal"),
                plan=payload.get("plan"),
                previous_memory=payload.get("previous_memory"),
            ),
        }

    if trigger_model.trigger_type == "low_energy_detected":
        proposal = create_proposal(
            agent_name="autonomous_loop",
            change_type="add_block",
            proposed_change={
                "title": "Recovery",
                "category": "rest",
                "start_time": payload.get("recovery_start", "18:00"),
                "end_time": payload.get("recovery_end", "18:30"),
                "is_fixed": True,
                "notes": "Added after low energy was detected.",
            },
            reason="Low energy detected; protect a recovery block before goal work.",
            confidence=0.76,
            risk_level="low",
        )
        return {
            "trigger": trigger_model.model_dump(mode="json"),
            "flow": "schedule_update",
            "result": run_schedule_update_flow(payload["life_schedule"], proposal),
        }

    if trigger_model.trigger_type == "overload_detected":
        proposal = create_proposal(
            agent_name="autonomous_loop",
            change_type="add_block",
            proposed_change={
                "title": "Decompression",
                "category": "rest",
                "start_time": payload.get("recovery_start", "20:00"),
                "end_time": payload.get("recovery_end", "20:30"),
                "is_fixed": True,
                "notes": "Requires confirmation because overload changes can affect fixed commitments.",
            },
            reason="Overload detected; schedule needs recovery adjustment.",
            confidence=0.82,
            risk_level="high",
        )
        return {
            "trigger": trigger_model.model_dump(mode="json"),
            "flow": "schedule_update",
            "result": run_schedule_update_flow(payload["life_schedule"], proposal),
        }

    if trigger_model.trigger_type == "weather_changed":
        proposal = create_proposal(
            agent_name="weather_client",
            change_type="update_block",
            target_block_id=payload.get("target_block_id", "Commute to work"),
            proposed_change={
                "notes": f"Weather changed: {payload.get('weather_summary', 'unknown')}. Recheck commute buffer.",
            },
            reason="Weather change may affect commute or outdoor routines.",
            confidence=0.68,
            risk_level="medium",
        )
        return {
            "trigger": trigger_model.model_dump(mode="json"),
            "flow": "schedule_update",
            "result": run_schedule_update_flow(payload["life_schedule"], proposal),
        }

    return {
        "trigger": trigger_model.model_dump(mode="json"),
        "flow": "ignored",
        "result": {"errors": [{"source": "agent_trigger", "message": "Unsupported trigger type"}]},
    }


def _require_db(db: Session | None, trigger_type: str) -> None:
    if db is None:
        raise ValueError(f"{trigger_type} requires a database session")


def _retrieve_personal_memory_for_goal(user_id: str, goal: dict | str) -> list[dict]:
    if isinstance(goal, dict):
        goal_text = " ".join(str(value) for value in goal.values() if value)
    else:
        goal_text = str(goal or "")
    query = f"{user_id} {goal_text} energy missed tasks planning pattern".strip()
    if not query:
        return []
    try:
        memories = retrieve_personal_memory(query, top_k=30)
        filtered = [
            item
            for item in memories
            if not item.get("metadata") or item.get("metadata", {}).get("user_id") == user_id
        ]
        return filtered[:3] or memories[:3]
    except Exception:
        return []


def _persist_reflection_memory(
    db: Session | None,
    user_id: str,
    feedback: dict,
    reflection_payload: dict,
) -> dict:
    if db is None:
        return {"saved": False, "reason": "no database session provided"}

    progress_log = ProgressLog(
        user_id=user_id,
        date=feedback.get("date") or date.today(),
        completed_tasks=feedback.get("completed_tasks", []),
        missed_tasks=feedback.get("missed_tasks", []),
        energy_score=int(feedback.get("energy_score", feedback.get("rating", 3))),
        mood=feedback.get("mood", "neutral"),
        stress_score=int(feedback.get("stress_score", 3)),
        sleep_quality=int(feedback.get("sleep_quality", 3)),
        notes=feedback.get("notes", feedback.get("note", "")),
    )
    progress_record = save_progress_log_service(db, progress_log)
    behavior_records = []
    chroma_records = []
    for update in reflection_payload.get("memory_updates", []):
        memory = memory_update_from_reflection(user_id=user_id, update=update)
        behavior_records.append(save_behavior_memory_service(db, memory).id)
        save_memory_node_record(db, behavior_memory_to_node(memory))
        chroma_records.append(upsert_memory_to_chroma(memory))

    edge_records = []
    for edge_payload in reflection_payload.get("memory_edges", []):
        source, target, edge = memory_edge_from_reflection(user_id=user_id, edge=edge_payload)
        save_memory_node_record(db, source)
        save_memory_node_record(db, target)
        edge_records.append(save_memory_edge(db, edge).id)

    return {
        "saved": True,
        "progress_log_id": progress_record.id,
        "behavior_memory_ids": behavior_records,
        "memory_edge_ids": edge_records,
        "chroma_upserts": chroma_records,
    }


def _process_schedule_change_proposals(
    state: AgentState,
    schedule: LifeSchedule,
    proposals: list[dict],
) -> tuple[LifeSchedule, list[dict]]:
    decisions: list[dict] = []
    updated_schedule = schedule
    for proposal_payload in proposals:
        proposal = ScheduleChangeProposal.model_validate(proposal_payload)
        validated = validate_proposal(updated_schedule, proposal)
        if validated.status != "validated":
            decision = "rejected"
            reason = "proposal failed validation"
            final_proposal = validated
        elif validated.risk_level != "low" or validated.requires_user_confirmation:
            # Changes touching sleep or work blocks are surfaced to the user rather than auto-applied.
            # Silently modifying fixed commitments would erode user trust in the system.
            decision = "ask_user"
            reason = "medium/high risk requires confirmation"
            final_proposal = validated
        elif validated.change_type in {"add_block", "update_block", "remove_block"}:
            updated_schedule, final_proposal = apply_low_risk_proposal(updated_schedule, validated)
            decision = "applied"
            reason = "low-risk schedule proposal applied automatically"
        else:
            final_proposal = validated
            decision = "noted"
            reason = "low-risk planning proposal recorded for the plan"

        proposal_dict = final_proposal.model_dump(mode="json")
        state.add_schedule_change_proposal(proposal_dict)
        state.log_decision(proposal_dict, decision, reason)
        decisions.append({"proposal": proposal_dict, "decision": decision, "reason": reason})
    return updated_schedule, decisions
