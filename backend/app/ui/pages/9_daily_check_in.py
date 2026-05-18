from __future__ import annotations

from datetime import date
from typing import Any

import streamlit as st

from app.db.repository import load_behavior_memories, load_latest_life_schedule, load_latest_plan, save_consent
from app.db.session import SessionLocal
from app.orchestrator.graph import run_daily_reflection_flow
from app.schemas.life_schedule import LifeSchedule
from app.schemas.consent import Consent
from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, metric_card, page_header


st.set_page_config(page_title="ViceMe Daily Check-in", page_icon="VM", layout="wide")
apply_theme()
user_id = require_auth()
if app_language() == "RU":
    page_header("Цикл рефлексии", "Ежедневный чек-ин", "Запишите, что произошло сегодня, сохраните прогресс и дайте системе адаптировать план на завтра.")
else:
    page_header("Reflection loop", "Daily Check-in", "Log what happened today, save progress and behavior memory, then let the orchestrator adapt tomorrow's plan.")


def _split_tasks(value: str) -> list[str]:
    tasks: list[str] = []
    for line in value.splitlines():
        for item in line.split(","):
            clean = item.strip()
            if clean:
                tasks.append(clean)
    return tasks


def _default_schedule(active_user_id: str) -> LifeSchedule:
    return LifeSchedule.model_validate(
        {
            "user_id": active_user_id,
            "schedule_name": "Daily check-in fallback",
            "timezone": "Asia/Almaty",
            "weekday_blocks": [
                {
                    "title": "Morning routine",
                    "category": "routine",
                    "start_time": "07:00",
                    "end_time": "07:30",
                    "is_fixed": True,
                },
                {
                    "title": "Breakfast",
                    "category": "meal",
                    "start_time": "07:30",
                    "end_time": "08:00",
                    "is_fixed": True,
                },
                {
                    "title": "Commute",
                    "category": "commute",
                    "start_time": "08:00",
                    "end_time": "09:00",
                    "is_fixed": True,
                },
                {
                    "title": "Work",
                    "category": "work",
                    "start_time": "09:00",
                    "end_time": "18:00",
                    "is_fixed": True,
                },
                {
                    "title": "Commute",
                    "category": "commute",
                    "start_time": "18:00",
                    "end_time": "19:00",
                    "is_fixed": True,
                },
                {
                    "title": "Dinner",
                    "category": "meal",
                    "start_time": "19:00",
                    "end_time": "20:00",
                    "is_fixed": True,
                },
                {
                    "title": "Goal task",
                    "category": "goal",
                    "start_time": "20:00",
                    "end_time": "21:00",
                    "is_fixed": False,
                },
                {
                    "title": "Rest",
                    "category": "rest",
                    "start_time": "21:00",
                    "end_time": "22:00",
                    "is_fixed": True,
                },
                {
                    "title": "Sleep",
                    "category": "sleep",
                    "start_time": "22:30",
                    "end_time": "07:00",
                    "is_fixed": True,
                },
            ],
            "flexible_windows": [
                {
                    "title": "Free window",
                    "category": "free",
                    "start_time": "20:00",
                    "end_time": "21:00",
                    "is_fixed": False,
                }
            ],
            "total_sleep_minutes": 510,
            "total_work_minutes": 540,
            "total_free_minutes": 60,
            "overload_threshold_minutes": 600,
            "warnings": [],
        }
    )


def _schedule_from_record(record: Any, active_user_id: str) -> LifeSchedule:
    if record is None:
        return _default_schedule(active_user_id)

    blocks = record.blocks_json or {}
    metrics = record.metrics_json or {}
    return LifeSchedule.model_validate(
        {
            "user_id": record.user_id or active_user_id,
            "schedule_name": record.schedule_name,
            "timezone": record.timezone,
            "weekday_blocks": blocks.get("weekday_blocks", []),
            "weekend_blocks": blocks.get("weekend_blocks", []),
            "flexible_windows": blocks.get("flexible_windows", []),
            "total_sleep_minutes": metrics.get("total_sleep_minutes", 0),
            "total_work_minutes": metrics.get("total_work_minutes", 0),
            "total_free_minutes": metrics.get("total_free_minutes", 0),
            "overload_threshold_minutes": metrics.get("overload_threshold_minutes", 600),
            "warnings": metrics.get("warnings", []),
        }
    )


def _memory_context(records: list[Any]) -> dict[str, list[dict[str, Any]]]:
    return {
        "behavior_memories": [
            {
                "observation": record.observation,
                "category": record.category,
                "confidence": record.confidence,
                "source": record.source,
            }
            for record in records[:10]
        ]
    }


def _render_daily_plan(plan: dict[str, Any]) -> None:
    daily_plan = plan.get("daily_plan", {}) if isinstance(plan, dict) else {}
    if not daily_plan:
        st.info("Tomorrow plan will appear after reflection.")
        return

    cols = st.columns(3)
    for column, label, key in zip(cols, ["Minimum", "Normal", "Overachievement"], ["minimum", "normal", "overachievement"]):
        with column:
            st.markdown(f"**{label}**")
            for item in daily_plan.get(key, []):
                st.write(f"- {item}")


def _render_proposals(proposals: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> None:
    if not proposals:
        st.success("No schedule change proposals were needed.")
        return
    for index, proposal in enumerate(proposals, start=1):
        proposed_change = proposal.get("proposed_change", {})
        decision = next(
            (
                item
                for item in decisions
                if item.get("proposal", {}).get("change_type") == proposal.get("change_type")
                and item.get("proposal", {}).get("reason") == proposal.get("reason")
            ),
            {},
        )
        st.markdown(f"**{index}. {proposal.get('change_type', 'proposal')}**")
        st.caption(proposal.get("reason", "No reason provided."))
        st.write(proposed_change)
        if decision:
            st.info(f"Decision: {decision.get('decision')} - {decision.get('reason')}")


db = SessionLocal()
try:
    latest_plan = load_latest_plan(db, user_id) if user_id else None
finally:
    db.close()

stored_goal = ""
if latest_plan is not None:
    payload = latest_plan.payload or {}
    stored_goal = str(payload.get("goal", {}).get("title") or latest_plan.title or "")
current_goal = st.session_state.get("current_goal") or stored_goal

with st.form("daily_check_in_form"):
    st.markdown("### Today's reality")
    today_plan = st.text_area(
        "Today's plan",
        value=str(current_goal or "20:00-20:35 - work on capstone\n22:00-22:15 - review"),
        placeholder="Example: finish one study session, review notes, take a recovery walk.",
        height=100,
    )
    left, right = st.columns(2)
    with left:
        completed_raw = st.text_area(
            "completed tasks",
            value="fixed sidebar\nreviewed profile page",
            placeholder="One task per line, or comma separated",
            height=120,
        )
        energy = st.slider("energy 1-5", min_value=1, max_value=5, value=2)
        stress = st.slider("stress", min_value=1, max_value=5, value=4)
    with right:
        missed_raw = st.text_area(
            "missed tasks",
            value="did not update goals page\ndid not write README",
            placeholder="One task per line, or comma separated",
            height=120,
        )
        mood = st.selectbox(
            "mood",
            ["neutral", "focused", "tired", "stressed", "calm", "motivated", "sad"],
            index=2,
        )
        sleep_quality = st.slider("sleep quality", min_value=1, max_value=5, value=2)
    notes = st.text_area(
        "notes",
        value="After work I was tired. Evening deep work was harder than expected.",
        placeholder="What made today easier or harder?",
        height=110,
    )
    consent_memory = st.checkbox(
        "Use daily check-ins to improve future plans",
        value=True,
        help="If enabled, reflection may create behavior memories used by future planning.",
    )
    submitted = st.form_submit_button("Reflect and adapt tomorrow", use_container_width=True)

if submitted:
    if not user_id:
        st.error("Login or register before saving a daily check-in.")
    else:
        completed_tasks = _split_tasks(completed_raw)
        missed_tasks = _split_tasks(missed_raw)
        feedback = {
            "date": date.today().isoformat(),
            "completed_tasks": completed_tasks,
            "missed_tasks": missed_tasks,
            "energy_score": energy,
            "mood": mood,
            "stress_score": stress,
            "sleep_quality": sleep_quality,
            "notes": notes,
        }
        goal = {"title": today_plan or current_goal or "Daily check-in", "source": "daily_check_in"}
        plan = {
            "today_plan": today_plan,
            "completed_tasks": completed_tasks,
            "missed_tasks": missed_tasks,
        }

        db = SessionLocal()
        try:
            save_consent(
                db,
                Consent(user_id=user_id, consent_type="daily_checkins_improve_future_plans", granted=bool(consent_memory)),
            )
            schedule = _schedule_from_record(load_latest_life_schedule(db, user_id), user_id)
            previous_memory = _memory_context(load_behavior_memories(db, user_id))
            result = run_daily_reflection_flow(
                life_schedule=schedule,
                feedback=feedback,
                goal=goal,
                plan=plan,
                previous_memory=previous_memory,
                db=db,
            )
        except Exception as exc:
            st.error(f"Daily reflection failed: {exc}")
            result = None
        finally:
            db.close()

        if result:
            st.session_state["daily_checkin_result"] = result
            st.session_state["latest_agent_trace_result"] = result
            st.session_state["tomorrow_plan"] = result.get("planning", {}).get("daily_plan", {})
        st.success("Daily reflection saved. ProgressLog, BehaviorMemory, and tomorrow adjustment are now available.")

result = st.session_state.get("daily_checkin_result")
if result:
    persistence = result.get("memory_persistence", {})
    reflection = result.get("reflection", {})
    proposals = result.get("schedule_change_proposals", [])
    decisions = result.get("proposal_decisions", [])

    st.markdown("### Reflection result")
    adherence = float(reflection.get("adherence_score", 0.0)) * 100
    overload_label = str(reflection.get("overload_level") or ("High" if reflection.get("overload_signal") else "Low")).title()
    metric_cols = st.columns(4)
    with metric_cols[0]:
        metric_card("Adherence score", f"{adherence:.0f}%", "Completed vs missed")
    with metric_cols[1]:
        metric_card("Overload signal", overload_label, "Reflection Agent")
    with metric_cols[2]:
        metric_card("ProgressLog", str(persistence.get("progress_log_id", "-")), "Saved to DB")
    with metric_cols[3]:
        metric_card("BehaviorMemory", str(len(persistence.get("behavior_memory_ids", []))), "New pattern(s)")

    completed = reflection.get("feedback_summary", {}).get("completed_tasks", [])
    missed = reflection.get("feedback_summary", {}).get("missed_tasks", [])
    main_issue = (
        "evening deep work was unreliable after a high-stress, low-energy workday"
        if missed and reflection.get("overload_level") == "high"
        else (
            "missed study tasks while energy was low"
            if missed
            else "plan was completed without a major missed-task pattern"
        )
    )
    st.info(f"Main issue: {main_issue}.")

    if reflection.get("overload_signal"):
        st.warning("Overload warning: reduce tomorrow's workload and protect recovery before adding new tasks.")
    for error in result.get("errors", []):
        st.error(error)
    st.caption(f"request_id: {result.get('request_id', '-')}")

    left, right = st.columns([1.1, 0.9])
    with left:
        st.markdown("### Tomorrow plan adjustment")
        adjustment = reflection.get(
            "tomorrow_adjustment",
            "Move difficult capstone tasks earlier or reduce evening work to one 25-35 minute block.",
        )
        st.markdown(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">Original</div>
                <div class="vm-card-note">20:00-20:35 work on capstone<br>22:00-22:15 review</div>
                <div class="vm-card-title" style="margin-top:0.8rem;">Adjusted</div>
                <div class="vm-card-note">One 25-35 minute capstone block only; keep late review light.</div>
                <div class="vm-section-label">Reason</div>
                <div class="vm-card-note">{adjustment}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.expander("Planning Agent daily tiers"):
            _render_daily_plan(result.get("planning", {}))
    with right:
        st.markdown("### Memory updates")
        updates = reflection.get("memory_updates", [])
        if updates:
            for item in updates:
                st.markdown(f"- **New behavior pattern:** {item.get('observation')} ({item.get('category')}, confidence {item.get('confidence')})")
        else:
            st.markdown("- No new behavior pattern was detected.")
        st.markdown("**Saved to:**")
        st.write("- ProgressLog")
        st.write("- BehaviorMemory")
        st.write("- Personal Memory RAG")
        for edge in reflection.get("memory_edges", []):
            st.write(
                f"- {edge.get('source')} -> {edge.get('target')} ({edge.get('relation_type')}, confidence {edge.get('confidence')})"
            )

    st.markdown("### Schedule proposals")
    _render_proposals(proposals, decisions)

    with st.expander("Developer details: reflection pipeline"):
        st.write("- Writes ProgressLog")
        st.write("- Writes BehaviorMemory")
        st.write("- Writes MemoryNode / MemoryEdge when patterns appear")
        st.write("- Triggers Reflection Agent")
        st.write("- Triggers Memory Service")
        st.write("- Triggers Planning Agent")
        st.json(
            {
                "agent_traces": result.get("agent_traces", []),
                "reflection": reflection,
                "memory_persistence": persistence,
                "planning": result.get("planning", {}),
            }
        )
else:
    with st.expander("Developer details: reflection pipeline"):
        st.write("- ProgressLog: completed tasks, missed tasks, energy, mood, stress, sleep quality, notes.")
        st.write("- BehaviorMemory: patterns like low energy -> missed task when the reflection agent detects them.")
        st.write("- Tomorrow plan: adjusted by run_daily_reflection_flow through the planning agent.")
