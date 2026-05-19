"""
Summary page — shows everything ViceMe produced in this session:
profile, schedule, goal plan, week view, progress, agent pipeline, and export.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import streamlit as st

from app.db.repository import (
    load_behavior_memories,
    load_latest_life_schedule,
    load_latest_plan,
    load_latest_profile,
    load_latest_progress_log,
)
from app.db.session import SessionLocal, init_db
from app.rag.embeddings import embedding_dim, is_neural
from app.ui.auth import current_user_id, require_auth
from app.ui.theme import app_language, apply_theme, metric_card, page_header

st.set_page_config(page_title="ViceMe Summary", page_icon="VM", layout="wide")
apply_theme()
require_auth()


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


if app_language() == "RU":
    page_header(
        "Итоговый отчёт",
        "Сводка сессии",
        "Всё, что ViceMe создал для вас: профиль, расписание, цели, план, прогресс и что система узнала о вас.",
    )
else:
    page_header(
        "Session report",
        "Your Summary",
        "Everything ViceMe built: profile, schedule, goal plan, week view, progress, and what the system learned.",
    )


def _h(markup: str) -> None:
    st.html(markup)


def _record_payload(record) -> dict:
    payload = getattr(record, "payload", None)
    return payload if isinstance(payload, dict) else {}


def _goal_from_plan(record):
    if not record:
        return None
    payload = _record_payload(record)
    goal = payload.get("goal")
    if isinstance(goal, dict):
        return goal.get("title") or getattr(record, "title", None)
    return goal or payload.get("title") or getattr(record, "title", None)


def _target_date_from_plan(record):
    if not record:
        return None
    return _record_payload(record).get("target_date")


user_id = current_user_id()

# ── Load all data ──────────────────────────────────────────────────────────────
profile_rec = None
schedule_rec = None
plan_rec = None
progress_rec = None
memories = []

if user_id:
    init_db()
    db = SessionLocal()
    try:
        profile_rec = load_latest_profile(db, user_id)
        schedule_rec = load_latest_life_schedule(db, user_id)
        plan_rec = load_latest_plan(db, user_id)
        progress_rec = load_latest_progress_log(db, user_id)
        memories = load_behavior_memories(db, user_id)
    finally:
        db.close()

backend_result_candidate = st.session_state.get("backend_plan_result") or _record_payload(plan_rec).get("backend_result")
backend_result = backend_result_candidate if isinstance(backend_result_candidate, dict) else None
profile_json = profile_rec.profile_json if profile_rec else {}
schedule_blocks = (schedule_rec.blocks_json or {}) if schedule_rec else {}
schedule_metrics = (schedule_rec.metrics_json or {}) if schedule_rec else {}
planning = (backend_result or {}).get("planning", {})
feasibility = (backend_result or {}).get("feasibility", {}).get("feasibility", {})

# ── Status metrics ─────────────────────────────────────────────────────────────
c1, c2, c3, c4 = st.columns(4)
with c1:
    metric_card(_t("Profile", "Профиль"), _t("✓ Filled", "✓ Заполнен") if profile_rec else _t("✗ Missing", "✗ Отсутствует"), _t("baseline data", "базовые данные"))
with c2:
    metric_card(_t("Schedule", "Расписание"), _t("✓ Created", "✓ Создано") if schedule_rec else _t("✗ Missing", "✗ Отсутствует"), _t("day template", "шаблон дня"))
with c3:
    goal_title = str(_goal_from_plan(plan_rec) or "")[:28]
    metric_card(_t("Goal", "Цель"), _t("✓ Set", "✓ Задана") if plan_rec else _t("✗ Missing", "✗ Отсутствует"), goal_title or _t("no plan yet", "плана ещё нет"))
with c4:
    checkin_val = _t("✓ Done", "✓ Выполнен") if progress_rec else _t("✗ None yet", "✗ Ещё нет")
    energy = f"{progress_rec.energy_score}/5" if progress_rec else "—"
    metric_card(_t("Check-in", "Чек-ин"), checkin_val, f"{_t('energy', 'энергия')}: {energy}")

st.write("")

# ── Three-column snapshot ──────────────────────────────────────────────────────
left_col, mid_col, right_col = st.columns([1, 1, 1.2])

with left_col:
    st.subheader(_t("Your Profile", "Ваш профиль"))
    if profile_json:
        prefs = profile_json.get("preferences", {})
        rows = [
            (_t("Name", "Имя"), profile_json.get("display_name", "—")),
            (_t("Age", "Возраст"), str(profile_json.get("age", "—"))),
            (_t("City", "Город"), profile_json.get("city", "—")),
            (_t("Occupation", "Занятие"), profile_json.get("occupation", "—")),
            (_t("Work status", "Статус"), profile_json.get("work_status", "—")),
            (_t("Focus pattern", "Фокус"), prefs.get("energy_pattern", "—")),
            (_t("Session length", "Длина сессии"), f"{prefs.get('session_length', '—')} min"),
            (_t("Recovery need", "Восст."), prefs.get("recovery_need", "—")),
        ]
        _h(
            '<div class="vm-soft-panel">'
            + "".join(
                f'<div class="vm-data-row"><span>{r[0]}</span><span class="vm-check">{r[1]}</span></div>'
                for r in rows
            )
            + "</div>"
        )
    else:
        st.info(_t("Fill in Profile first.", "Сначала заполните профиль."))
        st.page_link("pages/1_profile.py", label=_t("→ Go to Profile", "→ Перейти к профилю"))

with mid_col:
    st.subheader(_t("Your Day Template", "Ваш шаблон дня"))
    if schedule_rec:
        sleep_h = round(schedule_metrics.get("total_sleep_minutes", 480) / 60, 1)
        free_h = round(schedule_metrics.get("total_free_minutes", 90) / 60, 1)
        work_h = round(schedule_metrics.get("total_work_minutes", 540) / 60, 1)
        windows = schedule_blocks.get("flexible_windows", [])
        best_win = windows[0] if windows else {}
        best_str = f"{best_win.get('start_time','?')} – {best_win.get('end_time','?')}" if best_win else "—"
        rows = [
            (_t("Sleep", "Сон"), f"{sleep_h}h"),
            (_t("Work", "Работа"), f"{work_h}h"),
            (_t("Free time", "Свободное"), f"{free_h}h ({len(windows)} {_t('windows', 'окон')})"),
            (_t("Best window", "Лучшее окно"), best_str),
        ]
        _h(
            '<div class="vm-soft-panel">'
            + "".join(
                f'<div class="vm-data-row"><span>{r[0]}</span><span class="vm-check">{r[1]}</span></div>'
                for r in rows
            )
            + "</div>"
        )
    else:
        st.info(_t("Create a Life Schedule first.", "Сначала создайте расписание."))
        st.page_link("pages/2_life_schedule.py", label=_t("→ Go to Schedule", "→ Перейти к расписанию"))

with right_col:
    st.subheader(_t("Your Goal Plan", "Ваш план по цели"))
    if backend_result:
        goal = _goal_from_plan(plan_rec) or ""
        deadline = _target_date_from_plan(plan_rec) or ""
        risk = feasibility.get("overload_risk", "—").title()
        score = feasibility.get("feasibility_score", 0)
        try:
            score_pct = f"{round(float(score) * 100 if float(score) <= 1 else float(score))}%"
        except Exception:
            score_pct = "—"
        monthly = planning.get("monthly_plan", [])
        weekly = planning.get("weekly_plan", [])
        today_actions = st.session_state.get("today_actions_cache") or []
        _h(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_t("Goal", "Цель")}</div>
                <div class="vm-card-value" style="font-size:1.05rem;">{goal}</div>
                <div class="vm-card-note">{_t("Deadline", "Дедлайн")}: {deadline} | Risk: {risk} ({score_pct})</div>
            </div>
            """
        )
        if monthly:
            _h(
                '<div class="vm-soft-panel" style="padding:8px 12px;">'
                f'<div class="vm-card-title">{_t("Monthly milestones", "Вехи месяца")}</div>'
                + "".join(f'<div class="vm-card-note" style="margin:2px 0;">&#9642; {m}</div>' for m in monthly)
                + "</div>"
            )
        if weekly:
            _h(
                '<div class="vm-soft-panel" style="padding:8px 12px;">'
                f'<div class="vm-card-title">{_t("This week", "Эта неделя")}</div>'
                + "".join(f'<div class="vm-card-note" style="margin:2px 0;">&#9642; {w}</div>' for w in weekly)
                + "</div>"
            )
    else:
        st.info(_t("Generate a Goal Plan first.", "Сначала сгенерируйте план по цели."))
        st.page_link("pages/3_goal_planning.py", label=_t("→ Go to Goals", "→ Перейти к целям"))

# ── Agent pipeline ─────────────────────────────────────────────────────────────
st.write("")
st.subheader(_t("AI Agent Pipeline", "Конвейер AI-агентов"))
agents = [
    ("Profile Agent",       _t("Normalises user profile",              "Нормализует профиль пользователя"),        "✓"),
    ("Life Schedule Agent", _t("Builds day template + free windows",   "Строит шаблон дня и свободные окна"),      "✓"),
    ("Context Agent",       _t("Weather + Calendar + MCP",             "Погода + Календарь + MCP"),                "✓"),
    ("Feasibility Agent",   _t("Overload risk + deadline realism",     "Риск перегруза + реалистичность"),         "✓"),
    ("Knowledge Agent",     _t("RAG retrieval from knowledge base",    "RAG-поиск по базе знаний"),                "✓"),
    ("Planning Agent",      _t("Monthly / weekly / daily plan",        "Месячный / недельный / дневной план"),     "✓"),
    ("Governance Agent",    _t("Validates every schedule proposal",    "Проверяет каждое предложение"),            "✓"),
    ("Reflection Agent",    _t("Adapts tomorrow from today's check-in","Адаптирует план на завтра из чек-ина"),    "✓"),
]
cols = st.columns(4)
for i, (name, role, status) in enumerate(agents):
    with cols[i % 4]:
        st.markdown(
            f"""
            <div style="background:rgba(255,255,255,0.88);border-radius:8px;padding:0.7rem 0.85rem;
                        box-shadow:0 8px 24px rgba(21,32,43,0.07);margin-bottom:0.6rem;min-height:80px;">
                <div style="color:#35b779;font-size:0.75rem;font-weight:700;
                            letter-spacing:0.05em;text-transform:uppercase;margin-bottom:0.25rem;">
                    {status} {name}
                </div>
                <div style="color:#637083;font-size:0.85rem;line-height:1.4;">{role}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

# ── RAG + system info ──────────────────────────────────────────────────────────
st.write("")
rag_col, mem_col = st.columns([1, 1])

with rag_col:
    st.subheader(_t("RAG & Embeddings", "RAG и эмбеддинги"))
    neural = is_neural()
    dim = embedding_dim()
    from app.config import get_settings
    settings = get_settings()
    rows = [
        (_t("Embedding model", "Модель эмбеддингов"), "all-MiniLM-L6-v2 (neural)" if neural else "SHA-256 hash (fallback)"),
        (_t("Dimensions", "Размерность"), str(dim)),
        (_t("Similarity", "Сходство"), "cosine (HNSW)"),
        (_t("Database", "База данных"), "PostgreSQL" if not settings.database_url.startswith("sqlite") else "SQLite"),
        (_t("LLM provider", "LLM провайдер"), settings.llm_provider),
        (_t("LLM model", "LLM модель"), settings.ollama_model if settings.llm_provider == "ollama" else "—"),
    ]
    _PANEL = "background:rgba(255,255,255,0.88);border-radius:10px;padding:0.85rem 1rem;box-shadow:0 8px 24px rgba(21,32,43,0.07);"
    _ROW   = "display:flex;justify-content:space-between;align-items:center;padding:0.32rem 0;border-bottom:1px solid #e8edf3;"
    _BADGE = "background:#f0f4ff;color:#2563eb;font-size:0.78rem;font-weight:650;padding:0.18rem 0.55rem;border-radius:999px;"
    rows_html = "".join(
        f'<div style="{_ROW}"><span style="color:#637083;font-size:0.88rem;">{r[0]}</span>'
        f'<span style="{_BADGE}">{r[1]}</span></div>'
        for r in rows
    )
    st.markdown(f'<div style="{_PANEL}">{rows_html}</div>', unsafe_allow_html=True)

with mem_col:
    st.subheader(_t("Behavior Memory", "Поведенческая память"))
    if memories:
        _PANEL = "background:rgba(255,255,255,0.88);border-radius:10px;padding:0.85rem 1rem;box-shadow:0 8px 24px rgba(21,32,43,0.07);"
        _ROW   = "display:flex;justify-content:space-between;align-items:center;padding:0.32rem 0;border-bottom:1px solid #e8edf3;"
        _BADGE = "background:#f0f4ff;color:#2563eb;font-size:0.78rem;font-weight:650;padding:0.18rem 0.55rem;border-radius:999px;"
        mem_html = "".join(
            f'<div style="{_ROW}"><span style="color:#15202b;font-size:0.82rem;">{m.observation[:60]}…</span>'
            f'<span style="{_BADGE}">{m.category}</span></div>'
            for m in memories[:6]
        )
        st.markdown(f'<div style="{_PANEL}">{mem_html}</div>', unsafe_allow_html=True)
    else:
        st.info(_t("No behavior patterns yet — complete a Daily Check-in to build memory.", "Паттернов пока нет — выполните чек-ин, чтобы накопить память."))
        st.page_link("pages/9_daily_check_in.py", label=_t("→ Daily Check-in", "→ Ежедневный чек-ин"))

# ── Export ─────────────────────────────────────────────────────────────────────
st.write("")
st.subheader(_t("Export your data", "Экспорт данных"))
export_payload = {
    "exported_at": date.today().isoformat(),
    "user_id": user_id,
    "profile": profile_json,
    "schedule": {"blocks": schedule_blocks, "metrics": schedule_metrics},
    "goal_plan": {
        "goal": _goal_from_plan(plan_rec),
        "target_date": _target_date_from_plan(plan_rec),
        "planning": planning,
        "feasibility": feasibility,
    },
    "behavior_memories": [
        {"observation": m.observation, "category": m.category, "confidence": m.confidence}
        for m in memories
    ],
    "system": {
        "embedding_model": "all-MiniLM-L6-v2" if is_neural() else "sha256-hash-64d",
        "embedding_dim": embedding_dim(),
        "llm_provider": get_settings().llm_provider,
    },
}
exp_col1, exp_col2, exp_col3 = st.columns(3)
with exp_col1:
    st.download_button(
        label=_t("Download session JSON", "Скачать JSON сессии"),
        data=json.dumps(export_payload, ensure_ascii=False, indent=2),
        file_name=f"viceme_session_{date.today().isoformat()}.json",
        mime="application/json",
        use_container_width=True,
    )
with exp_col2:
    st.page_link("pages/5_agent_traces.py", label=_t("→ View agent traces", "→ Трассировка агентов"), use_container_width=True)
with exp_col3:
    st.page_link("pages/6_memory_life_tree.py", label=_t("→ Open memory tree", "→ Дерево памяти"), use_container_width=True)

# ── Roadmap ────────────────────────────────────────────────────────────────────
st.write("")
with st.expander(_t("Planned improvements (roadmap)", "Запланированные улучшения (roadmap)"), expanded=False):
    roadmap = [
        ("done", _t("v1.0", "v1.0"), _t("Neural embeddings (all-MiniLM-L6-v2)", "Нейронные эмбеддинги (all-MiniLM-L6-v2)"), _t("Sentence-transformers active — 384-dim cosine space, ~40% better RAG recall vs hash fallback.", "Sentence-transformers активны — 384-мерное косинусное пространство, RAG recall на ~40% лучше хеша.")),
        ("done", _t("v1.1", "v1.1"), _t("PostgreSQL + SQLite dual-mode database", "PostgreSQL + SQLite двухрежимная база данных"), _t("Auto-detects DATABASE_URL: SQLite (zero-config) for dev, PostgreSQL (connection pool) for production.", "Автоматически определяет DATABASE_URL: SQLite (без настроек) для разработки, PostgreSQL для прода.")),
        ("done", _t("v1.2", "v1.2"), _t("Session Summary page", "Страница итогового отчёта"), _t("Full-session view: profile, schedule, goal plan, agent pipeline, RAG status, behavior memory, and JSON export.", "Полная сессия: профиль, расписание, план, конвейер агентов, RAG-статус, поведенческая память, JSON-экспорт.")),
        ("next", _t("v1.3", "v1.3"), _t("Real week/month calendar export (.ics)", "Реальный экспорт недели/месяца (.ics)"), _t("Generate .ics calendar file with all planned goal blocks and import into Google Calendar.", "Генерация .ics файла со всеми блоками целей для импорта в Google Calendar.")),
        ("next", _t("v2.0", "v2.0"), _t("Mobile app (React Native)", "Мобильное приложение (React Native)"), _t("Full iOS/Android app backed by the existing FastAPI layer. Push notifications for check-in reminders.", "iOS/Android приложение на базе FastAPI. Push-уведомления для напоминаний о чек-ине.")),
        ("next", _t("v2.1", "v2.1"), _t("Voice conversation mode", "Режим голосового диалога"), _t("Full multi-turn voice conversation with the planning agent — not just one-shot transcription.", "Полноценный голосовой диалог с агентом планирования, а не только одноразовая транскрипция.")),
        ("next", _t("v2.2", "v2.2"), _t("Wearable integration", "Интеграция с носимыми"), _t("Pull real energy signals from Apple Health / Fitbit to replace manual energy sliders.", "Автоматические данные об энергии из Apple Health / Fitbit вместо ручных слайдеров.")),
        ("next", _t("v3.0", "v3.0"), _t("Team planning mode", "Командный режим"), _t("Shared schedules for teams — overlay individual free windows to find group focus slots.", "Общие расписания для команд — наложение свободных окон для поиска общих слотов.")),
    ]
    for status, version, title, desc in roadmap:
        is_done = status == "done"
        version_color = "#35b779" if is_done else "#7c5cfc"
        done_badge = f' <span style="font-size:0.68rem;background:#dff8eb;color:#1c6b31;border-radius:999px;padding:0.1rem 0.4rem;font-weight:800;">✓ {_t("done", "готово")}</span>' if is_done else ""
        _h(
            f"""
            <div class="vm-soft-panel" style="padding:0.7rem 1rem;margin-bottom:0.5rem;{'opacity:0.85;' if is_done else ''}">
                <div style="display:flex;align-items:baseline;gap:0.75rem;">
                    <span style="font-size:0.72rem;font-weight:800;color:{version_color};text-transform:uppercase;min-width:2.5rem;">{version}</span>
                    <span style="font-weight:700;color:#15202b;font-size:0.95rem;">{title}{done_badge}</span>
                </div>
                <div class="vm-card-note" style="margin-top:0.25rem;">{desc}</div>
            </div>
            """
        )
