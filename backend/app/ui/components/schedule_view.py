from __future__ import annotations

import os
from datetime import time

import requests
import streamlit as st

from app.config import get_settings
from app.db.repository import load_latest_life_schedule, load_latest_profile
from app.db.session import SessionLocal, init_db
from app.orchestrator.graph import run_phase2_life_schedule_flow
from app.ui.auth import current_user_id
from app.ui.theme import app_language, metric_card


def _llm_status() -> tuple[str, bool]:
    """Return (provider_name, is_ready). Ollama is checked live; others assumed ready if key set."""
    provider = str(os.getenv("LLM_PROVIDER", "mock")).lower()
    if provider == "ollama":
        base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        try:
            requests.get(f"{base_url}/api/tags", timeout=2).raise_for_status()
            return "ollama", True
        except Exception:
            return "ollama", False
    if provider == "mock":
        return "mock", True
    # openai / deepseek / claude / gemini — assume ready, will fail at call time if key missing
    return provider, True


DAY_MINUTES = 24 * 60


def _to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _format_minutes(value: int) -> str:
    value = value % DAY_MINUTES
    return f"{value // 60:02d}:{value % 60:02d}"


def _duration(start: int, end: int) -> int:
    if end < start:
        end += DAY_MINUTES
    return end - start


def _hours(minutes: int) -> str:
    hours = minutes / 60
    return f"{hours:.1f}h"


def _capacity_band(minutes: int) -> str:
    if minutes < 60:
        return _label("under 1 hour", "менее 1 часа")
    if minutes <= 120:
        return _label("about 1-2 hours", "около 1-2 часов")
    return _label(f"about {_hours(minutes)}", f"около {_hours(minutes)}")


def _schedule_analysis(
    *,
    awake_minutes: int,
    sleep_minutes: int,
    fixed_minutes: int,
    free_minutes: int,
    windows: list[dict[str, int | str]],
    session_length: int = 35,
) -> dict[str, int | str | dict[str, int | str] | None]:
    load_ratio = fixed_minutes / awake_minutes if awake_minutes else 1
    if load_ratio >= 0.82 or sleep_minutes < 420:
        overload_risk = "High"
        usable_capacity = min(free_minutes, 120)
        heavy_blocks = 1 if usable_capacity >= session_length else 0
    elif load_ratio >= 0.68:
        overload_risk = "Medium"
        usable_capacity = min(free_minutes, 180)
        heavy_blocks = min(2, max(0, usable_capacity // max(session_length, 1)))
    else:
        overload_risk = "Low"
        usable_capacity = free_minutes
        heavy_blocks = max(0, usable_capacity // max(session_length, 1))

    best_window = max(windows, key=lambda item: _duration(int(item["start"]), int(item["end"]))) if windows else None
    recommended_focus_minutes = min(session_length, usable_capacity) if heavy_blocks else 0
    weekly_capacity = usable_capacity * 5
    monthly_capacity = round(weekly_capacity * 4.3)
    recommendation = (
        _label(
            "The day is heavily loaded. Real planning capacity is about 1-2 hours. Do not add more than one demanding task; use one short focus block and protect recovery.",
            "День сильно загружен. Реальный ресурс планирования — около 1-2 часов. Не добавляй больше одной тяжёлой задачи, используй один короткий блок фокуса и защити время восстановления.",
        )
        if overload_risk == "High"
        else _label(
            "Use available windows carefully and keep at least one recovery buffer.",
            "Используй свободные окна аккуратно и оставь хотя бы один буфер восстановления.",
        )
    )
    return {
        "load_ratio": round(load_ratio, 2),
        "overload_risk": overload_risk,
        "usable_capacity_minutes": usable_capacity,
        "heavy_blocks": heavy_blocks,
        "recommended_focus_minutes": recommended_focus_minutes,
        "best_window": best_window,
        "weekly_capacity_minutes": weekly_capacity,
        "monthly_capacity_minutes": monthly_capacity,
        "recommendation": recommendation,
        "capacity_band": _capacity_band(usable_capacity),
    }


def _time_value(value: time) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def _parse_time_value(value: str | time | None, fallback: time) -> time:
    if isinstance(value, time):
        return value
    if not value:
        return fallback
    try:
        return time.fromisoformat(str(value))
    except ValueError:
        return fallback


def _block(start: int, end: int, title: str, kind: str) -> dict[str, int | str]:
    return {"start": start, "end": end, "title": title, "kind": kind}


def _build_schedule(
    wake_time: time,
    sleep_time: time,
    work_start: time,
    work_end: time,
    commute_minutes: int,
    breakfast_minutes: int,
    lunch_minutes: int,
    dinner_minutes: int,
    rest_minutes: int,
) -> list[dict[str, int | str]]:
    wake = _to_minutes(wake_time)
    sleep = _to_minutes(sleep_time)
    work_start_minutes = _to_minutes(work_start)
    work_end_minutes = _to_minutes(work_end)

    commute_to_work_start = max(wake, work_start_minutes - commute_minutes)
    breakfast_start = wake + 30
    dinner_start = work_end_minutes + commute_minutes
    rest_start = max(dinner_start + dinner_minutes, sleep - rest_minutes - 30)

    blocks = [
        _block(wake, wake + 30, "Morning routine", "routine"),
        _block(breakfast_start, breakfast_start + breakfast_minutes, "Breakfast", "meal"),
        _block(commute_to_work_start, work_start_minutes, "Commute", "commute"),
        _block(work_start_minutes, work_end_minutes, "Work", "work"),
        _block(work_end_minutes, work_end_minutes + commute_minutes, "Commute", "commute"),
        _block(dinner_start, dinner_start + dinner_minutes, "Dinner", "meal"),
        _block(rest_start, rest_start + rest_minutes, "Rest", "rest"),
        _block(sleep, wake + DAY_MINUTES, "Sleep", "sleep"),
    ]
    return sorted(blocks, key=lambda item: int(item["start"]))


def _free_windows(blocks: list[dict[str, int | str]], wake: int, sleep: int) -> list[dict[str, int | str]]:
    day_end = sleep if sleep > wake else sleep + DAY_MINUTES
    day_blocks = [
        block
        for block in blocks
        if block["kind"] != "sleep" and int(block["end"]) > wake and int(block["start"]) < day_end
    ]

    windows = []
    cursor = wake
    for block in day_blocks:
        start = int(block["start"])
        end = int(block["end"])
        if start > cursor:
            windows.append(_block(cursor, start, "Free window", "free"))
        cursor = max(cursor, end)

    if cursor < day_end:
        windows.append(_block(cursor, day_end, "Free window", "free"))

    return [window for window in windows if _duration(int(window["start"]), int(window["end"])) >= 30]


def _render_timeline(blocks: list[dict[str, int | str]]) -> None:
    kind_labels = {
        "routine": "Routine",
        "meal": "Meal",
        "commute": "Travel",
        "work": "Fixed",
        "rest": "Recovery",
        "sleep": "Sleep",
        "free": "Open",
    }
    events_html = []
    for block in blocks:
        start = int(block["start"])
        end = int(block["end"])
        kind = str(block["kind"])
        events_html.append(
            f'<div class="vm-event vm-event-{kind}">'
            f'<div class="vm-event-time">{_format_minutes(start)}-{_format_minutes(end)}</div>'
            "<div>"
            f'<div class="vm-event-title">{block["title"]}</div>'
            f'<div class="vm-card-note">{kind_labels.get(kind, "Block")} | {_hours(_duration(start, end))}</div>'
            "</div>"
            "</div>"
        )
    st.markdown(f'<div class="vm-timeline">{"".join(events_html)}</div>', unsafe_allow_html=True)


def _render_html(markup: str) -> None:
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _label(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


def _render_legend() -> None:
    labels = [
        ("Work", "Работа", "work"),
        ("Meal", "Еда", "meal"),
        ("Commute", "Дорога", "commute"),
        ("Recovery", "Восстановление", "rest"),
        ("Free", "Свободное окно", "free"),
        ("Sleep", "Сон", "sleep"),
    ]
    items = "".join(
        f'<span class="vm-pill vm-event-{kind}">{_label(en, ru)}</span>'
        for en, ru, kind in labels
    )
    st.markdown(f'<div class="vm-pill-row">{items}</div>', unsafe_allow_html=True)


def _render_goal_windows(windows: list[dict[str, int | str]]) -> None:
    if not windows:
        st.error(_label("No free windows detected.", "Свободные окна не найдены."))
        return
    for index, window in enumerate(windows, start=1):
        start = int(window["start"])
        end = int(window["end"])
        duration = _duration(start, end)
        if duration >= 60 and index == 1:
            recommendation = _label("light focus task", "легкая фокус-задача")
            use_for = _label("goal progress", "прогресс по цели")
        else:
            recommendation = _label("reflection / tomorrow prep", "рефлексия / подготовка завтра")
            use_for = _label("low-energy task", "задача с низкой нагрузкой")
        _render_html(
            f"""
            <div class="vm-event vm-event-free">
                <div class="vm-event-time">{_format_minutes(start)}-{_format_minutes(end)}</div>
                <div>
                    <div class="vm-event-title">{_label("Recommended", "Рекомендация")}: {recommendation}</div>
                    <div class="vm-card-note">{_label("Duration", "Длительность")}: {_hours(duration)} | {use_for}</div>
                </div>
            </div>
            """
        )


def render_schedule_view() -> None:
    user_id = current_user_id() or "streamlit-demo-user"
    latest_profile_payload = {}
    profile_prefs = {}
    if current_user_id():
        init_db()
        db = SessionLocal()
        try:
            latest_profile = load_latest_profile(db, current_user_id())
        finally:
            db.close()
        if latest_profile and latest_profile.profile_json:
            latest_profile_payload = latest_profile.profile_json
            profile_prefs = latest_profile_payload.get("preferences", {})

    defaults = {
        "wake_time": _parse_time_value(profile_prefs.get("wake_time"), time(7, 0)),
        "sleep_time": _parse_time_value(profile_prefs.get("sleep_time"), time(22, 30)),
        "work_start": _parse_time_value(profile_prefs.get("work_start"), time(9, 0)),
        "work_end": _parse_time_value(profile_prefs.get("work_end"), time(18, 0)),
        "commute_minutes": int(profile_prefs.get("commute_minutes", 60) or 60),
        "breakfast_minutes": 30,
        "lunch_minutes": 45,
        "dinner_minutes": 60,
        "rest_minutes": 60,
    }

    if "life_schedule_inputs" not in st.session_state:
        st.session_state["life_schedule_inputs"] = defaults

    form_col, snap_col, vis_col = st.columns([1.05, 1.05, 1.6])

    with form_col:
        if profile_prefs:
            _render_html(
                f"""
                <div class="vm-soft-panel">
                    <div class="vm-card-title">{_label("Profile data detected", "Данные профиля найдены")}</div>
                    <div class="vm-card-note">{_label("Schedule inputs are prefilled from Profile v2: sleep, work/study hours, commute and recovery preferences.", "Поля расписания заполняются из Profile v2: сон, работа/учёба, дорога и восстановление.")}</div>
                </div>
                """
            )
            if st.button(_label("Reload schedule fields from profile", "Заполнить поля из профиля"), use_container_width=True):
                st.session_state["life_schedule_inputs"] = defaults
                st.rerun()
        with st.form("life_schedule_form"):
            st.subheader(_label("Build the day", "Построить день"))
            wake_col, sleep_col = st.columns(2)
            with wake_col:
                wake_time = st.time_input(_label("Wake time", "Подъём"), value=st.session_state["life_schedule_inputs"]["wake_time"])
            with sleep_col:
                sleep_time = st.time_input(_label("Sleep time", "Отход ко сну"), value=st.session_state["life_schedule_inputs"]["sleep_time"])

            work_col1, work_col2 = st.columns(2)
            with work_col1:
                work_start = st.time_input(_label("Work / study start", "Начало работы / учёбы"), value=st.session_state["life_schedule_inputs"]["work_start"])
            with work_col2:
                work_end = st.time_input(_label("Work / study end", "Конец работы / учёбы"), value=st.session_state["life_schedule_inputs"]["work_end"])

            commute_minutes = st.number_input(
                _label("Commute each way (min)", "Дорога в одну сторону (мин)"),
                min_value=0,
                max_value=180,
                value=st.session_state["life_schedule_inputs"]["commute_minutes"],
                step=5,
            )

            meal_col1, meal_col2, meal_col3 = st.columns(3)
            with meal_col1:
                breakfast_minutes = st.number_input(_label("Breakfast (min)", "Завтрак (мин)"), 0, 120, st.session_state["life_schedule_inputs"]["breakfast_minutes"], 5)
            with meal_col2:
                lunch_minutes = st.number_input(_label("Lunch (min)", "Обед (мин)"), 0, 120, st.session_state["life_schedule_inputs"]["lunch_minutes"], 5)
            with meal_col3:
                dinner_minutes = st.number_input(_label("Dinner (min)", "Ужин (мин)"), 0, 150, st.session_state["life_schedule_inputs"]["dinner_minutes"], 5)

            rest_minutes = st.number_input(
                _label("Recovery buffer (min)", "Буфер восстановления (мин)"),
                min_value=0,
                max_value=240,
                value=st.session_state["life_schedule_inputs"]["rest_minutes"],
                step=5,
            )
            llm_provider, llm_ready = _llm_status()
            use_mock = st.checkbox(
                _label("Use Mock LLM (instant, no Ollama needed)", "Mock LLM — мгновенно, без Ollama"),
                value=(not llm_ready),
                help=_label(
                    "Mock returns deterministic answers instantly. Use for UI testing or when Ollama is slow.",
                    "Mock возвращает детерминированные ответы мгновенно. Используй для тестов UI или когда Ollama медленная.",
                ),
            )
            if use_mock:
                st.caption(_label("⚡ Mock mode — agents run in <1 sec", "⚡ Mock режим — агенты работают <1 сек"))
            elif llm_provider == "ollama" and not llm_ready:
                st.warning(
                    _label(
                        "⚠️ Ollama is not running — enable Mock mode above or start Ollama.",
                        "⚠️ Ollama не запущена — включи Mock выше или запусти Ollama.",
                    )
                )
            else:
                st.caption(_label(f"LLM: {llm_provider} ✓ — may take 30–60 sec", f"LLM: {llm_provider} ✓ — может занять 30–60 сек"))
            generated = st.form_submit_button(
                _label("Generate Life Schedule", "Сгенерировать расписание"),
                use_container_width=True,
                disabled=(not use_mock and llm_provider == "ollama" and not llm_ready),
            )
            save_baseline = st.form_submit_button(_label("Save baseline schedule", "Сохранить baseline расписание"), use_container_width=True)

        if generated or save_baseline:
            st.session_state["life_schedule_inputs"] = {
                "wake_time": wake_time,
                "sleep_time": sleep_time,
                "work_start": work_start,
                "work_end": work_end,
                "commute_minutes": int(commute_minutes),
                "breakfast_minutes": int(breakfast_minutes),
                "lunch_minutes": int(lunch_minutes),
                "dinner_minutes": int(dinner_minutes),
                "rest_minutes": int(rest_minutes),
            }
            st.session_state["life_schedule_generated"] = True
            profile_input = latest_profile_payload or {
                "display_name": "Demo User",
                "age": 21,
                "city": "Almaty",
                "timezone": "Asia/Almaty",
                "work_status": "student",
                "occupation": "student",
                "transport_mode": "commute",
                "preferences": {},
            }
            profile_input["preferences"] = {
                **profile_input.get("preferences", {}),
                "source": "streamlit_life_schedule",
                "rest_minutes": int(rest_minutes),
                "breakfast_minutes": int(breakfast_minutes),
                "lunch_minutes": int(lunch_minutes),
                "dinner_minutes": int(dinner_minutes),
            }
            dinner_start_minutes = _to_minutes(work_end) + int(commute_minutes)
            dinner_end_minutes = dinner_start_minutes + int(dinner_minutes)
            recovery_start_minutes = max(
                dinner_end_minutes,
                _to_minutes(sleep_time) - int(rest_minutes) - 30,
            )
            recovery_end_minutes = max(
                dinner_end_minutes,
                _to_minutes(sleep_time) - 30,
            )
            day_answers = {
                "user_id": user_id,
                "schedule_name": "Streamlit generated life schedule",
                "sleep_start": _time_value(sleep_time),
                "sleep_end": _time_value(wake_time),
                "work_start": _time_value(work_start),
                "work_end": _time_value(work_end),
                "commute_minutes_each_way": int(commute_minutes),
                "breakfast_start": _format_minutes(_to_minutes(wake_time) + 30),
                "breakfast_end": _format_minutes(
                    _to_minutes(wake_time) + 30 + int(breakfast_minutes)
                ),
                "recovery_start": _format_minutes(recovery_start_minutes),
                "recovery_end": _format_minutes(recovery_end_minutes),
                "custom_blocks": [
                    {
                        "title": "Morning routine",
                        "category": "routine",
                        "start_time": _time_value(wake_time),
                        "end_time": _format_minutes(_to_minutes(wake_time) + 30),
                        "is_fixed": True,
                        "energy_level": 3,
                        "location": "Home",
                    },
                    {
                        "title": "Dinner",
                        "category": "meal",
                        "start_time": _format_minutes(dinner_start_minutes),
                        "end_time": _format_minutes(dinner_end_minutes),
                        "is_fixed": True,
                        "energy_level": 2,
                        "location": "Home",
                    },
                ],
                "required_rest_buffer_minutes": int(rest_minutes),
                "overload_threshold_minutes": 600,
            }
            if use_mock:
                os.environ["LLM_PROVIDER"] = "mock"
                get_settings.cache_clear()
                active_provider = "mock"
            else:
                active_provider = llm_provider
            init_db()
            db = SessionLocal()
            spinner_msg = _label(
                f"Running agents ({active_provider})… {'instant' if use_mock else 'may take 30–60 sec'}",
                f"Запуск агентов ({active_provider})… {'мгновенно' if use_mock else 'может занять 30–60 сек'}",
            )
            try:
                with st.spinner(spinner_msg):
                    result = run_phase2_life_schedule_flow(
                        profile_input=profile_input,
                        day_answers=day_answers,
                        db=db,
                    )
                st.session_state["life_schedule_saved_result"] = result
                st.session_state["latest_agent_trace_result"] = result
                st.success(
                    _label(
                        f"Schedule saved — profile #{result['profile_id']}, schedule #{result['schedule_id']}.",
                        f"Расписание сохранено — профиль #{result['profile_id']}, расписание #{result['schedule_id']}.",
                    )
                )
            except Exception as exc:
                st.session_state["life_schedule_saved_result"] = None
                st.error(
                    _label(
                        f"Could not generate schedule: {exc}. If using Ollama, make sure it is running.",
                        f"Не удалось сгенерировать расписание: {exc}. Если используешь Ollama — убедись что она запущена.",
                    )
                )
            finally:
                db.close()

    inputs = st.session_state["life_schedule_inputs"]
    blocks = _build_schedule(**inputs)
    wake = _to_minutes(inputs["wake_time"])
    sleep = _to_minutes(inputs["sleep_time"])
    windows = _free_windows(blocks, wake, sleep)
    visible_blocks = sorted(blocks + windows, key=lambda item: int(item["start"]))

    awake_minutes = _duration(wake, sleep)
    sleep_minutes = DAY_MINUTES - awake_minutes
    work_minutes = _duration(_to_minutes(inputs["work_start"]), _to_minutes(inputs["work_end"]))
    commute_total = inputs["commute_minutes"] * 2
    meals_total = inputs["breakfast_minutes"] + inputs["lunch_minutes"] + inputs["dinner_minutes"]
    free_total = sum(_duration(int(window["start"]), int(window["end"])) for window in windows)
    fixed_total = work_minutes + commute_total + meals_total + inputs["rest_minutes"]
    profile_session_length = int((profile_prefs or {}).get("session_length", 35) or 35)
    analysis = _schedule_analysis(
        awake_minutes=awake_minutes,
        sleep_minutes=sleep_minutes,
        fixed_minutes=fixed_total,
        free_minutes=free_total,
        windows=windows,
        session_length=profile_session_length,
    )
    load_ratio = float(analysis["load_ratio"])

    warnings = []
    if sleep_minutes < 7 * 60:
        warnings.append(_label("Sleep is under 7 hours. The plan may be too aggressive for recovery.", "Сон менее 7 часов. Может быть слишком напряжённый план для восстановления."))
    if free_total < 90:
        warnings.append(_label("Free capacity is under 90 minutes. Avoid adding deep work blocks today.", "Свободного времени менее 90 минут. Избегай добавления тяжёлых задач."))
    if load_ratio > 0.82:
        warnings.append(_label("More than 82% of awake time is already allocated.", "Более 82% времени бодрствования уже занято."))
    if _to_minutes(inputs["work_end"]) <= _to_minutes(inputs["work_start"]):
        warnings.append(_label("Work end should be after work start for a standard daytime schedule.", "Конец работы должен быть позже начала."))
    overload_level = str(analysis["overload_risk"])
    best_window = analysis["best_window"]

    with snap_col:
        st.subheader(_label("Capacity snapshot", "Capacity snapshot"))
        profile_prefs = profile_prefs or {}
        if current_user_id():
            db = SessionLocal()
            try:
                latest_schedule = load_latest_life_schedule(db, current_user_id())
            finally:
                db.close()
            if latest_schedule:
                st.caption(f"Schedule #{latest_schedule.id}")
        c1, c2, c3 = st.columns(3)
        with c1:
            metric_card(_label("Awake", "Бодрств."), _hours(awake_minutes), _label("outside sleep", "вне сна"))
        with c2:
            metric_card(_label("Sleep", "Сон"), _hours(sleep_minutes), _label("recovery", "восст."))
        with c3:
            metric_card(_label("Free", "Свободно"), _hours(free_total), f"{len(windows)} {_label('slots', 'окна')}")
        c4, c5, c6 = st.columns(3)
        with c4:
            metric_card(_label("Load", "Загрузка"), f"{load_ratio:.0%}", _label("fixed blocks", "фикс. блоки"))
        with c5:
            metric_card(_label("Capacity", "Ёмкость"), _hours(int(analysis["usable_capacity_minutes"])), str(analysis["capacity_band"]))
        with c6:
            metric_card(_label("Tasks", "Задачи"), str(analysis["heavy_blocks"]), f"{analysis['recommended_focus_minutes']} min")

        risk_color = {"High": "#e05d5d", "Medium": "#c77803", "Low": "#35b779"}[overload_level]
        risk_label = _label(overload_level, {"High": "Высокий", "Medium": "Средний", "Low": "Низкий"}[overload_level])
        _render_html(
            f"""
            <div class="vm-soft-panel" style="padding:0.7rem 1rem;">
                <div class="vm-card-title">{_label("Overload risk", "Риск перегруза")}</div>
                <div style="display:flex;align-items:center;gap:0.6rem;margin:0.3rem 0;">
                    <span style="font-size:1.2rem;font-weight:800;color:{risk_color};">{risk_label}</span>
                    <span class="vm-card-note" style="margin:0;">{load_ratio:.0%} {_label("allocated", "занято")}</span>
                </div>
                <div class="vm-card-note">{_label(str(analysis["recommendation"]), str(analysis["recommendation"]))}</div>
            </div>
            """
        )

        if best_window:
            bw_start = int(best_window["start"])
            bw_end = int(best_window["end"])
            _render_html(
                f"""
                <div class="vm-soft-panel" style="padding:0.7rem 1rem;">
                    <div class="vm-card-title">{_label("Best window", "Лучшее окно")}</div>
                    <div class="vm-card-value" style="font-size:1.1rem;">{_format_minutes(bw_start)}–{_format_minutes(bw_end)}</div>
                    <div class="vm-card-note">{analysis["recommended_focus_minutes"]} min · {_label("light focus or review", "лёгкий фокус или ревью")}</div>
                </div>
                """
            )

        with st.expander(_label("Week & month forecast", "Прогноз на неделю / месяц"), expanded=False):
            _render_html(
                f"""
                <div class="vm-data-row"><span>{_label("Week", "Неделя")}</span><span class="vm-check">{_hours(int(analysis["weekly_capacity_minutes"]))}</span></div>
                <div class="vm-data-row"><span>{_label("Month", "Месяц")}</span><span class="vm-check">{_hours(int(analysis["monthly_capacity_minutes"]))}</span></div>
                """
            )

        saved_result = st.session_state.get("life_schedule_saved_result")
        if saved_result:
            saved_capacity = saved_result["capacity"]
            with st.expander(_label("Orchestrator output", "Оркестратор"), expanded=False):
                sc1, sc2 = st.columns(2)
                with sc1:
                    metric_card(_label("Daily", "День"), _hours(saved_capacity["daily_capacity_minutes"]), "")
                with sc2:
                    metric_card(_label("Weekly", "Неделя"), _hours(saved_capacity["weekly_capacity_minutes"]), "")

        if profile_prefs:
            with st.expander(_label("Profile constraints", "Ограничения профиля"), expanded=False):
                _render_html(
                    f"""
                    <div class="vm-data-row"><span>{_label("Session", "Сессия")}</span><span class="vm-check">{profile_prefs.get("session_length", 35)} min</span></div>
                    <div class="vm-data-row"><span>{_label("Recovery", "Восст.")}</span><span class="vm-check">{profile_prefs.get("recovery_need", "Medium")}</span></div>
                    <div class="vm-data-row"><span>{_label("Focus", "Фокус")}</span><span class="vm-check">{profile_prefs.get("energy_pattern", "Morning")}</span></div>
                    """
                )

        if warnings:
            for w in warnings:
                st.warning(w, icon="⚠️")

        st.page_link("pages/3_goal_planning.py", label=_label("→ Use for goals", "→ Использовать для целей"), use_container_width=True)
        st.page_link("pages/9_daily_check_in.py", label=_label("→ Adapt with check-in", "→ Адаптировать через чек-ин"), use_container_width=True)

    with vis_col:
        st.subheader(_label("Visual day blocks", "Визуальные блоки дня"))
        _render_legend()
        _render_timeline(visible_blocks)
        st.subheader(_label("Free windows for goals", "Свободные окна для целей"))
        _render_goal_windows(windows)
        with st.expander(_label("Raw schedule", "Сырое расписание"), expanded=False):
            minimal_rows = [
                f"{_format_minutes(int(block['start']))}-{_format_minutes(int(block['end']))} {block['title']}"
                for block in visible_blocks
            ]
            st.code("\n".join(minimal_rows), language="text")
