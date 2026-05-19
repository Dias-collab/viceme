from __future__ import annotations

import html
import json
import os
from datetime import date, timedelta, time

import streamlit as st

from app.agents.context_agent import ContextAgent
from app.agents.knowledge_agent import KnowledgeAgent
from app.config import get_settings
from app.db.repository import load_latest_plan, load_latest_profile, save_plan_payload
from app.db.session import SessionLocal, init_db
from app.llm.provider_factory import get_llm_provider
from app.orchestrator.graph import run_new_goal_flow
from app.rag.chroma_store import ChromaStore
from app.rag.evaluator import evaluate_answer_grounding, evaluate_retrieval
from app.rag.ingest import ingest_markdown_folder
from app.rag.retriever import Retriever
from app.safety.guardrails import assess_bias_risk
from app.ui.auth import current_user_id
from app.ui.theme import PROJECT_ROOT, app_language, metric_card, pills


def _render_html(markup: str) -> None:
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


@st.cache_resource
def _knowledge_agent() -> KnowledgeAgent:
    store = ChromaStore(collection_name="viceme_streamlit_knowledge")
    ingest_markdown_folder(PROJECT_ROOT / "data" / "knowledge", store)
    return KnowledgeAgent(get_llm_provider(), retriever=Retriever(store))


@st.cache_resource
def _context_agent() -> ContextAgent:
    return ContextAgent(get_llm_provider())


def _time_value(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def _add_minutes(start_time: str, minutes: int) -> str:
    try:
        hour, minute = [int(part) for part in start_time.split(":")[:2]]
    except (ValueError, TypeError):
        return "20:35"
    total = (hour * 60 + minute + minutes) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


def _default_profile() -> dict:
    return {
        "display_name": "Demo User",
        "age": 21,
        "city": "Almaty",
        "timezone": "Asia/Almaty",
        "work_status": "student",
        "occupation": "student",
        "preferences": {
            "energy_pattern": "Morning focus",
            "session_length": 35,
            "recovery_need": "Medium",
            "planning_preferences": ["Short sessions", "Recovery breaks"],
        },
    }


def _profile_for_planning(db, user_id: str | None) -> dict:
    if user_id:
        latest_profile = load_latest_profile(db, user_id)
        if latest_profile and latest_profile.profile_json:
            return latest_profile.profile_json
    return _default_profile()


def _day_answers_for_planning(
    *,
    user_id: str,
    goal: str,
    target_date: str,
    success_criteria: str,
    minimum_result: str,
    intensity: str,
    category: str,
) -> dict:
    schedule_inputs = st.session_state.get("life_schedule_inputs", {})
    sleep_time = schedule_inputs.get("sleep_time", time(22, 30))
    wake_time = schedule_inputs.get("wake_time", time(7, 0))
    work_start = schedule_inputs.get("work_start", time(9, 0))
    work_end = schedule_inputs.get("work_end", time(18, 0))
    commute_minutes = int(schedule_inputs.get("commute_minutes", 45))
    rest_minutes = int(schedule_inputs.get("rest_minutes", 60))
    return {
        "user_id": user_id,
        "schedule_name": "Streamlit goal planning schedule",
        "sleep_start": _time_value(sleep_time),
        "sleep_end": _time_value(wake_time),
        "work_start": _time_value(work_start),
        "work_end": _time_value(work_end),
        "commute_minutes_each_way": commute_minutes,
        "required_rest_buffer_minutes": rest_minutes,
        "overload_threshold_minutes": 600,
        "date": target_date,
        "goal": {
            "title": goal or "Untitled goal",
            "category": category,
            "why": success_criteria,
            "minimum_acceptable_result": minimum_result,
            "status": intensity.lower(),
            "target_date": target_date,
        },
    }


def _generate_backend_plan(
    *,
    user_id: str,
    goal: str,
    target_date: str,
    intensity: str,
    success_criteria: str,
    minimum_result: str,
    category: str,
) -> tuple[dict, int | None]:
    init_db()
    db = SessionLocal()
    try:
        profile = _profile_for_planning(db, user_id)
        result = run_new_goal_flow(
            profile_input=profile,
            day_answers=_day_answers_for_planning(
                user_id=user_id,
                goal=goal,
                target_date=target_date,
                success_criteria=success_criteria,
                minimum_result=minimum_result,
                intensity=intensity,
                category=category,
            ),
            db=db,
        )
        record = save_plan_payload(
            db,
            user_id=user_id,
            title=goal or "Untitled plan",
            payload={
                "kind": "goal_plan",
                "source": "run_new_goal_flow",
                "goal": goal,
                "category": category,
                "target_date": target_date,
                "intensity": intensity,
                "success_criteria": success_criteria,
                "minimum_acceptable_result": minimum_result,
                "backend_result": result,
            },
        )
        return result, record.id
    finally:
        db.close()


def _latest_backend_plan_payload(latest_plan) -> dict | None:
    if not latest_plan or not isinstance(latest_plan.payload, dict):
        return None
    backend_result = latest_plan.payload.get("backend_result")
    return backend_result if isinstance(backend_result, dict) else None


def _retrieve_knowledge(goal: str) -> dict:
    result = _knowledge_agent().run(
        {
            "goal": {"title": goal},
            "profile": _default_profile(),
            "life_schedule": {
                "user_id": "streamlit-demo-user",
                "schedule_name": "Current Streamlit schedule",
                "timezone": "Asia/Almaty",
                "total_sleep_minutes": 510,
                "total_free_minutes": 90,
                "warnings": [],
            },
            "top_k": 3,
        }
    )
    payload = json.loads(result.output)
    payload["agent_name"] = result.name
    return payload


def _retrieve_context(goal: str, target_date: str) -> dict:
    result = _context_agent().run(
        {
            "goal": {"title": goal},
            "profile": _default_profile(),
            "life_schedule": {
                "user_id": "streamlit-demo-user",
                "schedule_name": "Goal planning context schedule",
                "timezone": "Asia/Almaty",
                "weekday_blocks": [],
                "flexible_windows": [
                    {"title": "Evening free window", "category": "free", "start_time": "20:00", "end_time": "21:00", "is_fixed": False},
                    {"title": "Review window", "category": "free", "start_time": "22:00", "end_time": "22:30", "is_fixed": False},
                ],
                "total_sleep_minutes": 510,
                "total_free_minutes": 90,
                "warnings": [],
            },
            "context": {"date": target_date, "city": "Almaty"},
        }
    )
    payload = json.loads(result.output)
    payload["agent_name"] = result.name
    return payload


def _source_link(source: str) -> str:
    path = PROJECT_ROOT / "data" / "knowledge" / source
    if "/" in source or "\\" in source:
        path = PROJECT_ROOT / source
    return f"[{source}]({path.as_posix()})"


def _feasibility(capacity: dict, intensity: str) -> dict:
    daily_minutes = int(capacity.get("daily_capacity_minutes", 90) or 90)
    risk = "Medium"
    score = 72
    if daily_minutes < 45 or intensity == "Ambitious":
        risk = "High"
        score = 54
    elif daily_minutes >= 100 and intensity == "Light":
        risk = "Low"
        score = 86
    return {
        "score": score,
        "risk": risk,
        "main_risk": _t(
            "Deadline is close and free time is limited.",
            "Дедлайн близко, а свободного времени мало.",
        ),
        "recommendation": _t(
            "Keep the plan conservative and avoid adding more than one demanding task per day.",
            "Держи план консервативным и не добавляй больше одной сложной задачи в день.",
        ),
    }


def _feasibility_from_backend(result: dict | None, fallback: dict) -> dict:
    if not result:
        return fallback
    payload = (result.get("feasibility") or {}).get("feasibility", {})
    if not payload:
        return fallback
    score = payload.get("feasibility_score", fallback["score"])
    try:
        score = round(float(score) * 100) if float(score) <= 1 else round(float(score))
    except (TypeError, ValueError):
        score = fallback["score"]
    risk = str(payload.get("overload_risk", fallback["risk"])).title()
    return {
        "score": score,
        "risk": risk,
        "main_risk": payload.get("reasoning") or fallback["main_risk"],
        "recommendation": payload.get("recommendation") or fallback["recommendation"],
    }


def _daily_items_all(planning: dict) -> tuple[list[str], list[str]]:
    daily = planning.get("daily_plan", {})
    if isinstance(daily, dict):
        return daily.get("minimum", []), daily.get("normal", [])
    return [], []


def _today_actions(result: dict, goal: str) -> list[tuple[str, str, str]]:
    schedule = result.get("schedule", {}) if result else {}
    windows = schedule.get("flexible_windows", []) if isinstance(schedule, dict) else []
    capstone = "capstone" in goal.lower()
    primary = "finalize Profile and Schedule UI" if capstone else "complete one focused goal task"
    review = "write short demo notes" if capstone else "write short progress notes"
    if windows:
        first = windows[0]
        start = str(first.get("start_time", "20:00"))
        end = _add_minutes(start, 35)
        second_start = "22:00"
        second_end = "22:15"
        if len(windows) > 1:
            second_start = str(windows[1].get("start_time", second_start))
            second_end = _add_minutes(second_start, 15)
        return [
            (f"{start}-{end}", primary, "35-minute focus block in a detected free window"),
            (f"{second_start}-{second_end}", review, "short review block, not deep work"),
        ]
    return [
        ("20:00-20:35", primary, "fallback free-window estimate"),
        ("22:00-22:15", review, "short review block, not deep work"),
    ]


def _week_view_html(result: dict, today_actions: list[tuple[str, str, str]], weekly: list[str]) -> str:
    schedule = result.get("schedule", {}) if isinstance(result.get("schedule"), dict) else {}
    blocks = schedule.get("weekday_blocks", [])
    work_block = next((b for b in blocks if str(b.get("category", "")).lower() == "work"), None)
    work_str = ""
    if work_block:
        work_str = f"{work_block.get('start_time','09:00')}-{work_block.get('end_time','18:00')} Work"
    else:
        work_str = "09:00-18:00 Work"
    goal_slot = f"{today_actions[0][0]} Goal"
    days = [
        ("Mon", work_str, goal_slot, weekly[0] if len(weekly) > 0 else "Focus session"),
        ("Tue", work_str, goal_slot, weekly[1] if len(weekly) > 1 else "Progress block"),
        ("Wed", work_str, goal_slot, weekly[2] if len(weekly) > 2 else "Review + adjust"),
        ("Thu", work_str, goal_slot, weekly[0] if weekly else "Focus session"),
        ("Fri", work_str, goal_slot, weekly[1] if len(weekly) > 1 else "Weekly review"),
        ("Sat", "Free day", today_actions[0][0] + " Light review", weekly[2] if len(weekly) > 2 else "Optional"),
        ("Sun", "Free day", "Rest / prep", "Prepare for next week"),
    ]
    rows = ""
    for day, fixed, goal, task in days:
        is_weekend = day in ("Sat", "Sun")
        bg = "#1e1e2e" if not is_weekend else "#16162a"
        rows += f"""
        <div style="display:grid;grid-template-columns:42px 1fr 1fr 1fr;gap:6px;padding:6px 8px;
                    background:{bg};border-radius:6px;margin-bottom:4px;align-items:center;">
            <span style="font-size:0.78rem;font-weight:700;color:#a0a0c0;">{html.escape(day)}</span>
            <span style="font-size:0.75rem;color:#7070a0;">{html.escape(fixed)}</span>
            <span style="font-size:0.75rem;color:#35b779;font-weight:600;">{html.escape(goal)}</span>
            <span style="font-size:0.74rem;color:#c0c0e0;">{html.escape(task)}</span>
        </div>
        """
    header = f"""
    <div style="display:grid;grid-template-columns:42px 1fr 1fr 1fr;gap:6px;padding:4px 8px;margin-bottom:2px;">
        <span></span>
        <span style="font-size:0.72rem;color:#606080;text-transform:uppercase;">Fixed</span>
        <span style="font-size:0.72rem;color:#35b779;text-transform:uppercase;">Goal slot</span>
        <span style="font-size:0.72rem;color:#606080;text-transform:uppercase;">Task</span>
    </div>
    """
    return f'<div style="margin:8px 0;">{header}{rows}</div>'


def _render_generated_plan(result: dict, goal: str, target_date: str, success_criteria: str, minimum_result: str, feasibility: dict) -> None:
    planning = result.get("planning", {})
    feasibility_payload = (result.get("feasibility") or {}).get("feasibility", {})

    # Deduplicate warnings from all three sources
    raw_warnings = [*result.get("warnings", []), *result.get("feasibility", {}).get("warnings", []), *planning.get("risks", [])]
    warnings = list(dict.fromkeys(str(w) for w in raw_warnings))

    monthly = planning.get("monthly_plan", [])
    weekly = planning.get("weekly_plan", [])
    min_items, normal_items = _daily_items_all(planning)
    today_actions = _today_actions(result, goal)
    why = planning.get("why_this_plan") or feasibility_payload.get("reasoning") or "The plan uses real schedule windows, capacity, RAG sources, and safety constraints."
    strategy = str(why)

    # Header panel
    _render_html(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{html.escape(goal)}</div>
            <div class="vm-card-note">Deadline: {html.escape(target_date)} &nbsp;|&nbsp; {html.escape(str(feasibility["risk"]))} risk ({feasibility["score"]}%)</div>
            <div class="vm-section-label">Strategy</div>
            <div class="vm-card-note">{html.escape(strategy[:280])}{"..." if len(strategy) > 280 else ""}</div>
        </div>
        """
    )

    # Today's next action (most prominent)
    _render_html(
        f"""
        <div class="vm-recommendation">
            <div class="vm-card-title">Today&apos;s Next Action</div>
            <div class="vm-card-value" style="font-size:1.2rem;">{html.escape(today_actions[0][0])} &mdash; {html.escape(today_actions[0][1])}</div>
            <div class="vm-card-note">{html.escape(today_actions[0][2])}</div>
        </div>
        """
    )

    # Today's full schedule blocks
    st.caption(_t("Today's time blocks", "Блоки на сегодня"))
    for slot, title, note in today_actions:
        _render_html(
            f"""
            <div class="vm-event vm-event-free">
                <div class="vm-event-time">{html.escape(slot)}</div>
                <div><div class="vm-event-title">{html.escape(title)}</div><div class="vm-card-note">{html.escape(note)}</div></div>
            </div>
            """
        )

    # Daily plan: minimum vs normal mode
    st.caption(_t("Daily plan", "Дневной план"))
    daily_tab1, daily_tab2 = st.tabs([_t("Minimum (realistic)", "Минимум (реалистично)"), _t("Normal (full)", "Нормальный (полный)")])
    with daily_tab1:
        if min_items:
            for item in min_items:
                st.markdown(f"- {item}")
        else:
            st.markdown(f"- {today_actions[0][1]}")
    with daily_tab2:
        if normal_items:
            for item in normal_items:
                st.markdown(f"- {item}")
        else:
            st.markdown(f"- {today_actions[0][1]}\n- {today_actions[1][1]}")

    # Week view
    st.caption(_t("Week schedule (repeating template)", "Расписание на неделю (шаблон)"))
    _render_html(_week_view_html(result, today_actions, weekly))

    # Weekly plan tasks
    if weekly:
        _render_html(
            '<div class="vm-soft-panel" style="padding:8px 12px;">'
            f'<div class="vm-card-title">{_t("This week — tasks", "На этой неделе — задачи")}</div>'
            + "".join(f'<div class="vm-card-note" style="margin:3px 0;">&#9642; {html.escape(str(item))}</div>' for item in weekly)
            + "</div>"
        )

    # Monthly milestones
    if monthly:
        _render_html(
            '<div class="vm-soft-panel" style="padding:8px 12px;">'
            f'<div class="vm-card-title">{_t("This month — milestones", "В этом месяце — вехи")}</div>'
            + "".join(
                f'<div style="display:flex;gap:8px;align-items:baseline;margin:4px 0;">'
                f'<span style="color:#7c5cfc;font-weight:700;min-width:22px;">{i}.</span>'
                f'<span class="vm-card-note" style="margin:0;">{html.escape(str(item))}</span>'
                f'</div>'
                for i, item in enumerate(monthly, start=1)
            )
            + "</div>"
        )

    if warnings:
        with st.expander(f"Warnings ({len(warnings)})", expanded=False):
            for warning in warnings:
                st.warning(str(warning))
    else:
        st.info(_t(
            "No overload warnings. Keep one short focus block and a recovery buffer.",
            "Предупреждений о перегрузке нет. Держи один короткий блок работы и буфер восстановления."
        ))
    with st.expander(_t("Full plan JSON", "Полный план (JSON)")):
        st.json(planning)


def _proposal_rows(result: dict) -> list[dict]:
    proposals = result.get("schedule_change_proposals", [])
    rows = []
    if proposals:
        for index, proposal in enumerate(proposals[:2], start=1):
            rows.append(
                {
                    "title": proposal.get("change_type", f"Proposal {index}"),
                    "reason": proposal.get("reason", ""),
                    "risk": proposal.get("risk_level", "low"),
                    "status": "Auto-applied" if index == 1 else "Waiting for confirmation",
                    "payload": proposal,
                }
            )
    while len(rows) < 2:
        rows.append(
            {
                "title": _t("Add study block 20:00-20:35 today", "Добавить блок учебы 20:00-20:35 сегодня")
                if not rows
                else _t("Reserve 22:00-22:15 for review", "Зарезервировать 22:00-22:15 для обзора"),
                "reason": _t("Fits the safest free window.", "Попадает в самое безопасное свободное окно."),
                "risk": "low" if not rows else "medium",
                "status": "Auto-applied" if not rows else "Waiting for confirmation",
                "payload": {},
            }
        )
    return rows


def _render_proposals(result: dict) -> None:
    with st.expander(_t("Schedule Proposals", "Предложения по расписанию"), expanded=True):
        for index, proposal in enumerate(_proposal_rows(result), start=1):
            _render_html(
                f"""
                <div class="vm-soft-panel" style="padding:8px 12px;">
                    <div class="vm-card-title">Proposal {index}: {html.escape(str(proposal["title"]))}</div>
                    <div class="vm-card-note">Risk: {html.escape(str(proposal["risk"]).title())} | {html.escape(str(proposal["status"]))}</div>
                    <div class="vm-card-note">{html.escape(str(proposal["reason"]))}</div>
                </div>
                """
            )
            if proposal["status"] == "Waiting for confirmation":
                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button(_t("Approve", "Approve"), key=f"approve_{index}", use_container_width=True):
                        st.session_state[f"proposal_{index}_decision"] = "approved"
                with col_b:
                    if st.button(_t("Reject", "Reject"), key=f"reject_{index}", use_container_width=True):
                        st.session_state[f"proposal_{index}_decision"] = "rejected"
                decision = st.session_state.get(f"proposal_{index}_decision")
                if decision:
                    st.info(f"Decision: {decision}")


def _render_used_from(profile: dict, context: dict, knowledge: dict, capacity: dict) -> None:
    prefs = profile.get("preferences", {}) if isinstance(profile, dict) else {}
    weather = context.get("weather", {})
    calendar = context.get("calendar", {})
    citations = knowledge.get("citations", [])
    items = [
        ("Profile", f"{prefs.get('energy_pattern', 'Morning focus')}, {prefs.get('session_length', 35)}-min sessions"),
        ("Schedule", f"{capacity.get('daily_capacity_minutes', 90)}m daily capacity"),
        ("Context", f"{weather.get('condition', 'Rain')} | {len(calendar.get('busy_slots', []))} busy slots"),
        ("Knowledge", ", ".join(str(c.get("source", "")) for c in citations[:2]) or "habit building, small sessions"),
    ]
    st.caption(_t("Used from...", "Использовано из..."))
    _render_html(
        '<div class="vm-dashboard-grid">'
        + "".join(
            f"""
            <div class="vm-insight-card">
                <div class="vm-card-title">{html.escape(title)}</div>
                <div class="vm-card-note">{html.escape(body)}</div>
            </div>
            """
            for title, body in items
        )
        + "</div>"
    )


def render_plan_view() -> None:
    user_id = current_user_id()
    active_user_id = user_id or "streamlit-demo-user"
    latest_plan = None
    latest_profile_payload = _default_profile()
    init_db()
    db = SessionLocal()
    try:
        latest_plan = load_latest_plan(db, active_user_id)
        latest_profile = load_latest_profile(db, active_user_id)
        if latest_profile and latest_profile.profile_json:
            latest_profile_payload = latest_profile.profile_json
    finally:
        db.close()

    backend_result_candidate = st.session_state.get("backend_plan_result") or _latest_backend_plan_payload(latest_plan)
    backend_result = backend_result_candidate if isinstance(backend_result_candidate, dict) else None

    form_col, info_col, result_col = st.columns([1.0, 1.0, 1.5])

    with form_col:
        with st.form("goal_plan"):
            st.subheader(_t("Goal brief", "Кратко о цели"))
            goal = st.text_input(
                _t("What should ViceMe help with?", "С чем должен помочь ViceMe?"),
                value=st.session_state.get("current_goal", "Learn Chinese from scratch to conversational level in 3 years"),
            )
            category = st.selectbox("Category", ["Study", "Health", "Work", "Fitness", "Project", "Personal"], index=0)
            target_date = st.date_input(_t("Target date", "Дедлайн"))
            intensity = st.select_slider(
                _t("Intensity", "Интенсивность"),
                options=["Light", "Balanced", "Ambitious"],
                value=st.session_state.get("goal_intensity", "Balanced"),
            )
            st.caption("Light - safer  |  Ambitious - faster, higher overload risk")
            minimum_result = st.text_area(
                _t("Minimum acceptable result", "Минимально приемлемый результат"),
                value=st.session_state.get("minimum_result", "complete HSK1\nbasic conversations (100 phrases)\n300 characters"),
                height=70,
            )
            success_criteria = st.text_area(
                _t("Success criteria", "Критерии успеха"),
                value=st.session_state.get("success_criteria", "pass HSK2\nhave daily 30-min study habit\nhold basic conversation\n1000 characters\nwatch simple videos without subtitles"),
                height=90,
            )
            use_mock_plan = st.checkbox(
                _t("Use Mock LLM (instant, no Ollama needed)", "Mock LLM (мгновенно, Ollama не нужна)"),
                value=True,
                help=_t("Mock mode — agents run in <1 sec", "Mock-режим — агенты работают за <1 сек"),
            )
            generated = st.form_submit_button(
                _t("Generate evidence-based plan", "Сгенерировать реалистичный план"),
                use_container_width=True,
            )

        if generated:
            st.session_state["current_goal"] = goal
            st.session_state["goal_intensity"] = intensity
            st.session_state["success_criteria"] = success_criteria
            st.session_state["minimum_result"] = minimum_result
            st.session_state["target_date"] = target_date.isoformat()
            if use_mock_plan:
                os.environ["LLM_PROVIDER"] = "mock"
                get_settings.cache_clear()
            if not user_id:
                st.info("Demo mode: this plan will run locally under streamlit-demo-user.")
            spinner_label = _t(
                f"Running agents ({'mock' if use_mock_plan else 'ollama'})… {'instant' if use_mock_plan else 'may take 30–60 sec'}",
                f"Запуск агентов ({'mock' if use_mock_plan else 'ollama'})… {'мгновенно' if use_mock_plan else 'может занять 30–60 сек'}",
            )
            try:
                with st.spinner(spinner_label):
                    result, record_id = _generate_backend_plan(
                        user_id=active_user_id,
                        goal=goal,
                        target_date=target_date.isoformat(),
                        intensity=intensity,
                        success_criteria=success_criteria,
                        minimum_result=minimum_result,
                        category=category,
                    )
                st.session_state["backend_plan_result"] = result
                st.session_state["latest_agent_trace_result"] = result
                backend_result = result
                st.success(f"Plan saved #{record_id}.")
            except Exception as exc:
                st.error(f"Could not generate plan: {exc}")

    current_goal = st.session_state.get("current_goal", "Learn Chinese from scratch to conversational level in 3 years")
    target_date_value = st.session_state.get("target_date", (date.today() + timedelta(days=1095)).isoformat())
    success = st.session_state.get("success_criteria", "pass HSK2\nhave daily 30-min study habit\nhold basic conversation\n1000 characters\nwatch simple videos without subtitles")
    minimum = st.session_state.get("minimum_result", "complete HSK1\nbasic conversations (100 phrases)\n300 characters")

    capacity = backend_result.get("capacity", {}) if backend_result else {}
    feasibility = _feasibility_from_backend(backend_result, _feasibility(capacity, st.session_state.get("goal_intensity", "Balanced")))

    if backend_result:
        knowledge_payload = backend_result.get("knowledge", {}) or {}
        context_payload = backend_result.get("context", {}) or {}
        raw_context = backend_result.get("context", {}).get("context_agent_output")
        if isinstance(raw_context, str):
            try:
                context_payload = json.loads(raw_context)
            except json.JSONDecodeError:
                pass
    else:
        context_payload = _retrieve_context(current_goal, target_date_value)
        knowledge_payload = _retrieve_knowledge(current_goal)

    weather = context_payload.get("weather", {})
    calendar = context_payload.get("calendar", {})
    city_recommendations = context_payload.get("city_recommendations", [])
    citations = knowledge_payload.get("citations", [])
    knowledge_summary = _t(
        "The plan uses habit-building principles: make the first action small, tie the habit to an existing routine, and adjust when repeated failure appears.",
        "План использует принципы привычек: первое действие должно быть маленьким, привычку лучше привязать к существующей рутине, а при повторном срыве план нужно менять.",
    )

    with info_col:
        st.subheader(_t("Feasibility", "Реализуемость"))
        metric_card("Score", f"{feasibility['score']}%", f"Risk: {feasibility['risk']}")
        _render_html(
            f"""
            <div class="vm-soft-panel" style="padding:8px 12px;">
                <div class="vm-card-title">{_t("Main risk", "Главный риск")}</div>
                <div class="vm-card-note">{html.escape(feasibility["main_risk"])}</div>
                <div class="vm-section-label">{_t("Recommendation", "Рекомендация")}</div>
                <div class="vm-card-note">{html.escape(feasibility["recommendation"])}</div>
            </div>
            """
        )
        _render_html(
            '<div class="vm-status-strip">'
            '<span class="vm-status vm-status-good">Profile</span>'
            '<span class="vm-status vm-status-good">Schedule</span>'
            '<span class="vm-status vm-status-good">Context</span>'
            '<span class="vm-status vm-status-good">Knowledge</span>'
            '<span class="vm-status vm-status-good">Plan</span>'
            '</div>'
        )

        st.subheader(_t("External Context", "Внешний контекст"))
        _render_html(
            '<div class="vm-dashboard-grid">'
            + f"""
            <div class="vm-insight-card">
                <div class="vm-card-title">Weather</div>
                <div class="vm-card-note">{html.escape(str(weather.get("condition", "Rain")).title())}, {html.escape(str(weather.get("temperature_c", 15)))}&#176;C</div>
            </div>
            <div class="vm-insight-card">
                <div class="vm-card-title">Calendar</div>
                <div class="vm-card-note">{len(calendar.get("busy_slots", []))} busy / {len(calendar.get("available_slots", []))} free</div>
            </div>
            <div class="vm-insight-card">
                <div class="vm-card-title">City Activities (MCP)</div>
                <div class="vm-card-note">{len(city_recommendations)} {_t("activities found", "активностей найдено")}</div>
            </div>
            </div>
            """
        )
        if city_recommendations:
            with st.expander(_t("Show activities", "Показать активности")):
                for item in city_recommendations:
                    st.markdown(
                        f"- **{html.escape(str(item.get('title', 'Activity')))}** "
                        f"({html.escape(str(item.get('type', 'context')))}) — "
                        f"{html.escape(str(item.get('reason', '')))}"
                    )
                    if item.get("url"):
                        st.caption(str(item["url"]))

        st.subheader(_t("Knowledge", "Знания"))
        _render_html(f'<div class="vm-soft-panel"><div class="vm-card-note">{html.escape(knowledge_summary)}</div></div>')
        with st.expander(_t("Sources", "Источники")):
            if citations:
                for citation in citations:
                    source = str(citation.get("source", "knowledge"))
                    st.markdown(f"- **{source}**")
            else:
                st.markdown("- habit_building.md\n- smart_goals.md\n- time_blocking.md")

        if backend_result:
            _render_used_from(latest_profile_payload, context_payload, knowledge_payload, capacity)

    with result_col:
        if backend_result:
            _render_generated_plan(backend_result, current_goal, target_date_value, success, minimum, feasibility)
            _render_proposals(backend_result)
        else:
            st.info(_t(
                "Fill in your goal on the left and click **Generate** to see the evidence-based plan, next action, and schedule proposals.",
                "Заполните цель слева и нажмите **Сгенерировать**, чтобы увидеть реалистичный план, следующий шаг и предложения по расписанию.",
            ))

    # RAG QA and developer JSON dumps — collapsed at the bottom, out of the way
    documents = knowledge_payload.get("documents", [])
    expected_sources = {"smart_goals.md", "time_blocking.md", "sleep_recovery.md"}
    retrieval_report = evaluate_retrieval(documents, expected_sources=expected_sources, k=3)
    grounding_report = evaluate_answer_grounding(
        str((backend_result or {}).get("planning", {}).get("why_this_plan", knowledge_summary)),
        citations,
    )
    bias_report = assess_bias_risk(
        latest_profile_payload,
        str((backend_result or {}).get("planning", {}).get("why_this_plan", knowledge_summary)),
    )
    with st.expander(_t("Developer details & RAG QA", "Детали разработчика и RAG QA"), expanded=False):
        qa_cols = st.columns(5)
        with qa_cols[0]:
            st.metric("precision@k", retrieval_report["precision_at_k"])
        with qa_cols[1]:
            st.metric("expected source", "yes" if retrieval_report["passed"] else "no")
        with qa_cols[2]:
            st.metric("confidence", f"{float(knowledge_payload.get('confidence', 0)):.2f}")
        with qa_cols[3]:
            st.metric("hallucination risk", "high" if grounding_report["hallucination_risk"]["flagged"] else "low")
        with qa_cols[4]:
            st.metric("bias risk", "high" if bias_report["flagged"] else "low")
        if knowledge_payload.get("fallback_warning"):
            st.warning(knowledge_payload["fallback_warning"])
        st.subheader("Context payload")
        st.json(context_payload)
        st.subheader("RAG payload")
        st.json(knowledge_payload)
        st.subheader("Full backend result")
        st.json(backend_result or {})
