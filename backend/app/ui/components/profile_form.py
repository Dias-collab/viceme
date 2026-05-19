from __future__ import annotations

import html
from datetime import time

import streamlit as st

from app.config import get_settings
from app.db.repository import load_latest_profile, save_profile
from app.db.session import SessionLocal, init_db
from app.schemas.profile import UserProfile
from app.ui.auth import current_user_id
from app.ui.theme import app_language, metric_card


def _render_html(markup: str) -> None:
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _time_text(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


def _safe_index(options: list[str], value: str | None, default: int = 0) -> int:
    return options.index(value) if value in options else default


def _option_label(value: str) -> str:
    if app_language() != "RU":
        return value
    labels = {
        "Morning focus": "Утренний фокус",
        "Afternoon focus": "Дневной фокус",
        "Evening focus": "Вечерний фокус",
        "Variable": "Плавающий режим",
        "After lunch": "После обеда",
        "After work": "После работы",
        "Late evening": "Поздний вечер",
        "Low": "Низкая",
        "Medium": "Средняя",
        "High": "Высокая",
        "Overloaded": "Перегруз",
        "Gentle": "Мягкий",
        "Balanced": "Сбалансированный",
        "Strict": "Строгий",
        "Short blocks": "Короткие блоки",
        "Medium blocks": "Средние блоки",
        "Long blocks": "Длинные блоки",
        "Move earlier": "Перенести раньше",
        "Reduce scope": "Снизить объём",
        "Split task": "Разбить задачу",
        "Recovery first": "Сначала восстановление",
        "Work": "Работа",
        "Commute": "Дорога",
        "Fatigue": "Усталость",
        "Debt/stress": "Долги / стресс",
        "Deadlines": "Дедлайны",
        "Classes": "Занятия",
        "Work shifts": "Смены",
        "Sleep limits": "Ограничения сна",
        "Low energy": "Низкая энергия",
        "Stress": "Стресс",
        "Family duties": "Семейные дела",
    }
    return labels.get(value, value)


def _copy() -> dict[str, str]:
    return {
        "title": _t("Planning baseline", "Базовый профиль планирования"),
        "minimum": _t(
            "You do not need to fill everything. Minimum for the first plan: profile + sleep + focus + workload.",
            "Можно заполнить не всё. Минимум для первого плана: профиль + сон + фокус + загрузка.",
        ),
        "basic": _t("1. Basic information", "1. Базовая информация"),
        "day": _t("2. Day rhythm", "2. Режим дня"),
        "energy": _t("3. Energy and focus", "3. Энергия и фокус"),
        "load": _t("4. Load and constraints", "4. Загрузка и ограничения"),
        "style_section": _t("5. Planning style", "5. Стиль планирования"),
        "system": _t("System summary", "Итог системы"),
        "name": _t("Name or nickname", "Имя или ник"),
        "primary_role": _t("Primary role", "Основная роль"),
        "primary_help": _t(
            "Choose the role that takes the most time.",
            "Выбери роль, которая занимает больше всего времени.",
        ),
        "secondary_roles": _t("Secondary roles", "Дополнительные роли"),
        "city": _t("City", "Город"),
        "timezone": _t("Timezone", "Часовой пояс"),
        "wake": _t("Usually wake up", "Обычно просыпаюсь"),
        "sleep": _t("Usually sleep", "Обычно ложусь"),
        "work_start": _t("Work / study start", "Работа / учёба с"),
        "work_end": _t("Work / study end", "Работа / учёба до"),
        "commute": _t("Commute, minutes per day", "Дорога, минут в день"),
        "focus": _t("Best focus window", "Лучшее окно фокуса"),
        "low_energy": _t("Low-energy window", "Окно спада энергии"),
        "session": _t("Focus session length", "Длина фокус-сессии"),
        "recovery": _t("Recovery need", "Потребность в восстановлении"),
        "workload": _t("Current workload", "Текущая загрузка"),
        "workload_help": _t(
            "How much responsibility or pressure is currently on your typical week.",
            "Насколько сейчас загружена твоя обычная неделя.",
        ),
        "breaks": _t("What usually breaks plans", "Что чаще всего ломает планы"),
        "deadlines": _t("Deadlines", "Дедлайны"),
        "health": _t("Wellbeing and constraints, optional", "Самочувствие и ограничения, optional"),
        "planning_style": _t("Soft / balanced / strict", "Мягкий / сбалансированный / строгий"),
        "block_style": _t("Preferred block size", "Предпочтительный размер блоков"),
        "failure": _t("If the plan breaks", "Что делать, если план сорвался"),
        "save": _t("Save profile", "Сохранить профиль"),
        "baseline": _t("Generate baseline", "Сформировать baseline"),
        "schedule": _t("Go to schedule", "Перейти к расписанию"),
        "login": _t("Login first to save profile to DB.", "Войдите, чтобы сохранить профиль в БД."),
        "saved": _t("Profile saved. Agents can now use this baseline.", "Профиль сохранён. Агенты могут использовать baseline."),
        "readiness": _t("Readiness", "Готовность"),
        "understood": _t("What ViceMe understood", "Что система поняла"),
        "impact": _t("How this changes the plan", "Как это изменит план"),
        "missing": _t("What is missing", "Чего не хватает"),
        "ai_mode": _t("AI mode", "Режим AI"),
        "summary": _t("Generated baseline summary", "Сформированный baseline"),
    }


def _baseline_summary(
    *,
    name: str,
    primary_role: str,
    secondary_roles: list[str],
    workload: str,
    focus_window: str,
    low_energy_window: str,
    session_length: int,
    recovery_need: str,
    planning_style: str,
    plan_breakers: list[str],
) -> str:
    role_text = primary_role
    if secondary_roles:
        role_text = f"{role_text} / {', '.join(secondary_roles)}"

    workload_lower = workload.lower()
    focus_lower = focus_window.lower()
    low_energy_lower = low_energy_window.lower()
    recovery_lower = recovery_need.lower()
    planning_lower = planning_style.lower()
    constraints_text = ", ".join(plan_breakers) if plan_breakers else "not specified"

    if recovery_lower == "high":
        recovery_rule = "protect recovery blocks before adding extra tasks"
    elif recovery_lower == "medium":
        recovery_rule = "add recovery after demanding work"
    else:
        recovery_rule = "use short breaks between demanding blocks"

    if "after work" in low_energy_lower:
        low_energy_rule = "avoid heavy tasks after work"
    else:
        low_energy_rule = f"avoid heavy tasks during {low_energy_lower}"

    if app_language() == "RU":
        workload_ru = {
            "low": "низкую",
            "medium": "среднюю",
            "high": "высокую",
            "overloaded": "перегруз",
        }.get(workload_lower, workload_lower)
        focus_ru = {
            "morning focus": "утро",
            "afternoon focus": "день",
            "evening focus": "вечер",
            "variable": "плавающее окно",
        }.get(focus_lower, focus_lower)
        low_energy_ru = {
            "after lunch": "после обеда",
            "after work": "после работы",
            "late evening": "поздний вечер",
            "variable": "плавающее окно",
        }.get(low_energy_lower, low_energy_lower)
        recovery_ru = {"low": "низкая", "medium": "средняя", "high": "высокая"}.get(recovery_lower, recovery_lower)
        planning_ru = {
            "gentle": "мягкий",
            "balanced": "сбалансированный",
            "strict": "строгий",
        }.get(planning_lower, planning_lower)
        recovery_rule_ru = {
            "protect recovery blocks before adding extra tasks": "сначала защищать восстановление, потом добавлять задачи",
            "add recovery after demanding work": "добавлять восстановление после сложной работы",
            "use short breaks between demanding blocks": "ставить короткие паузы между сложными блоками",
        }.get(recovery_rule, recovery_rule)
        constraints_ru = constraints_text if constraints_text != "not specified" else "не указаны"
        return (
            f"{name or 'Пользователь'} имеет {workload_ru} нагрузку; роли: {role_text}. "
            f"Лучшее окно фокуса: {focus_ru}; спад энергии чаще всего: {low_energy_ru}. "
            f"Система будет использовать рабочие блоки по {session_length} минут, соблюдать стиль планирования "
            f"{planning_ru}, избегать тяжелых задач в период спада энергии, дробить крупные цели "
            f"и учитывать ограничения: {constraints_ru}. Потребность в восстановлении: {recovery_ru}; "
            f"правило планирования: {recovery_rule_ru}."
        )
    return (
        f"{name or 'The user'} has {workload_lower} workload and roles: {role_text}. "
        f"Best focus window: {focus_lower}; low-energy window: {low_energy_lower}. "
        f"The system should use {session_length}-minute blocks, follow a {planning_lower} planning style, "
        f"{low_energy_rule}, split large goals, and account for constraints: {constraints_text}. "
        f"Recovery need is {recovery_lower}, so the planning rule is to {recovery_rule}."
    )

def _readiness(latest_profile: dict, values: dict[str, object]) -> tuple[int, list[str], list[str]]:
    required = {
        _t("name / role", "имя / роль"): bool(values.get("name") and values.get("primary_role")),
        _t("sleep rhythm", "режим сна"): bool(values.get("wake_time") and values.get("sleep_time")),
        _t("focus window", "окно фокуса"): bool(values.get("focus_window")),
        _t("workload", "загрузка"): bool(values.get("workload")),
        _t("session length", "длина сессии"): bool(values.get("session_length")),
        _t("constraints", "ограничения"): bool(values.get("plan_breakers") or values.get("constraints")),
        _t("deadlines", "дедлайны"): bool(values.get("deadlines")),
    }
    completed = [name for name, ready in required.items() if ready]
    missing = [name for name, ready in required.items() if not ready]
    if not latest_profile and len(completed) >= 4:
        return 42, completed[:4], missing + [_t("save profile to DB", "сохранить профиль в БД")]
    score = round(len(completed) / len(required) * 100)
    return score, completed, missing


def render_profile_form() -> None:
    text = _copy()
    user_id = current_user_id()
    latest = None
    if user_id:
        init_db()
        db = SessionLocal()
        try:
            latest = load_latest_profile(db, user_id)
        finally:
            db.close()

    latest_profile = latest.profile_json if latest else {}
    prefs = latest_profile.get("preferences", {}) if latest_profile else {}

    roles = ["Project manager / Developer", "Student", "Developer", "Designer", "Founder", "Researcher", "Employee", "Other"]
    focus_windows = ["Morning focus", "Afternoon focus", "Evening focus", "Variable"]
    low_energy_windows = ["After lunch", "After work", "Late evening", "Variable"]
    recovery_options = ["Low", "Medium", "High"]
    workload_options = ["Low", "Medium", "High", "Overloaded"]
    planning_options = ["Gentle", "Balanced", "Strict"]
    block_options = ["Short blocks", "Medium blocks", "Long blocks"]
    failure_options = ["Move earlier", "Reduce scope", "Split task", "Recovery first"]

    left, right = st.columns([1.25, 1])

    with left:
        st.subheader(text["title"])
        st.caption(text["minimum"])

        with st.form("profile_v2"):
            st.markdown(f"**{text['basic']}**")
            name_col, role_col = st.columns([1.05, 1])
            with name_col:
                name = st.text_input(text["name"], value=latest_profile.get("display_name", "Dias"), placeholder="Dias")
            with role_col:
                primary_role = st.selectbox(
                    text["primary_role"],
                    roles,
                    index=_safe_index(roles, str(prefs.get("primary_role") or latest_profile.get("occupation") or "Project manager / Developer")),
                    help=text["primary_help"],
                )
            secondary_roles = st.multiselect(
                text["secondary_roles"],
                ["ML learner", "Entrepreneur", "Developer", "Designer", "Student", "Researcher", "Caregiver", "Part-time worker"],
                default=prefs.get("secondary_roles", ["ML learner", "Entrepreneur"]),
            )
            city_col, timezone_col = st.columns(2)
            with city_col:
                city = st.text_input(text["city"], value=latest_profile.get("city", "Almaty"))
            with timezone_col:
                timezone = st.text_input(text["timezone"], value=latest_profile.get("timezone", "Asia/Almaty"))

            st.markdown(f"**{text['day']}**")
            wake_col, sleep_col = st.columns(2)
            with wake_col:
                wake_time = st.time_input(text["wake"], value=time.fromisoformat(str(prefs.get("wake_time", "07:00"))))
            with sleep_col:
                sleep_time = st.time_input(text["sleep"], value=time.fromisoformat(str(prefs.get("sleep_time", "23:30"))))
            work_start_col, work_end_col, commute_col = st.columns([1, 1, 0.9])
            with work_start_col:
                work_start = st.time_input(text["work_start"], value=time.fromisoformat(str(prefs.get("work_start", "09:00"))))
            with work_end_col:
                work_end = st.time_input(text["work_end"], value=time.fromisoformat(str(prefs.get("work_end", "18:00"))))
            with commute_col:
                commute_minutes = st.number_input(text["commute"], min_value=0, max_value=240, value=int(prefs.get("commute_minutes", 60)), step=10)

            st.markdown(f"**{text['energy']}**")
            focus_col, low_col = st.columns(2)
            with focus_col:
                focus_window = st.selectbox(
                    text["focus"],
                    focus_windows,
                    index=_safe_index(focus_windows, str(prefs.get("energy_pattern", "Morning focus"))),
                    format_func=_option_label,
                )
            with low_col:
                low_energy_window = st.selectbox(
                    text["low_energy"],
                    low_energy_windows,
                    index=_safe_index(low_energy_windows, str(prefs.get("low_energy_window", "After work")), default=1),
                    format_func=_option_label,
                )
            session_length = st.slider(text["session"], 15, 90, int(prefs.get("session_length", 35)), step=5)
            recovery_need = st.select_slider(
                text["recovery"],
                options=recovery_options,
                value=str(prefs.get("recovery_need", "Medium")),
                format_func=_option_label,
            )

            st.markdown(f"**{text['load']}**")
            workload = st.select_slider(
                text["workload"],
                options=workload_options,
                value=str(prefs.get("workload", "Medium")),
                help=text["workload_help"],
                format_func=_option_label,
            )
            st.caption(text["workload_help"])
            plan_breakers = st.multiselect(
                text["breaks"],
                ["Work", "Commute", "Fatigue", "Debt/stress", "Deadlines", "Classes", "Work shifts", "Sleep limits", "Low energy", "Stress", "Family duties"],
                default=prefs.get("plan_breakers", prefs.get("quick_constraints", ["Work", "Commute", "Fatigue", "Debt/stress", "Deadlines"])),
                format_func=_option_label,
            )
            deadlines = st.text_area(
                text["deadlines"],
                value=str(prefs.get("deadlines", "")),
                placeholder=_t("Finals, project deadline, work submission...", "Экзамены, дедлайн проекта, сдача работы..."),
                height=76,
            )
            with st.expander(text["health"], expanded=False):
                age = st.number_input(_t("Age, optional", "Возраст, optional"), min_value=13, max_value=100, value=int(latest_profile.get("age", 21)))
                health_constraints = st.text_area(
                    _t("Health / wellbeing constraints", "Ограничения по здоровью / самочувствию"),
                    value=", ".join(latest_profile.get("health_constraints", [])) if latest_profile else "",
                    placeholder=_t("Low sleep, migraines, anxiety, medication schedule...", "Недосып, мигрени, тревожность, график лекарств..."),
                    height=86,
                )

            st.markdown(f"**{text['style_section']}**")
            style_col, block_col = st.columns(2)
            with style_col:
                planning_style = st.select_slider(
                    text["planning_style"],
                    options=planning_options,
                    value=str(prefs.get("strictness", "Balanced")),
                    format_func=_option_label,
                )
            with block_col:
                block_style = st.selectbox(
                    text["block_style"],
                    block_options,
                    index=_safe_index(block_options, str(prefs.get("block_style", "Short blocks"))),
                    format_func=_option_label,
                )
            failure_response = st.selectbox(
                text["failure"],
                failure_options,
                index=_safe_index(failure_options, str(prefs.get("failure_response", "Reduce scope")), default=1),
                format_func=_option_label,
            )
            st.caption(
                _t(
                    "Demo mode: profile data is stored locally after sign-in.",
                    "Demo mode: после входа профиль сохраняется локально.",
                )
            )

            save_clicked = st.form_submit_button(text["save"], use_container_width=True)
            baseline_clicked = st.form_submit_button(text["baseline"], use_container_width=True)

        values = {
            "name": name,
            "primary_role": primary_role,
            "wake_time": wake_time,
            "sleep_time": sleep_time,
            "focus_window": focus_window,
            "workload": workload,
            "session_length": session_length,
            "plan_breakers": plan_breakers,
            "constraints": health_constraints,
            "deadlines": deadlines,
        }
        readiness, completed, missing = _readiness(latest_profile, values)
        baseline = _baseline_summary(
            name=name,
            primary_role=primary_role,
            secondary_roles=secondary_roles,
            workload=workload,
            focus_window=focus_window,
            low_energy_window=low_energy_window,
            session_length=session_length,
            recovery_need=recovery_need,
            planning_style=planning_style,
            plan_breakers=plan_breakers,
        )

        if baseline_clicked:
            st.session_state["profile_baseline_summary"] = baseline

        if save_clicked:
            if not user_id:
                st.error(text["login"])
            else:
                profile = UserProfile(
                    display_name=name or "Demo User",
                    age=int(age),
                    city=city or "Almaty",
                    timezone=timezone or "Asia/Almaty",
                    occupation=primary_role.lower(),
                    work_status=primary_role.lower(),
                    preferences={
                        "primary_role": primary_role,
                        "secondary_roles": secondary_roles,
                        "wake_time": _time_text(wake_time),
                        "sleep_time": _time_text(sleep_time),
                        "work_start": _time_text(work_start),
                        "work_end": _time_text(work_end),
                        "commute_minutes": commute_minutes,
                        "energy_pattern": focus_window,
                        "low_energy_window": low_energy_window,
                        "session_length": session_length,
                        "recovery_need": recovery_need,
                        "workload": workload,
                        "plan_breakers": plan_breakers,
                        "deadlines": deadlines,
                        "strictness": planning_style,
                        "block_style": block_style,
                        "failure_response": failure_response,
                        "baseline_summary": baseline,
                    },
                    health_constraints=[item.strip() for item in health_constraints.split(",") if item.strip()],
                )
                db = SessionLocal()
                try:
                    record = save_profile(db, profile, user_id=user_id)
                    record_id = record.id
                finally:
                    db.close()
                st.session_state["profile_baseline_summary"] = baseline
                st.success(f"{text['saved']} #{record_id}.")

        st.page_link("pages/2_life_schedule.py", label=text["schedule"], use_container_width=True)

    with right:
        metric_card(text["readiness"], f"{readiness}%", text["minimum"])
        provider = getattr(get_settings(), "llm_provider", "mock")
        mode = "Mock mode" if provider == "mock" else ("Local mode" if provider == "ollama" else "Cloud mode")
        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{html.escape(text["ai_mode"])}</div>
                <div class="vm-card-value" style="font-size:1.15rem;">{html.escape(mode)} · {html.escape(provider)}</div>
                <div class="vm-card-note">{html.escape(_t("Profile interpretation can run in deterministic mode until an LLM is connected.", "Интерпретация профиля может работать в deterministic mode, пока LLM не подключён."))}</div>
            </div>
            """
        )
        st.write("")

        understood = [
            _t(f"Best focus window: {focus_window}", f"Лучшее окно фокуса: {_option_label(focus_window)}"),
            _t(f"Preferred block: {session_length} minutes", f"Предпочтительный блок: {session_length} минут"),
            _t(f"Recovery need: {recovery_need}", f"Потребность в восстановлении: {_option_label(recovery_need)}"),
            _t(f"Workload: {workload}", f"Загрузка: {_option_label(workload)}"),
            _t(
                f"Plan breaker: {', '.join(plan_breakers) if plan_breakers else 'not specified'}",
                f"Что ломает планы: {', '.join(_option_label(item) for item in plan_breakers) if plan_breakers else 'не указано'}",
            ),
        ]
        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{html.escape(text["understood"])}</div>
                {''.join(f'<div class="vm-data-row"><span>{html.escape(item)}</span><span class="vm-check">{html.escape(_t("signal", "сигнал"))}</span></div>' for item in understood)}
            </div>
            """
        )
        st.write("")

        impact_items = [
            _t("Put deep work into the best focus window.", "Ставить глубокую работу в лучшее окно фокуса."),
            _t(f"Use {session_length}-minute work blocks.", f"Использовать рабочие блоки по {session_length} минут."),
            _t("Add recovery breaks after intense tasks.", "Добавлять восстановительные паузы после сложных задач."),
            _t("Reduce scope instead of treating missed tasks as failure.", "Снижать объём, а не считать сорванный план провалом."),
        ]
        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{html.escape(text["impact"])}</div>
                {''.join(f'<div class="vm-data-row"><span>{html.escape(item)}</span><span class="vm-check">{html.escape(_t("rule", "правило"))}</span></div>' for item in impact_items)}
            </div>
            """
        )
        st.write("")

        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{html.escape(text["missing"])}</div>
                {''.join(f'<div class="vm-data-row"><span>{html.escape(item)}</span><span class="vm-status vm-status-warn">{html.escape(_t("open", "открыто"))}</span></div>' for item in missing)}
            </div>
            """
        )
        if latest:
            st.caption(_t(f"Loaded profile #{latest.id} from DB.", f"Загружен профиль #{latest.id} из БД."))

    st.subheader(text["system"])
    summary = st.session_state.get("profile_baseline_summary") or baseline
    if "???" in str(summary) or "Р" in str(summary) or "СЃ" in str(summary):
        summary = baseline
        st.session_state["profile_baseline_summary"] = baseline
    _render_html(
        f"""
        <div class="vm-soft-panel">
            <div class="vm-card-title">{html.escape(text["summary"])}</div>
            <div class="vm-card-value" style="font-size:1.16rem;">{html.escape(summary)}</div>
        </div>
        """
    )
