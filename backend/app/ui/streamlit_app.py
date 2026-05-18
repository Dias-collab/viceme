from __future__ import annotations

from dataclasses import dataclass
from html import escape
import os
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
from app.ui.auth import current_user_id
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
            (tr("Fill profile", "Заполнить профиль"), bool(state.profile), "pages/1_profile.py"),
            (tr("Create life schedule", "Создать расписание"), bool(state.schedule), "pages/2_life_schedule.py"),
            (tr("Set first goal", "Задать первую цель"), bool(state.plan), "pages/3_goal_planning.py"),
            (tr("Add daily check-in", "Добавить чек-ин"), bool(state.progress), "pages/9_daily_check_in.py"),
        ]
        for title, ready, page in steps:
            status = tr("done", "готово") if ready else tr("not started", "не начато")
            render_panel(
                f"""
                <div class="vm-data-row">
                    <span><strong>{esc(title)}</strong></span>
                    <span class="vm-check" style="background:{'#dff8eb' if ready else '#fff1d6'}; color:{'#1c6b31' if ready else '#7a4d06'} !important;">{esc(status)}</span>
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
    render_panel(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{esc(tr("Latest plan", "Последний план"))}</div>
            <div class="vm-card-value" style="font-size:1.25rem;">{esc(getattr(state.plan, "title", tr("Plan ready", "План готов")))}</div>
            <div class="vm-card-note">{esc(tr("Open Progress or Goals to review generated tasks and proposals.", "Откройте Прогресс или Цели, чтобы посмотреть задачи и предложения."))}</div>
        </div>
        """
    )


def render_ai_engine(state: DashboardState) -> None:
    settings = get_settings()
    provider_options = ["ollama", "openai", "deepseek", "claude", "gemini", "mock"]
    active_provider = state.llm_provider if state.llm_provider in provider_options else "mock"
    provider = st.selectbox(
        tr("LLM provider", "LLM provider"),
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
        tr("Custom model name", "Custom model name"),
        value="" if model == "Mock" else model,
        key="llm_custom_model",
        disabled=provider == "mock",
    )
    selected_model = "Mock" if provider == "mock" else (custom_model.strip() or model)
    if st.button(tr("Apply LLM choice", "Apply LLM choice"), use_container_width=True):
        apply_llm_selection(provider, selected_model)
        st.success(tr("LLM choice applied for this Streamlit session.", "LLM choice applied for this Streamlit session."))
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
            <div class="vm-card-title">{esc(tr("Transparency and domain boundary", "Transparency and domain boundary"))}</div>
            <div class="vm-card-note">
                {esc(tr(
                    "ViceMe is a planning assistant. It does not diagnose health conditions and does not replace a doctor, lawyer, financial advisor, or emergency service. Agents explain warnings, sources, fallbacks, and schedule proposals before changes are applied.",
                    "ViceMe is a planning assistant. It does not diagnose health conditions and does not replace a doctor, lawyer, financial advisor, or emergency service. Agents explain warnings, sources, fallbacks, and schedule proposals before changes are applied."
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


st.set_page_config(page_title="ViceMe", page_icon="VM", layout="wide")
apply_theme()

state = load_dashboard_state()
primary_label, primary_page = next_action(state)

render_panel(
    f"""
    <section class="vm-hero">
        <div class="vm-home-eyebrow">{esc(tr("Home", "Главная"))}</div>
        <h1 class="vm-home-title">{esc(tr("ViceMe is an adaptive AI life planner.", "ViceMe — адаптивный AI-планировщик жизни."))}</h1>
        <div class="vm-home-subtitle">
            {esc(tr(
                "It turns real signals from profile, schedule, goals, check-ins, memory, RAG, calendar, weather, and LLM reasoning into realistic plans and adaptive next actions.",
                "Система превращает реальные сигналы профиля, расписания, целей, чек-инов, памяти, RAG, календаря, погоды и LLM reasoning в реалистичные планы и адаптивные следующие действия."
            ))}
        </div>
    </section>
    """
)

cta_cols = st.columns(3)
with cta_cols[0]:
    st.page_link(primary_page, label=primary_label, use_container_width=True)
with cta_cols[1]:
    st.page_link("pages/5_agent_traces.py", label=tr("View traces", "Посмотреть трассировки"), use_container_width=True)
with cta_cols[2]:
    st.page_link("pages/6_memory_life_tree.py", label=tr("Open memory", "Открыть память"), use_container_width=True)

render_metrics(state)
st.write("")
render_transparency_notice()
st.write("")
render_context_sources(state)
st.write("")

if state.profile and state.schedule and state.plan and state.progress:
    render_ready_state(state)
else:
    render_onboarding(state)

st.write("")
left, right = st.columns([1, 1])
with left:
    render_ai_engine(state)
with right:
    render_latest_trace(state)
    st.write("")
    render_system_readiness(state)
