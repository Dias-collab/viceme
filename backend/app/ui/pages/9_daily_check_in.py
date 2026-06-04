from __future__ import annotations

from datetime import date
from typing import Any

import streamlit as st

from app.db.repository import load_behavior_memories, load_latest_life_schedule, load_latest_plan, save_consent, save_progress_log
from app.db.session import SessionLocal
from app.orchestrator.graph import run_daily_reflection_flow
from app.schemas.life_schedule import LifeSchedule
from app.schemas.consent import Consent
from app.schemas.memory import ProgressLog
from app.ui.auth import require_auth
from app.ui.theme import app_language, apply_theme, metric_card, page_header


st.set_page_config(page_title="ViceMe Daily Check-in", page_icon="VM", layout="wide")
apply_theme()
user_id = require_auth()
active_user_id = user_id or "streamlit-demo-user"
if app_language() == "RU":
    page_header("Цикл рефлексии", "Ежедневный чек-ин", "Запишите, что произошло сегодня, сохраните прогресс и дайте системе адаптировать план на завтра.")
else:
    page_header("Reflection loop", "Daily Check-in", "Log what happened today, save progress and behavior memory, then let the orchestrator adapt tomorrow's plan.")


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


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
        st.info(_t("Tomorrow plan will appear after reflection.", "План на завтра появится после рефлексии."))
        return

    cols = st.columns(3)
    labels_map = [
        (_t("Minimum", "Минимум"), "minimum"),
        (_t("Normal", "Нормальный"), "normal"),
        (_t("Overachievement", "Сверх нормы"), "overachievement"),
    ]
    for column, (label, key) in zip(cols, labels_map):
        with column:
            st.markdown(f"**{label}**")
            for item in daily_plan.get(key, []):
                st.write(f"- {item}")


def _render_proposals(proposals: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> None:
    if not proposals:
        st.success(_t("No schedule change proposals were needed.", "Предложений по изменению расписания не потребовалось."))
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


def _goal_title_from_payload(payload: Any, fallback_title: str = "") -> str:
    if isinstance(payload, dict):
        goal_value = payload.get("goal")
        if isinstance(goal_value, dict):
            return str(goal_value.get("title") or fallback_title or "")
        if isinstance(goal_value, str):
            return goal_value
        backend_result = payload.get("backend_result")
        if isinstance(backend_result, dict):
            planning_goal = backend_result.get("goal")
            if isinstance(planning_goal, dict):
                return str(planning_goal.get("title") or fallback_title or "")
        return str(payload.get("title") or fallback_title or "")
    if isinstance(payload, str):
        return payload
    return str(fallback_title or "")


db = SessionLocal()
try:
    latest_plan = load_latest_plan(db, active_user_id)
finally:
    db.close()

stored_goal = ""
if latest_plan is not None:
    payload = latest_plan.payload or {}
    stored_goal = _goal_title_from_payload(payload, latest_plan.title)
current_goal = st.session_state.get("current_goal") or stored_goal

st.markdown("### Morning check-in")
with st.form("morning_check_in_form"):
    morning_cols = st.columns([0.75, 0.85, 1.4])
    with morning_cols[0]:
        morning_energy = st.slider("Energy now", min_value=1, max_value=5, value=3, key="morning_energy")
    with morning_cols[1]:
        realistic_minutes = st.number_input("Real available minutes", min_value=0, max_value=480, value=60, step=15)
    with morning_cols[2]:
        main_focus = st.text_input("Main focus of the day", value=str(current_goal or "One focused progress block"))
    morning_submitted = st.form_submit_button("Save morning check-in", use_container_width=True)

if morning_submitted:
    morning_notes = (
        f"Morning check-in. Real available minutes: {int(realistic_minutes)}. "
        f"Main focus: {main_focus or 'not set'}."
    )
    log = ProgressLog(
        user_id=active_user_id,
        date=date.today(),
        completed_tasks=[],
        missed_tasks=[],
        energy_score=int(morning_energy),
        mood="morning",
        stress_score=3,
        sleep_quality=3,
        notes=morning_notes,
        source="morning_checkin",
    )
    db = SessionLocal()
    try:
        record = save_progress_log(db, log)
    finally:
        db.close()
    st.session_state["morning_checkin"] = {
        "energy_score": int(morning_energy),
        "realistic_minutes": int(realistic_minutes),
        "main_focus": main_focus,
        "progress_log_id": record.id,
    }
    st.success(f"Morning check-in saved #{record.id}.")

st.markdown("### Evening check-in")
with st.form("daily_check_in_form"):
    st.markdown(f"### {_t('Today\'s reality', 'Реальность сегодня')}")
    today_plan = st.text_area(
        _t("Today's plan", "План на сегодня"),
        value=str(current_goal or "20:00-20:35 - work on capstone\n22:00-22:15 - review"),
        placeholder=_t("Example: finish one study session, review notes, take a recovery walk.", "Пример: одна учебная сессия, обзор заметок, восстановление."),
        height=100,
    )
    left, right = st.columns(2)
    with left:
        completed_raw = st.text_area(
            _t("Completed tasks", "Выполненные задачи"),
            value=_t("fixed sidebar\nreviewed profile page", "исправил сайдбар\nпосмотрел страницу профиля"),
            placeholder=_t("One task per line, or comma separated", "Одна задача на строку или через запятую"),
            height=120,
        )
        energy = st.slider(_t("Energy 1–5", "Энергия 1–5"), min_value=1, max_value=5, value=2)
        stress = st.slider(_t("Stress 1–5", "Стресс 1–5"), min_value=1, max_value=5, value=4)
    with right:
        missed_raw = st.text_area(
            _t("Missed tasks", "Пропущенные задачи"),
            value=_t("did not update goals page\ndid not write README", "не обновил страницу целей\nне написал README"),
            placeholder=_t("One task per line, or comma separated", "Одна задача на строку или через запятую"),
            height=120,
        )
        mood_options = ["neutral", "focused", "tired", "stressed", "calm", "motivated", "sad"]
        mood_labels_ru = ["нейтральный", "сфокусированный", "уставший", "в стрессе", "спокойный", "мотивированный", "грустный"]
        mood = st.selectbox(
            _t("Mood", "Настроение"),
            mood_options if app_language() == "EN" else mood_labels_ru,
            index=2,
        )
        if app_language() == "RU":
            mood = mood_options[mood_labels_ru.index(mood)] if mood in mood_labels_ru else mood
        sleep_quality = st.slider(_t("Sleep quality 1–5", "Качество сна 1–5"), min_value=1, max_value=5, value=2)
    notes = st.text_area(
        _t("Notes", "Заметки"),
        value=_t("After work I was tired. Evening deep work was harder than expected.", "После работы устал. Вечерняя глубокая работа давалась тяжелее ожидаемого."),
        placeholder=_t("What made today easier or harder?", "Что сделало сегодня легче или тяжелее?"),
        height=110,
    )
    why_raw = st.text_area(
        "Why did it happen?",
        value="After work I had low energy and underestimated the task size.",
        placeholder="What blocked the plan or helped it work?",
        height=90,
    )
    move_tomorrow_raw = st.text_area(
        "What should move tomorrow?",
        value="Update goals page\nWrite README notes",
        placeholder="One item per line.",
        height=90,
    )
    consent_memory = st.checkbox(
        _t("Use daily check-ins to improve future plans", "Использовать чек-ины для улучшения будущих планов"),
        value=True,
        help=_t("If enabled, reflection may create behavior memories used by future planning.", "Если включено, рефлексия создаёт поведенческую память для будущего планирования."),
    )
    submitted = st.form_submit_button(_t("Reflect and adapt tomorrow", "Отразить и адаптировать завтра"), use_container_width=True)

if submitted:
    if not user_id:
        st.info("Demo mode: this check-in will run locally under streamlit-demo-user.")
    completed_tasks = _split_tasks(completed_raw)
    missed_tasks = _split_tasks(missed_raw)
    move_tomorrow = _split_tasks(move_tomorrow_raw)
    combined_notes = "\n".join(
        item
        for item in [
            notes.strip(),
            f"Why: {why_raw.strip()}" if why_raw.strip() else "",
            f"Move tomorrow: {', '.join(move_tomorrow)}" if move_tomorrow else "",
        ]
        if item
    )
    feedback = {
        "date": date.today().isoformat(),
        "completed_tasks": completed_tasks,
        "missed_tasks": missed_tasks,
        "energy_score": energy,
        "mood": mood,
        "stress_score": stress,
        "sleep_quality": sleep_quality,
        "notes": combined_notes,
    }
    goal = {"title": today_plan or current_goal or "Daily check-in", "source": "daily_check_in"}
    plan = {
        "today_plan": today_plan,
        "completed_tasks": completed_tasks,
        "missed_tasks": missed_tasks,
        "why": why_raw,
        "move_tomorrow": move_tomorrow,
    }

    db = SessionLocal()
    try:
        save_consent(
            db,
            Consent(user_id=active_user_id, consent_type="daily_checkins_improve_future_plans", granted=bool(consent_memory)),
        )
        schedule = _schedule_from_record(load_latest_life_schedule(db, active_user_id), active_user_id)
        previous_memory = _memory_context(load_behavior_memories(db, active_user_id))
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
        st.success(_t("Daily reflection saved. ProgressLog, BehaviorMemory, and tomorrow adjustment are now available.", "Рефлексия сохранена. ProgressLog, BehaviorMemory и адаптация плана на завтра доступны."))

result_candidate = st.session_state.get("daily_checkin_result")
result = result_candidate if isinstance(result_candidate, dict) else None
if result:
    persistence = result.get("memory_persistence", {})
    reflection = result.get("reflection", {})
    proposals = result.get("schedule_change_proposals", [])
    decisions = result.get("proposal_decisions", [])

    st.markdown(f"### {_t('Reflection result', 'Результат рефлексии')}")
    adherence = float(reflection.get("adherence_score", 0.0)) * 100
    overload_label = str(reflection.get("overload_level") or ("High" if reflection.get("overload_signal") else "Low")).title()
    metric_cols = st.columns(4)
    with metric_cols[0]:
        metric_card(_t("Adherence score", "Выполнение"), f"{adherence:.0f}%", _t("Completed vs missed", "Выполнено vs пропущено"))
    with metric_cols[1]:
        metric_card(_t("Overload signal", "Сигнал перегруза"), overload_label, "Reflection Agent")
    with metric_cols[2]:
        metric_card("ProgressLog", str(persistence.get("progress_log_id", "-")), _t("Saved to DB", "Сохранено в БД"))
    with metric_cols[3]:
        metric_card("BehaviorMemory", str(len(persistence.get("behavior_memory_ids", []))), _t("New pattern(s)", "Новых паттернов"))

    completed = reflection.get("feedback_summary", {}).get("completed_tasks", [])
    missed = reflection.get("feedback_summary", {}).get("missed_tasks", [])
    if missed and reflection.get("overload_level") == "high":
        main_issue = _t(
            "evening deep work was unreliable after a high-stress, low-energy workday",
            "вечерняя глубокая работа ненадёжна после высокострессового дня с низкой энергией",
        )
    elif missed:
        main_issue = _t("missed study tasks while energy was low", "пропущены задачи при низкой энергии")
    else:
        main_issue = _t("plan was completed without a major missed-task pattern", "план выполнен без существенных пропусков")
    st.info(f"{_t('Main issue', 'Главная проблема')}: {main_issue}.")

    if reflection.get("overload_signal"):
        st.warning(_t("Overload warning: reduce tomorrow's workload and protect recovery before adding new tasks.", "Предупреждение о перегрузе: уменьши нагрузку завтра и защити время восстановления перед добавлением новых задач."))
    for error in result.get("errors", []):
        st.error(error)
    st.caption(f"request_id: {result.get('request_id', '-')}")

    left, right = st.columns([1.1, 0.9])
    with left:
        st.markdown(f"### {_t('Tomorrow plan adjustment', 'Адаптация плана на завтра')}")
        adjustment = reflection.get(
            "tomorrow_adjustment",
            "Move difficult capstone tasks earlier or reduce evening work to one 25-35 minute block.",
        )
        adjusted_note = _t(
            "One 25-35 minute capstone block only; keep late review light.",
            "Только один блок 25-35 минут; вечерний обзор оставить лёгким.",
        )
        original_note = _t(
            "20:00-20:35 work on capstone<br>22:00-22:15 review",
            "20:00-20:35 работа над capstone<br>22:00-22:15 обзор",
        )
        st.markdown(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_t("Original", "Исходный")}</div>
                <div class="vm-card-note">{original_note}</div>
                <div class="vm-card-title" style="margin-top:0.8rem;">{_t("Adjusted", "Скорректированный")}</div>
                <div class="vm-card-note">{adjusted_note}</div>
                <div class="vm-section-label">{_t("Reason", "Причина")}</div>
                <div class="vm-card-note">{adjustment}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.expander(_t("Planning Agent daily tiers", "Уровни планирования")):
            _render_daily_plan(result.get("planning", {}))
    with right:
        st.markdown(f"### {_t('Memory updates', 'Обновления памяти')}")
        updates = reflection.get("memory_updates", [])
        if updates:
            for item in updates:
                st.markdown(f"- **{_t('New behavior pattern', 'Новый паттерн поведения')}:** {item.get('observation')} ({item.get('category')}, confidence {item.get('confidence')})")
        else:
            st.markdown(f"- {_t('No new behavior pattern was detected.', 'Новых паттернов поведения не обнаружено.')}")
        st.markdown(f"**{_t('Saved to', 'Сохранено в')}:**")
        st.write("- ProgressLog")
        st.write("- BehaviorMemory")
        st.write("- Personal Memory RAG")
        for edge in reflection.get("memory_edges", []):
            st.write(
                f"- {edge.get('source')} -> {edge.get('target')} ({edge.get('relation_type')}, confidence {edge.get('confidence')})"
            )

    st.markdown(f"### {_t('Schedule proposals', 'Предложения по расписанию')}")
    _render_proposals(proposals, decisions)

    with st.expander(_t("Developer details: reflection pipeline", "Детали разработчика: цикл рефлексии")):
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
    with st.expander(_t("Developer details: reflection pipeline", "Developer details: цикл рефлексии")):
        st.write(_t(
            "- ProgressLog: completed tasks, missed tasks, energy, mood, stress, sleep quality, notes.",
            "- ProgressLog: выполненные/пропущенные задачи, энергия, настроение, стресс, качество сна, заметки.",
        ))
        st.write(_t(
            "- BehaviorMemory: patterns like low energy -> missed task when the reflection agent detects them.",
            "- BehaviorMemory: паттерны вроде 'низкая энергия → пропущенная задача' при обнаружении агентом.",
        ))
        st.write(_t(
            "- Tomorrow plan: adjusted by run_daily_reflection_flow through the planning agent.",
            "- План на завтра: скорректирован через run_daily_reflection_flow посредством planning agent.",
        ))
