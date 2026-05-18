from __future__ import annotations

from datetime import time

import streamlit as st

from app.db.repository import load_latest_life_schedule, load_latest_profile
from app.db.session import SessionLocal, init_db
from app.orchestrator.graph import run_phase2_life_schedule_flow
from app.ui.auth import current_user_id
from app.ui.theme import app_language, metric_card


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
        return "under 1 hour"
    if minutes <= 120:
        return "about 1-2 hours"
    return f"about {_hours(minutes)}"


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
        "The day is heavily loaded. Real planning capacity is about 1-2 hours. "
        "Do not add more than one demanding task; use one short focus block and protect recovery."
        if overload_risk == "High"
        else "Use available windows carefully and keep at least one recovery buffer."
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

    entry, summary = st.columns([1.25, 1])

    with entry:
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
            st.subheader("Build the day")
            wake_col, sleep_col = st.columns(2)
            with wake_col:
                wake_time = st.time_input("Wake time", value=st.session_state["life_schedule_inputs"]["wake_time"])
            with sleep_col:
                sleep_time = st.time_input("Sleep time", value=st.session_state["life_schedule_inputs"]["sleep_time"])

            work_col1, work_col2 = st.columns(2)
            with work_col1:
                work_start = st.time_input("Work start", value=st.session_state["life_schedule_inputs"]["work_start"])
            with work_col2:
                work_end = st.time_input("Work end", value=st.session_state["life_schedule_inputs"]["work_end"])

            commute_minutes = st.number_input(
                "Commute each way, minutes",
                min_value=0,
                max_value=180,
                value=st.session_state["life_schedule_inputs"]["commute_minutes"],
                step=5,
            )

            meal_col1, meal_col2, meal_col3 = st.columns(3)
            with meal_col1:
                breakfast_minutes = st.number_input("Breakfast", 0, 120, st.session_state["life_schedule_inputs"]["breakfast_minutes"], 5)
            with meal_col2:
                lunch_minutes = st.number_input("Lunch", 0, 120, st.session_state["life_schedule_inputs"]["lunch_minutes"], 5)
            with meal_col3:
                dinner_minutes = st.number_input("Dinner", 0, 150, st.session_state["life_schedule_inputs"]["dinner_minutes"], 5)

            rest_minutes = st.number_input(
                "Rest, minutes",
                min_value=0,
                max_value=240,
                value=st.session_state["life_schedule_inputs"]["rest_minutes"],
                step=5,
            )
            generated = st.form_submit_button("Generate Life Schedule", use_container_width=True)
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
            init_db()
            db = SessionLocal()
            try:
                st.session_state["life_schedule_saved_result"] = run_phase2_life_schedule_flow(
                    profile_input=profile_input,
                    day_answers=day_answers,
                    db=db,
                )
                st.session_state["latest_agent_trace_result"] = st.session_state["life_schedule_saved_result"]
                st.success(
                    "Life schedule generated and saved. Capacity, free windows, and traces are ready for planning "
                    f"(profile #{st.session_state['life_schedule_saved_result']['profile_id']}, "
                    f"schedule #{st.session_state['life_schedule_saved_result']['schedule_id']})."
                )
            except Exception as exc:
                st.session_state["life_schedule_saved_result"] = None
                st.error(f"Could not save life schedule: {exc}")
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
        warnings.append("Sleep is under 7 hours. The plan may be too aggressive for recovery.")
    if free_total < 90:
        warnings.append("Free capacity is under 90 minutes. Avoid adding deep work blocks today.")
    if load_ratio > 0.82:
        warnings.append("More than 82% of awake time is already allocated.")
    if _to_minutes(inputs["work_end"]) <= _to_minutes(inputs["work_start"]):
        warnings.append("Work end should be after work start for a standard daytime schedule.")
    overload_level = str(analysis["overload_risk"])
    best_window = analysis["best_window"]

    with summary:
        st.subheader("Capacity snapshot")
        profile_prefs = profile_prefs or {}
        if current_user_id():
            db = SessionLocal()
            try:
                latest_schedule = load_latest_life_schedule(db, current_user_id())
            finally:
                db.close()
            if latest_schedule:
                st.caption(f"Loaded latest schedule #{latest_schedule.id} from DB for user_id={current_user_id()}.")
        cap1, cap2 = st.columns(2)
        with cap1:
            metric_card("Awake time", _hours(awake_minutes), "Time available outside sleep")
        with cap2:
            metric_card("Sleep", _hours(sleep_minutes), "Recovery block")
        cap3, cap4 = st.columns(2)
        with cap3:
            metric_card("Free windows", _hours(free_total), f"{len(windows)} usable opening(s)")
        with cap4:
            metric_card("Fixed load", f"{load_ratio:.0%}", "Work, commute, meals, recovery")
        cap5, cap6 = st.columns(2)
        with cap5:
            metric_card(
                "Planning capacity",
                _hours(int(analysis["usable_capacity_minutes"])),
                str(analysis["capacity_band"]),
            )
        with cap6:
            metric_card(
                "Heavy tasks today",
                str(analysis["heavy_blocks"]),
                f"{analysis['recommended_focus_minutes']} min focus + recovery",
            )
        st.caption(
            _label(
                "This is a high-load day. Planning should be conservative." if overload_level == "High" else "This day has usable planning capacity.",
                "Это день с высокой загрузкой. Планирование должно быть осторожным." if overload_level == "High" else "В этом дне есть usable capacity для планирования.",
            )
        )

        saved_result = st.session_state.get("life_schedule_saved_result")
        if saved_result:
            saved_capacity = saved_result["capacity"]
            cap5, cap6 = st.columns(2)
            with cap5:
                metric_card(
                    "Daily capacity",
                    _hours(saved_capacity["daily_capacity_minutes"]),
                    "From orchestrator output",
                )
            with cap6:
                metric_card(
                    "Weekly capacity",
                    _hours(saved_capacity["weekly_capacity_minutes"]),
                    "weekday * 5 + weekend * 2",
                )
            st.caption(
                f"SQLite saved profile_id={saved_result['profile_id']} "
                f"schedule_id={saved_result['schedule_id']}"
            )

        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_label("Overload risk", "Риск перегруза")}</div>
                <div class="vm-card-value" style="font-size:1.35rem;">{_label(overload_level, {"High": "Высокий", "Medium": "Средний", "Low": "Низкий"}[overload_level])}</div>
                <div class="vm-card-note">{load_ratio:.0%} {_label("of awake time is already allocated.", "времени бодрствования уже занято.")}</div>
                <div class="vm-card-note">{_label("Recommendation: do not add more than one demanding task today.", "Рекомендация: не добавляй больше одной сложной задачи сегодня.")}</div>
                <div class="vm-card-note">{_label(str(analysis["recommendation"]), str(analysis["recommendation"]))}</div>
            </div>
            """
        )

        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_label("Week and month forecast", "Week and month forecast")}</div>
                <div class="vm-data-row"><span>{_label("Weekday approximation", "Weekday approximation")}</span><span class="vm-check">{_hours(int(analysis["weekly_capacity_minutes"]))}</span></div>
                <div class="vm-data-row"><span>{_label("Monthly forecast", "Monthly forecast")}</span><span class="vm-check">{_hours(int(analysis["monthly_capacity_minutes"]))}</span></div>
                <div class="vm-card-note">{_label("Forecast is conservative: it limits high-load days to one demanding block and keeps recovery time protected.", "Forecast is conservative: it limits high-load days to one demanding block and keeps recovery time protected.")}</div>
            </div>
            """
        )

        if best_window:
            start = int(best_window["start"])
            end = int(best_window["end"])
            _render_html(
                f"""
                <div class="vm-soft-panel">
                    <div class="vm-card-title">{_label("Best planning window", "Лучшее окно для цели")}</div>
                    <div class="vm-card-value" style="font-size:1.25rem;">{_format_minutes(start)}-{_format_minutes(end)}</div>
                    <div class="vm-card-note">{_label(f"Use only {analysis['recommended_focus_minutes']} minutes here for one focused task, then recovery.", f"Use only {analysis['recommended_focus_minutes']} minutes here for one focused task, then recovery.")}</div>
                    <div class="vm-card-note">{_label("Best for: light learning, review, small project task", "Подходит для: легкого обучения, обзора, небольшой проектной задачи")}</div>
                    <div class="vm-card-note">{_label("Energy fit: Medium", "Энергетическая совместимость: средняя")}</div>
                </div>
                """
            )

        _render_html(
            f"""
            <div class="vm-soft-panel">
                <div class="vm-card-title">{_label("Agent recommendation", "Рекомендация агента")}</div>
                <div class="vm-card-note">{_label("Use one short focus block only; do not turn every free window into deep work.", "Use one short focus block only; do not turn every free window into deep work.")}</div>
                <div class="vm-card-note">{_label("Keep the remaining free time for recovery, reflection, or tomorrow prep.", "Keep the remaining free time for recovery, reflection, or tomorrow prep.")}</div>
                <div class="vm-card-note">{_label("Use the longest free window for one focused but light goal.", "Используй самое длинное свободное окно для одной легкой фокус-задачи.")}</div>
                <div class="vm-card-note">{_label("Keep the last short window for reflection or tomorrow prep.", "Короткое позднее окно лучше оставить для обзора дня или подготовки завтра.")}</div>
                <div class="vm-card-note">{_label("Avoid heavy deep work after 21:00.", "Не ставь тяжелую deep work задачу после 21:00.")}</div>
            </div>
            """
        )

        if profile_prefs:
            _render_html(
                f"""
                <div class="vm-soft-panel">
                    <div class="vm-card-title">{_label("Profile constraints applied", "Ограничения профиля учтены")}</div>
                    <div class="vm-data-row"><span>{_label("Preferred session length", "Длина сессии")}</span><span class="vm-check">{profile_prefs.get("session_length", 35)} min</span></div>
                    <div class="vm-data-row"><span>{_label("Recovery need", "Нужна пауза")}</span><span class="vm-check">{profile_prefs.get("recovery_need", "Medium")}</span></div>
                    <div class="vm-data-row"><span>{_label("Best focus window", "Лучшее окно фокуса")}</span><span class="vm-check">{profile_prefs.get("energy_pattern", "Morning focus")}</span></div>
                    <div class="vm-data-row"><span>{_label("Planning style", "Стиль планирования")}</span><span class="vm-check">{", ".join(profile_prefs.get("planning_preferences", ["Short sessions"]))}</span></div>
                </div>
                """
            )

        st.page_link("pages/3_goal_planning.py", label=_label("Use windows for goals", "Использовать окна для целей"), use_container_width=True)
        st.page_link("pages/9_daily_check_in.py", label=_label("Adapt with check-in", "Адаптировать через чек-ин"), use_container_width=True)

    st.subheader("Visual day blocks")
    _render_legend()
    _render_timeline(visible_blocks)

    st.subheader("Free windows for goals")
    _render_goal_windows(windows)

    with st.expander("Developer view: raw schedule", expanded=False):
        minimal_rows = [
            f"{_format_minutes(int(block['start']))}-{_format_minutes(int(block['end']))} {block['title']}"
            for block in visible_blocks
        ]
        st.code("\n".join(minimal_rows), language="text")
