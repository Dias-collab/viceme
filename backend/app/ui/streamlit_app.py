from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html import escape
import json
import os
import re
from typing import Any

import requests
import streamlit as st

from app.config import get_settings
from app.db.models import TraceRecord
from app.db.repository import (
    load_behavior_memories,
    load_latest_life_schedule,
    load_latest_plan,
    load_latest_profile,
    load_latest_progress_log,
)
from app.db.session import SessionLocal, init_db
from app.ui.auth import current_user_id, require_auth
from app.ui.theme import app_language, apply_theme


@dataclass
class DashboardState:
    user_id: str | None
    profile: Any | None
    schedule: Any | None
    plan: Any | None
    progress: Any | None
    memories: list[Any]
    latest_trace: Any | None
    llm_provider: str
    llm_model: str


def tr(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


def esc(value: Any) -> str:
    return escape(str(value))


def llm_model_label(settings: Any) -> str:
    provider = str(getattr(settings, "llm_provider", "") or "").lower()
    return model_for_provider(settings, provider)


def model_for_provider(settings: Any, provider: str) -> str:
    provider = str(provider or "").lower()
    if provider == "ollama":
        return str(getattr(settings, "ollama_model", "not configured") or "not configured")
    if provider == "openai":
        return str(getattr(settings, "openai_model", "not configured") or "not configured")
    if provider == "deepseek":
        return str(getattr(settings, "deepseek_model", "not configured") or "not configured")
    if provider == "claude":
        return str(getattr(settings, "claude_model", "not configured") or "not configured")
    if provider == "gemini":
        return str(getattr(settings, "gemini_model", "not configured") or "not configured")
    if provider == "mock":
        return "Mock"
    return "Not connected"


def ollama_models(base_url: str) -> list[str]:
    try:
        response = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=2)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException:
        return []
    models = payload.get("models", [])
    names = [str(item.get("name", "")).strip() for item in models if item.get("name")]
    return sorted(names)


def model_presets(provider: str, settings: Any) -> list[str]:
    provider = provider.lower()
    if provider == "ollama":
        local_models = ollama_models(str(getattr(settings, "ollama_base_url", "http://localhost:11434")))
        fallback = [str(getattr(settings, "ollama_model", "qwen2.5:7b") or "qwen2.5:7b")]
        return list(dict.fromkeys([*local_models, *fallback, "qwen3:4b"]))
    if provider == "openai":
        return list(dict.fromkeys([str(getattr(settings, "openai_model", "gpt-5-mini")), "gpt-5-mini", "gpt-4.1-mini"]))
    if provider == "deepseek":
        return list(dict.fromkeys([str(getattr(settings, "deepseek_model", "deepseek-chat")), "deepseek-chat", "deepseek-reasoner"]))
    if provider == "claude":
        return list(dict.fromkeys([str(getattr(settings, "claude_model", "claude-3-5-sonnet-latest")), "claude-3-5-sonnet-latest"]))
    if provider == "gemini":
        return list(dict.fromkeys([str(getattr(settings, "gemini_model", "gemini-1.5-flash")), "gemini-1.5-flash", "gemini-1.5-pro"]))
    return ["Mock"]


def apply_llm_selection(provider: str, model: str) -> None:
    provider = provider.lower()
    st.session_state["llm_provider_override"] = provider
    st.session_state["llm_model_override"] = model
    os.environ["LLM_PROVIDER"] = provider
    if provider == "ollama":
        os.environ["OLLAMA_MODEL"] = model
    elif provider == "openai":
        os.environ["OPENAI_MODEL"] = model
    elif provider == "deepseek":
        os.environ["DEEPSEEK_MODEL"] = model
    elif provider == "claude":
        os.environ["CLAUDE_MODEL"] = model
    elif provider == "gemini":
        os.environ["GEMINI_MODEL"] = model
    get_settings.cache_clear()


def llm_display(state: DashboardState) -> str:
    provider = str(state.llm_provider or "").lower()
    if not provider:
        return "Not connected"
    if provider == "mock":
        return "Mock"
    if provider == "ollama":
        if "qwen3" in state.llm_model.lower() and "4b" in state.llm_model.lower():
            return "Qwen 3.0 4B Q4"
        return f"Qwen / {state.llm_model}" if "qwen" in state.llm_model.lower() else f"Ollama / {state.llm_model}"
    return f"{provider.title()} / {state.llm_model}"


def llm_mode_label(provider: str) -> str:
    provider = provider.lower()
    if provider == "ollama":
        return "Local"
    if provider == "mock":
        return "Mock"
    return "API"


def load_dashboard_state() -> DashboardState:
    init_db()
    user_id = current_user_id()
    settings = get_settings()
    provider = str(st.session_state.get("llm_provider_override") or getattr(settings, "llm_provider", "") or "")
    model = str(st.session_state.get("llm_model_override") or model_for_provider(settings, provider))
    empty = DashboardState(
        user_id=user_id,
        profile=None,
        schedule=None,
        plan=None,
        progress=None,
        memories=[],
        latest_trace=None,
        llm_provider=provider,
        llm_model=model,
    )
    if not user_id:
        return empty

    db = SessionLocal()
    try:
        empty.profile = load_latest_profile(db, user_id)
        empty.schedule = load_latest_life_schedule(db, user_id)
        empty.plan = load_latest_plan(db, user_id)
        empty.progress = load_latest_progress_log(db, user_id)
        empty.memories = load_behavior_memories(db, user_id)
        empty.latest_trace = db.query(TraceRecord).order_by(TraceRecord.id.desc()).first()
        return empty
    finally:
        db.close()


def first_run_rows(state: DashboardState) -> list[tuple[str, bool, str, str]]:
    return [
        (tr("Profile", "Профиль"), bool(state.profile), tr("filled", "заполнен"), tr("not filled", "не заполнен")),
        (tr("Schedule", "Расписание"), bool(state.schedule), tr("created", "создано"), tr("not created", "не создано")),
        (tr("Goal", "Цель"), bool(state.plan), tr("set", "задана"), tr("not set", "не задана")),
        (tr("Check-in", "Чек-ин"), bool(state.progress), tr("exists", "есть"), tr("none", "нет")),
        (tr("LLM", "LLM"), bool(state.llm_provider), llm_display(state), tr("Not connected", "Not connected")),
    ]


def next_action(state: DashboardState) -> tuple[str, str]:
    if not state.profile:
        return tr("Start setup", "Начать настройку"), "pages/1_profile.py"
    if not state.schedule:
        return tr("Create schedule", "Создать расписание"), "pages/2_life_schedule.py"
    if not state.plan:
        return tr("Add goal", "Задать цель"), "pages/3_goal_planning.py"
    if not state.progress:
        return tr("Daily check-in", "Заполнить чек-ин"), "pages/9_daily_check_in.py"
    return tr("Open progress", "Открыть прогресс"), "pages/4_progress.py"


def metric_items(state: DashboardState) -> list[tuple[str, str, str]]:
    energy = f"{state.progress.energy_score}/5" if state.progress else tr("No data", "Нет данных")
    plan = tr("Generated", "Создан") if state.plan else tr("No goal", "Цель не задана")
    windows = tr("No data", "Нет данных")
    if state.schedule:
        blocks_json = getattr(state.schedule, "blocks_json", {}) or {}
        windows = str(len(blocks_json.get("flexible_windows", []) or []))
    memory = str(len(state.memories)) if state.memories else tr("No data", "Нет данных")
    return [
        (tr("Energy", "Энергия"), energy, tr("source: last check-in" if state.progress else "source: no data", "источник: чек-ин" if state.progress else "источник: нет данных")),
        (tr("Plan status", "Статус плана"), plan, tr("source: latest plan" if state.plan else "source: no data", "источник: последний план" if state.plan else "источник: нет данных")),
        (tr("Free windows", "Свободные окна"), windows, tr("source: schedule" if state.schedule else "source: no data", "источник: расписание" if state.schedule else "источник: нет данных")),
        (tr("Memory signals", "Сигналы памяти"), memory, tr("source: memory" if state.memories else "source: no data", "источник: память" if state.memories else "источник: нет данных")),
    ]


def _record_payload(record: Any | None) -> dict[str, Any]:
    payload = getattr(record, "payload", None)
    return payload if isinstance(payload, dict) else {}


def _backend_result(state: DashboardState) -> dict[str, Any]:
    session_result = st.session_state.get("backend_plan_result")
    if isinstance(session_result, dict):
        return session_result
    payload = _record_payload(state.plan)
    result = payload.get("backend_result")
    return result if isinstance(result, dict) else {}


def _planning_payload(state: DashboardState) -> dict[str, Any]:
    planning = _backend_result(state).get("planning", {})
    return planning if isinstance(planning, dict) else {}


def _daily_plan(state: DashboardState) -> dict[str, list[str]]:
    daily = _planning_payload(state).get("daily_plan", {})
    if not isinstance(daily, dict):
        return {"minimum": [], "normal": [], "overachievement": []}
    return {
        "minimum": [str(item) for item in daily.get("minimum", []) if item],
        "normal": [str(item) for item in daily.get("normal", []) if item],
        "overachievement": [str(item) for item in daily.get("overachievement", []) if item],
    }


def _main_tasks(state: DashboardState) -> list[str]:
    daily = _daily_plan(state)
    tasks = [*daily["minimum"], *daily["normal"]]
    seen: set[str] = set()
    unique: list[str] = []
    for task in tasks:
        clean = task.strip()
        if clean and clean not in seen:
            seen.add(clean)
            unique.append(clean)
    return unique[:3]


def _free_windows(state: DashboardState) -> list[dict[str, Any]]:
    if not state.schedule:
        return []
    blocks_json = getattr(state.schedule, "blocks_json", {}) or {}
    windows = blocks_json.get("flexible_windows", [])
    return windows if isinstance(windows, list) else []


def _schedule_blocks(state: DashboardState) -> list[dict[str, Any]]:
    if not state.schedule:
        return []
    blocks_json = getattr(state.schedule, "blocks_json", {}) or {}
    blocks = blocks_json.get("weekday_blocks", [])
    return blocks if isinstance(blocks, list) else []


def _time_range(item: dict[str, Any]) -> str:
    start = item.get("start_time") or item.get("start") or "?"
    end = item.get("end_time") or item.get("end") or "?"
    return f"{start}-{end}"


def _completed_today(state: DashboardState) -> list[str]:
    items = getattr(state.progress, "completed_tasks", None) if state.progress else []
    return [str(item) for item in (items or []) if item][:5]


def _move_today(state: DashboardState) -> list[str]:
    items = getattr(state.progress, "missed_tasks", None) if state.progress else []
    missed = [str(item) for item in (items or []) if item]
    if missed:
        return missed[:5]
    result = _backend_result(state)
    proposals = result.get("schedule_change_proposals") or []
    move: list[str] = []
    if isinstance(proposals, list):
        for proposal in proposals[:3]:
            if isinstance(proposal, dict):
                title = proposal.get("reason") or proposal.get("change_type") or "Schedule proposal"
                move.append(str(title))
    warnings = result.get("warnings") or result.get("schedule_warnings") or []
    if not move and isinstance(warnings, list):
        move = [str(item) for item in warnings[:3]]
    return move


def _today_next_action(state: DashboardState) -> str:
    if not state.profile or not state.schedule or not state.plan:
        return next_action(state)[0]
    missed = _move_today(state)
    if missed and state.progress:
        return tr("Reschedule one missed task into the safest free window.", "Перенести одну пропущенную задачу в самое безопасное свободное окно.")
    tasks = _main_tasks(state)
    if tasks:
        return tasks[0]
    windows = _free_windows(state)
    if windows:
        return tr("Use the first free window for one 25-minute focus block.", "Использовать первое свободное окно для одного 25-минутного фокус-блока.")
    return tr("Create or refresh the goal plan.", "Создать или обновить план цели.")


def _energy_line(state: DashboardState) -> tuple[str, str]:
    if not state.progress:
        return tr("No check-in yet", "Чек-ина ещё нет"), tr("Add today's energy to adapt the plan.", "Добавьте энергию дня, чтобы адаптировать план.")
    value = getattr(state.progress, "energy_score", None)
    mood = getattr(state.progress, "mood", "") or ""
    stress = getattr(state.progress, "stress_score", None)
    return f"{value}/5", f"{mood} | stress {stress}/5"


def _morning_signal(state: DashboardState) -> dict[str, Any]:
    session_value = st.session_state.get("morning_checkin")
    if isinstance(session_value, dict):
        return session_value
    if not state.progress or getattr(state.progress, "source", "") != "morning_checkin":
        return {}
    notes = str(getattr(state.progress, "notes", "") or "")
    minutes_match = re.search(r"Real available minutes:\s*(\d+)", notes)
    focus_match = re.search(r"Main focus:\s*(.+?)(?:\.|$)", notes)
    return {
        "energy_score": getattr(state.progress, "energy_score", None),
        "realistic_minutes": int(minutes_match.group(1)) if minutes_match else None,
        "main_focus": focus_match.group(1).strip() if focus_match else "",
    }


def _realistic_time_label(state: DashboardState) -> str:
    signal = _morning_signal(state)
    minutes = signal.get("realistic_minutes")
    if minutes is None:
        return tr("No morning check-in", "Нет утреннего чек-ина")
    return f"{minutes} min"


def _list_panel(title: str, items: list[str], empty: str) -> str:
    if items:
        body = "".join(f"<li>{esc(item)}</li>" for item in items)
        content = f"<ul class=\"vm-today-list\">{body}</ul>"
    else:
        content = f"<div class=\"vm-card-note\">{esc(empty)}</div>"
    return f"""
    <div class="vm-soft-panel vm-today-panel">
        <div class="vm-card-title">{esc(title)}</div>
        {content}
    </div>
    """


def render_today_dashboard(state: DashboardState) -> None:
    today = date.today().strftime("%d.%m.%Y")
    plan_title = getattr(state.plan, "title", tr("No active goal", "Нет активной цели")) if state.plan else tr("No active goal", "Нет активной цели")
    energy_value, energy_note = _energy_line(state)
    morning_signal = _morning_signal(state)
    tasks = _main_tasks(state)
    if not tasks and morning_signal.get("main_focus"):
        tasks = [str(morning_signal["main_focus"])]
    windows = _free_windows(state)
    done = _completed_today(state)
    move = _move_today(state)
    next_text = str(morning_signal.get("main_focus") or _today_next_action(state))
    schedule_blocks = _schedule_blocks(state)
    free_label = f"{len(windows)}"
    if state.schedule:
        metrics_json = getattr(state.schedule, "metrics_json", {}) or {}
        free_minutes = metrics_json.get("total_free_minutes")
        if free_minutes is not None:
            free_label = f"{len(windows)} / {round(int(free_minutes) / 60, 1)}h"

    window_rows = [
        f"{_time_range(item)} · {item.get('title') or item.get('category') or 'free'}"
        for item in windows[:4]
        if isinstance(item, dict)
    ]
    schedule_rows = [
        f"{_time_range(item)} · {item.get('title') or item.get('category') or 'block'}"
        for item in schedule_blocks[:6]
        if isinstance(item, dict)
    ]

    render_panel(
        f"""
        <section class="vm-today-hero">
            <div>
                <div class="vm-home-eyebrow">{esc(tr("Today", "Сегодня"))} · {esc(today)}</div>
                <h1 class="vm-today-title">{esc(tr("Your day, one decision at a time.", "Ваш день: одно решение за раз."))}</h1>
                <div class="vm-home-subtitle">{esc(plan_title)}</div>
            </div>
            <div class="vm-next-action-card">
                <div class="vm-card-title">{esc(tr("Next action", "Следующее действие"))}</div>
                <div class="vm-card-value" style="font-size:1.2rem;">{esc(next_text)}</div>
                <div class="vm-card-note">{esc(tr("Chosen from plan, progress, and free windows.", "Выбрано из плана, прогресса и свободных окон."))}</div>
            </div>
        </section>
        """
    )

    cols = st.columns(5)
    cards = [
        (tr("Energy", "Энергия"), energy_value, energy_note),
        (tr("Real time", "Реальное время"), _realistic_time_label(state), tr("from morning check-in", "из утреннего чек-ина")),
        (tr("Main tasks", "Главные задачи"), str(len(tasks)), tr("limit: 1-3", "лимит: 1-3")),
        (tr("Free windows", "Свободные окна"), free_label, tr("from life schedule", "из расписания")),
        (tr("Done", "Сделано"), str(len(done)), tr("from latest check-in", "из последнего чек-ина")),
    ]
    for col, (title, value, note) in zip(cols, cards, strict=True):
        with col:
            render_panel(
                f"""
                <div class="vm-insight-card">
                    <div class="vm-card-title">{esc(title)}</div>
                    <div class="vm-insight-number" style="font-size:1.75rem;">{esc(value)}</div>
                    <div class="vm-card-note">{esc(note)}</div>
                </div>
                """
            )

    left, mid, right = st.columns([1.1, 1, 1])
    with left:
        render_panel(_list_panel(tr("1-3 main tasks", "1-3 главные задачи"), tasks, tr("Create a goal plan to see concrete tasks.", "Создайте план цели, чтобы увидеть конкретные задачи.")))
    with mid:
        render_panel(_list_panel(tr("Free windows", "Свободные окна"), window_rows, tr("Create a life schedule to reveal free windows.", "Создайте расписание, чтобы увидеть свободные окна.")))
    with right:
        render_panel(_list_panel(tr("Move or reduce", "Перенести или уменьшить"), move, tr("Nothing to move yet.", "Пока нечего переносить.")))

    low_left, low_right = st.columns([1, 1])
    with low_left:
        render_panel(_list_panel(tr("Already done", "Уже сделано"), done, tr("No completed tasks recorded today.", "Сегодня ещё нет отмеченных выполненных задач.")))
    with low_right:
        render_panel(_list_panel(tr("Today's plan blocks", "Блоки плана на сегодня"), schedule_rows, tr("Schedule blocks are not available yet.", "Блоки расписания пока недоступны.")))

    action_cols = st.columns(4)
    with action_cols[0]:
        st.page_link(next_action(state)[1], label=next_action(state)[0], use_container_width=True)
    with action_cols[1]:
        st.page_link("pages/3_goal_planning.py", label=tr("Refresh plan", "Обновить план"), use_container_width=True)
    with action_cols[2]:
        st.page_link("pages/9_daily_check_in.py", label=tr("Check in", "Чек-ин"), use_container_width=True)
    with action_cols[3]:
        st.page_link("pages/5_agent_traces.py", label=tr("Why this?", "Почему так?"), use_container_width=True)


def render_panel(html: str) -> None:
    st.markdown(html, unsafe_allow_html=True)


def render_cold_start_status(state: DashboardState) -> None:
    rows = "".join(
        f"""
        <div class="vm-data-row">
            <span>{esc(name)}</span>
            <span class="vm-check" style="background:{'#dff8eb' if ready else '#fff1d6'}; color:{'#1c6b31' if ready else '#7a4d06'} !important;">
                {esc(ready_text if ready else missing_text)}
            </span>
        </div>
        """
        for name, ready, ready_text, missing_text in first_run_rows(state)
    )
    render_panel(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{esc(tr("First launch status", "Статус первого запуска"))}</div>
            {rows}
        </div>
        """
    )


def render_metrics(state: DashboardState) -> None:
    cols = st.columns(4)
    for col, (title, value, note) in zip(cols, metric_items(state), strict=True):
        with col:
            render_panel(
                f"""
                <div class="vm-insight-card">
                    <div class="vm-card-title">{esc(title)}</div>
                    <div class="vm-insight-number" style="font-size:1.75rem;">{esc(value)}</div>
                    <div class="vm-card-note">{esc(note)}</div>
                </div>
                """
            )


def render_context_sources(state: DashboardState) -> None:
    rows = [
        (tr("Profile", "Профиль"), bool(state.profile), tr("baseline signal", "baseline-сигнал")),
        (tr("Schedule", "Расписание"), bool(state.schedule), tr("capacity signal", "capacity-сигнал")),
        (tr("Calendar", "Календарь"), False, tr("busy/free signal", "busy/free-сигнал")),
        (tr("Weather", "Погода"), False, tr("MCP weather context", "MCP weather context")),
        (tr("RAG", "RAG"), True, tr("planning principles", "принципы планирования")),
        (tr("Memory", "Память"), bool(state.memories), tr("behavior patterns", "поведенческие паттерны")),
        (tr("LLM reasoning", "LLM reasoning"), bool(state.llm_provider), llm_display(state)),
    ]
    cards = "".join(
        f"""
        <div class="vm-data-row">
            <span>{esc(name)}</span>
            <span class="vm-check" style="background:{'#dff8eb' if ready else '#fff1d6'}; color:{'#1c6b31' if ready else '#7a4d06'} !important;">
                {esc(note if ready else tr("not loaded", "не загружено"))}
            </span>
        </div>
        """
        for name, ready, note in rows
    )
    render_panel(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{esc(tr("Planning context", "Контекст планирования"))}</div>
            {cards}
        </div>
        """
    )


def render_next_action(state: DashboardState) -> None:
    label, page = next_action(state)
    st.page_link(page, label=label, use_container_width=True)


def render_onboarding(state: DashboardState) -> None:
    left, right = st.columns([1.05, 0.95])
    with left:
        st.subheader(tr("What to do next", "Что делать дальше"))
        steps = [
            (
                tr("Fill profile", "Заполнить профиль"),
                tr("→ sets energy pattern, session length, recovery", "→ задаёт паттерн энергии, длину сессии, восстановление"),
                bool(state.profile),
                "pages/1_profile.py",
            ),
            (
                tr("Create life schedule", "Создать расписание"),
                tr("→ reveals free windows & daily capacity", "→ находит свободные окна и дневной ресурс"),
                bool(state.schedule),
                "pages/2_life_schedule.py",
            ),
            (
                tr("Set first goal", "Задать первую цель"),
                tr("→ generates today's plan + week schedule + monthly milestones", "→ генерирует план на сегодня + расписание недели + вехи месяца"),
                bool(state.plan),
                "pages/3_goal_planning.py",
            ),
            (
                tr("Add daily check-in", "Добавить чек-ин"),
                tr("→ adapts tomorrow's plan based on today's energy", "→ адаптирует завтрашний план по сегодняшней энергии"),
                bool(state.progress),
                "pages/9_daily_check_in.py",
            ),
        ]
        for title, output_hint, ready, page in steps:
            status = tr("done", "готово") if ready else tr("not started", "не начато")
            render_panel(
                f"""
                <div class="vm-data-row" style="flex-direction:column;align-items:flex-start;gap:0.2rem;padding:0.6rem 0;">
                    <div style="display:flex;justify-content:space-between;width:100%;align-items:center;">
                        <strong>{esc(title)}</strong>
                        <span class="vm-check" style="background:{'#dff8eb' if ready else '#fff1d6'}; color:{'#1c6b31' if ready else '#7a4d06'} !important;">{esc(status)}</span>
                    </div>
                    <div class="vm-card-note" style="margin:0;font-size:0.82rem;">{esc(output_hint)}</div>
                </div>
                """
            )
            st.page_link(page, label=tr("Open", "Открыть"), use_container_width=True)
    with right:
        render_cold_start_status(state)
        st.write("")
        render_panel(
            f"""
            <div class="vm-recommendation">
                <div class="vm-card-title">{esc(tr("Next action", "Следующее действие"))}</div>
                <div class="vm-card-value" style="font-size:1.35rem;">{esc(next_action(state)[0])}</div>
                <div class="vm-card-note">{esc(tr("ViceMe will only show real planning numbers after you enter data.", "ViceMe покажет реальные цифры планирования только после ввода данных."))}</div>
            </div>
            """
        )
        render_next_action(state)


def render_ready_state(state: DashboardState) -> None:
    st.subheader(tr("Daily command center", "Центр дня"))
    plan_title = esc(getattr(state.plan, "title", tr("Plan ready", "План готов")))
    render_panel(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{esc(tr("Latest plan", "Последний план"))}</div>
            <div class="vm-card-value" style="font-size:1.25rem;">{plan_title}</div>
            <div class="vm-card-note">{esc(tr(
                "ViceMe generated: today's action + time blocks · week schedule · monthly milestones · overload risk score.",
                "ViceMe сгенерировал: действие на сегодня + блоки времени · расписание на неделю · вехи месяца · риск перегруза."
            ))}</div>
        </div>
        """
    )
    pg_cols = st.columns(2)
    with pg_cols[0]:
        st.page_link("pages/3_goal_planning.py", label=tr("Open goal plan", "Открыть план цели"), use_container_width=True)
    with pg_cols[1]:
        st.page_link("pages/12_summary.py", label=tr("Full session summary", "Итоговый отчёт"), use_container_width=True)


def render_ai_engine(state: DashboardState) -> None:
    settings = get_settings()
    provider_options = ["ollama", "openai", "deepseek", "claude", "gemini", "mock"]
    active_provider = state.llm_provider if state.llm_provider in provider_options else "mock"
    provider = st.selectbox(
        tr("LLM provider", "LLM-провайдер"),
        provider_options,
        index=provider_options.index(active_provider),
        key="llm_provider_select",
    )
    models = model_presets(provider, settings)
    active_model = state.llm_model if state.llm_model in models else models[0]
    model = st.selectbox(
        tr("Model", "Model"),
        models,
        index=models.index(active_model),
        key="llm_model_select",
        disabled=provider == "mock",
    )
    custom_model = st.text_input(
        tr("Custom model name", "Название модели"),
        value="" if model == "Mock" else model,
        key="llm_custom_model",
        disabled=provider == "mock",
    )
    selected_model = "Mock" if provider == "mock" else (custom_model.strip() or model)
    if st.button(tr("Apply LLM choice", "Применить LLM"), use_container_width=True):
        apply_llm_selection(provider, selected_model)
        st.success(tr("LLM choice applied for this Streamlit session.", "LLM применён для текущей Streamlit-сессии."))
        st.rerun()

    if provider == "ollama" and not ollama_models(str(getattr(settings, "ollama_base_url", "http://localhost:11434"))):
        st.caption(tr("Ollama is not reachable or has no models; using configured fallback until Ollama is running.", "Ollama is not reachable or has no models; using configured fallback until Ollama is running."))

    render_panel(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">AI / LLM</div>
            <div class="vm-card-value" style="font-size:1.2rem;">{esc(llm_display(state))}</div>
            <div class="vm-card-note">{esc(tr("LLM traces appear after agents run.", "LLM traces появятся после запуска агентов."))}</div>
        </div>
        """
    )


def render_transparency_notice() -> None:
    render_panel(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{esc(tr("Transparency and domain boundary", "Прозрачность и границы системы"))}</div>
            <div class="vm-card-note">
                {esc(tr(
                    "ViceMe is a planning assistant. It does not diagnose health conditions and does not replace a doctor, lawyer, financial advisor, or emergency service. Agents explain warnings, sources, fallbacks, and schedule proposals before changes are applied.",
                    "ViceMe помогает планировать жизнь и день. Он не ставит диагнозы и не заменяет врача, юриста, финансового консультанта или экстренные службы. Агенты показывают предупреждения, источники, fallback-режимы и предложения по расписанию до применения изменений."
                ))}
            </div>
        </div>
        """
    )


def render_system_readiness(state: DashboardState) -> None:
    settings = get_settings()
    provider = str(state.llm_provider or "mock").lower()
    ollama_reachable = bool(ollama_models(str(getattr(settings, "ollama_base_url", "http://localhost:11434")))) if provider == "ollama" else None
    mode = llm_mode_label(provider)
    ready_rows = [
        ("Provider", provider),
        ("Model", state.llm_model),
        ("Mode", mode),
        ("Mock mode", "On" if provider == "mock" else "Off"),
        ("Ollama reachable", "Yes" if ollama_reachable else "No" if ollama_reachable is False else "N/A"),
    ]
    rows = "".join(
        f'<div class="vm-data-row"><span>{esc(label)}</span><span class="vm-check">{esc(value)}</span></div>'
        for label, value in ready_rows
    )
    render_panel(f'<div class="vm-soft-panel"><div class="vm-card-title">System Readiness</div>{rows}</div>')


def _trace_summary_text(trace: dict[str, Any]) -> str:
    output = trace.get("output") or trace.get("output_summary") or ""
    if isinstance(output, str):
        try:
            payload = json.loads(output)
        except json.JSONDecodeError:
            return output[:220]
        if isinstance(payload, dict):
            if payload.get("summary"):
                return str(payload["summary"])[:220]
            if payload.get("why_this_plan"):
                return str(payload["why_this_plan"])[:220]
            if payload.get("context_warnings"):
                return f"Warnings: {', '.join(map(str, payload.get('context_warnings', [])[:2]))}"[:220]
            if payload.get("planning_principles"):
                return f"Knowledge: {', '.join(map(str, payload.get('planning_principles', [])[:2]))}"[:220]
            if payload.get("feasibility"):
                feasibility = payload.get("feasibility", {})
                return str(feasibility.get("reasoning") or feasibility.get("recommendation") or payload)[:220]
            return str(payload)[:220]
        return str(payload)[:220]
    return str(output)[:220]


def _trace_chain() -> list[dict[str, Any]]:
    live_result = st.session_state.get("latest_agent_trace_result") or {}
    traces = live_result.get("agent_traces", []) if isinstance(live_result, dict) else []
    if traces:
        return traces
    return []


def render_latest_trace(state: DashboardState) -> None:
    trace = state.latest_trace
    if not trace:
        title = tr("No agent trace yet", "Трассировок пока нет")
        note = tr("Run goal planning or daily check-in to capture agent decisions.", "Запустите планирование цели или чек-ин, чтобы увидеть решения агентов.")
    else:
        title = getattr(trace, "agent_name", "Agent")
        note = getattr(trace, "output_summary", "") or tr("Trace saved.", "Трассировка сохранена.")
    render_panel(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{esc(tr("Latest agent decision", "Последнее решение агента"))}</div>
            <div class="vm-card-value" style="font-size:1.15rem;">{esc(title)}</div>
            <div class="vm-card-note">{esc(note)}</div>
        </div>
        """
    )
    traces = _trace_chain()
    with st.popover(tr("Show reasoning trace", "Показать reasoning trace"), use_container_width=True):
        st.caption(
            tr(
                "This is an explainable audit trail, not hidden chain-of-thought. It shows agent order, summaries, LLM metadata, fallbacks, and decisions.",
                "Это объяснимый audit trail, а не скрытая chain-of-thought. Он показывает порядок агентов, summaries, LLM metadata, fallbacks и decisions.",
            )
        )
        if traces:
            for index, item in enumerate(traces, start=1):
                agent_name = item.get("agent_name") or item.get("name") or f"agent_{index}"
                st.markdown(f"**{index}. {agent_name}**")
                st.write(_trace_summary_text(item))
                st.caption(
                    " | ".join(
                        part
                        for part in [
                            f"status={item.get('status', 'success')}",
                            f"llm={item.get('llm_provider') or 'none'}" if item.get("llm_used") else "llm=no",
                            f"fallback={item.get('llm_fallback_used')}",
                            f"cache_hit={item.get('cache_hit', False)}",
                        ]
                    )
                )
        elif trace:
            st.markdown(f"**{getattr(trace, 'agent_name', 'Agent')}**")
            st.write(getattr(trace, "output_summary", "Trace saved."))
            st.caption(
                f"status={getattr(trace, 'status', 'success')} | "
                f"llm={getattr(trace, 'llm_provider', None) or 'none'} | "
                f"fallback={getattr(trace, 'llm_fallback_used', False)}"
            )
        else:
            st.info(tr("Run a goal plan or daily check-in first.", "Сначала запустите goal plan или daily check-in."))
        st.page_link("pages/5_agent_traces.py", label=tr("Open full Agent Traces page", "Открыть полную страницу Agent Traces"))


st.set_page_config(page_title="ViceMe", page_icon="VM", layout="wide")
apply_theme()
require_auth()

state = load_dashboard_state()

render_today_dashboard(state)

st.write("")
if not (state.profile and state.schedule and state.plan):
    render_onboarding(state)

st.write("")
with st.expander(tr("System, AI, and evidence", "System, AI, and evidence"), expanded=False):
    left, right = st.columns([1, 1])
    with left:
        render_ai_engine(state)
        st.write("")
        render_context_sources(state)
    with right:
        render_latest_trace(state)
        st.write("")
        render_system_readiness(state)
        st.write("")
        render_transparency_notice()
