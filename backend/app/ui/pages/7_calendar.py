from __future__ import annotations

import calendar
import html
import importlib
import json
from datetime import date, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

import streamlit as st

from app.api import routes_calendar as calendar_routes
from app.db.repository import load_latest_life_schedule, load_latest_plan
from app.db.session import SessionLocal, init_db
from app.mcp.calendar_client import export_planned_blocks_ics, move_tasks_to_free_slots, suggest_free_slots
from app.schemas.life_schedule import LifeSchedule
from app.ui.auth import current_user_id
from app.ui.theme import app_language, apply_theme, metric_card, page_header


calendar_routes = importlib.reload(calendar_routes)


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


def _render_html(markup: str) -> None:
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def _backend_get(path: str) -> tuple[dict | None, str | None]:
    try:
        with urlopen(f"http://localhost:8000{path}", timeout=4) as response:
            return json.loads(response.read().decode("utf-8")), None
    except (HTTPError, URLError, TimeoutError, ConnectionError) as exc:
        return None, str(exc)


def _connect() -> dict:
    payload, _ = _backend_get("/calendar/connect")
    return payload or calendar_routes.connect_calendar()


def _status() -> dict:
    payload, _ = _backend_get("/calendar/status")
    return payload or calendar_routes.calendar_status()


def _freebusy(target_date: date) -> dict:
    payload, error = _backend_get(f"/calendar/freebusy?target_date={target_date.isoformat()}")
    if payload:
        return payload
    try:
        return calendar_routes.freebusy(target_date=target_date)
    except Exception as exc:
        return {
            "connected": False,
            "date": target_date.isoformat(),
            "busy_slots": [],
            "available_slots": [],
            "suggestions": [],
            "source": "no_token",
            "warning": str(error or exc),
        }


def _events(target_date: date, days: int) -> dict:
    query = urlencode({"target_date": target_date.isoformat(), "days": days})
    payload, _backend_error = _backend_get(f"/calendar/events?{query}")
    if payload:
        return payload
    return {
        "connected": False,
        "start_date": target_date.isoformat(),
        "days": days,
        "events": calendar_routes._mock_events_for_range(target_date, days),
        "holidays": calendar_routes._holiday_events_for_range(target_date, days),
        "source": "production_calendar_fallback",
        "warning": _backend_error,
    }


def _user_schedule() -> LifeSchedule | None:
    user_id = current_user_id() or "streamlit-demo-user"
    init_db()
    db = SessionLocal()
    try:
        record = load_latest_life_schedule(db, user_id)
        if record is None:
            return None
        blocks = record.blocks_json or {}
        metrics = record.metrics_json or {}
        return LifeSchedule.model_validate(
            {
                "user_id": record.user_id,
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
    finally:
        db.close()


def _latest_goal_tasks() -> list[str]:
    user_id = current_user_id() or "streamlit-demo-user"
    init_db()
    db = SessionLocal()
    try:
        record = load_latest_plan(db, user_id)
    finally:
        db.close()
    if record is None:
        return ["Goal focus block"]
    payload = record.payload if isinstance(record.payload, dict) else {}
    backend_result = payload.get("backend_result") if isinstance(payload.get("backend_result"), dict) else {}
    planning = backend_result.get("planning", {}) if isinstance(backend_result, dict) else {}
    daily = planning.get("daily_plan", {}) if isinstance(planning, dict) else {}
    tasks: list[str] = []
    if isinstance(daily, dict):
        for key in ("minimum", "normal"):
            tasks.extend(str(item) for item in daily.get(key, []) if item)
    return tasks[:3] or [str(payload.get("goal") or record.title or "Goal focus block")]


def _freebusy_with_user_schedule(target_date: date) -> dict:
    payload = _freebusy(target_date)
    schedule = _user_schedule()
    if schedule is None:
        return payload
    availability = suggest_free_slots(schedule, payload.get("busy_slots", []))
    return {
        **payload,
        "busy_slots": availability["busy_slots"],
        "blocked_slots": availability.get("blocked_slots", []),
        "available_slots": availability["available_slots"],
        "source_schedule": "user_life_schedule",
    }


def _parse_event_date(value: str) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).date() if "T" in value else date.fromisoformat(value)
    except ValueError:
        return None


def _event_time(value: str) -> str:
    if not value:
        return ""
    if "T" not in value:
        return _t("all day", "весь день")
    try:
        return datetime.fromisoformat(value).strftime("%H:%M")
    except ValueError:
        return value[-5:]


def _event_label(kind: str) -> str:
    return _t("holiday", "праздник") if kind == "holiday" else _t("event", "событие")


def _event_title(title: str) -> str:
    if app_language() != "RU":
        return title
    return {
        "Work block": "Рабочий блок",
        "Project meeting": "Проектная встреча",
        "Study block": "Учебный блок",
        "Weekly review": "Еженедельный обзор",
        "Untitled": "Без названия",
    }.get(title, title)


def _event_bucket(payload: dict) -> dict[date, list[dict]]:
    buckets: dict[date, list[dict]] = {}
    for item in [*payload.get("holidays", []), *payload.get("events", [])]:
        item_date = _parse_event_date(str(item.get("start", "")))
        if item_date:
            buckets.setdefault(item_date, []).append(item)
    return buckets


def _view_range(anchor: date, view: str) -> tuple[date, int]:
    if view == "1 day":
        return anchor, 1
    if view == "5 days":
        return anchor, 5
    if view == "week":
        return anchor - timedelta(days=anchor.weekday()), 7
    if view == "month":
        return anchor.replace(day=1), calendar.monthrange(anchor.year, anchor.month)[1]
    return date(anchor.year, 1, 1), 366 if calendar.isleap(anchor.year) else 365


def _render_day_grid(payload: dict, start_date: date, days: int, view: str) -> None:
    buckets = _event_bucket(payload)
    columns = 1 if view == "1 day" else 5 if view == "5 days" else 7
    min_col = "0" if view in {"week", "month"} else "7.5rem" if view == "year" else "8.5rem"
    min_height = "30rem" if view == "1 day" else "10.5rem" if view in {"month", "year"} else "18rem"
    day_cards = []
    for offset in range(days):
        current = start_date + timedelta(days=offset)
        items = buckets.get(current, [])
        weekday = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"][current.weekday()] if app_language() == "RU" else current.strftime("%a")
        classes = "vm-calendar-day"
        if current.weekday() >= 5:
            classes += " vm-calendar-weekend"
        if any(item.get("kind") == "holiday" for item in items):
            classes += " vm-calendar-holiday"
        if current == date.today():
            classes += " vm-calendar-today"
        if items:
            event_html = "".join(_event_html(item, compact=view in {"month", "year"}) for item in items[:4])
            if len(items) > 4:
                event_html += f'<div class="vm-calendar-more">+{len(items) - 4}</div>'
        else:
            event_html = f'<div class="vm-calendar-empty">{html.escape(_t("free", "свободно"))}</div>'
        day_cards.append(
            f"""
            <div class="{classes}">
                <div class="vm-calendar-date">
                    <span>{weekday}</span>
                    <strong>{current:%d.%m}</strong>
                </div>
                <div class="vm-calendar-events">{event_html}</div>
            </div>
            """
        )
    _render_html(
        f"""
        <style>
        .vm-calendar-grid {{
            display: grid;
            grid-template-columns: repeat({columns}, minmax({min_col}, 1fr));
            gap: 0.55rem;
            overflow-x: auto;
            padding-bottom: 0.45rem;
        }}
        .vm-calendar-day {{
            min-height: {min_height};
            background: #ffffff;
            border: 1px solid rgba(207,217,229,0.92);
            border-radius: 12px;
            padding: 0.72rem;
            box-shadow: 0 12px 34px rgba(21,32,43,0.06);
        }}
        .vm-calendar-weekend {{ background: #f2f6fb; }}
        .vm-calendar-holiday {{ outline: 2px solid rgba(224,93,93,0.34); background: #fff1f1; }}
        .vm-calendar-today {{ border-color: rgba(37,99,235,0.72); box-shadow: 0 14px 40px rgba(37,99,235,0.12); }}
        .vm-calendar-date {{
            display:flex; justify-content:space-between; align-items:center;
            color:#637083; font-size:0.82rem; margin-bottom:0.55rem;
        }}
        .vm-calendar-date strong {{ color:#15202b; font-size:1rem; }}
        .vm-calendar-item {{
            border-radius: 8px;
            padding: 0.42rem 0.48rem;
            margin-bottom: 0.38rem;
            background: #eef5ff;
            border-left: 4px solid #2563eb;
            color: #15202b;
        }}
        .vm-calendar-item-holiday {{ background:#fff1f1; border-left-color:#e05d5d; }}
        .vm-calendar-time {{ font-size:0.73rem; color:#637083; font-weight:800; }}
        .vm-calendar-title {{ font-size:0.84rem; font-weight:800; line-height:1.2; margin-top:0.1rem; }}
        .vm-calendar-source {{ font-size:0.72rem; color:#637083; margin-top:0.1rem; }}
        .vm-calendar-empty {{ color:#8a96a6; font-size:0.82rem; padding-top:0.35rem; }}
        .vm-calendar-more {{ color:#637083; font-size:0.78rem; font-weight:800; }}
        </style>
        <div class="vm-calendar-grid">{''.join(day_cards)}</div>
        """
    )


def _event_html(item: dict, compact: bool) -> str:
    kind = str(item.get("kind", "event"))
    time_text = _event_time(str(item.get("start", "")))
    source = str(item.get("source", "unknown"))
    source_html = "" if compact else f'<div class="vm-calendar-source">{html.escape(_event_label(kind))} · {html.escape(source)}</div>'
    return (
        f'<div class="vm-calendar-item {"vm-calendar-item-holiday" if kind == "holiday" else ""}">'
        f'<div class="vm-calendar-time">{html.escape(time_text)}</div>'
        f'<div class="vm-calendar-title">{html.escape(_event_title(str(item.get("title", "Untitled"))))}</div>'
        f"{source_html}</div>"
    )


st.set_page_config(page_title="ViceMe Calendar", page_icon="VM", layout="wide")
apply_theme()
page_header(
    _t("Time context", "Контекст времени"),
    _t("Calendar", "Календарь"),
    _t(
        "Real Google events, busy/free windows, and Kazakhstan holidays in one planning view.",
        "Реальные события Google, busy/free окна и праздники Казахстана в одном planning-view.",
    ),
)

status_payload = _status()
target_date = st.session_state.get("calendar_target_date", date.today())
view_label = st.session_state.get("calendar_view", "week")
start_date, days = _view_range(target_date, view_label)

if status_payload.get("token_saved") and "calendar_events" not in st.session_state:
    st.session_state["calendar_events"] = _events(start_date, days)

calendar_col, connection_col = st.columns([1.6, 0.65])

with calendar_col:
    control_date, control_view, control_refresh = st.columns([0.34, 0.38, 0.28])
    with control_date:
        target_date = st.date_input(_t("Date", "Дата"), value=target_date)
        st.session_state["calendar_target_date"] = target_date
    with control_view:
        view_options = [
            ("1 day", _t("1 day", "1 день")),
            ("5 days", _t("5 days", "5 дней")),
            ("week", _t("Week", "Неделя")),
            ("month", _t("Month", "Месяц")),
            ("year", _t("Year", "Год")),
        ]
        view_values = [value for value, _ in view_options]
        view_labels = {value: label for value, label in view_options}
        selected_view = st.radio(
            _t("Scale", "Масштаб"),
            options=view_values,
            index=view_values.index(view_label) if view_label in view_values else 2,
            horizontal=True,
            format_func=lambda value: view_labels[value],
        )
        view_label = selected_view
        st.session_state["calendar_view"] = view_label
    with control_refresh:
        st.write("")
        if st.button(_t("Refresh", "Обновить"), use_container_width=True):
            start_date, days = _view_range(target_date, view_label)
            st.session_state["calendar_events"] = _events(start_date, days)
            st.session_state["calendar_freebusy"] = _freebusy(target_date)
            st.session_state["calendar_events_range_key"] = f"{start_date.isoformat()}:{days}"
            st.session_state["calendar_freebusy_date_key"] = target_date.isoformat()

    start_date, days = _view_range(target_date, view_label)
    range_key = f"{start_date.isoformat()}:{days}"
    if status_payload.get("token_saved") and st.session_state.get("calendar_events_range_key") != range_key:
        st.session_state["calendar_events"] = _events(start_date, days)
        st.session_state["calendar_events_range_key"] = range_key
    events_payload = st.session_state.get("calendar_events") or {
        "start_date": start_date.isoformat(),
        "days": days,
        "events": [],
        "holidays": [],
        "source": "no_data",
    }

    st.subheader(_t("Production calendar", "Производственный календарь"))
    if events_payload.get("source") == "google_calendar_events":
        st.success(_t("Source: real Google Calendar + holiday calendar.", "Источник: реальный Google Calendar + календарь праздников."))
    elif events_payload.get("source") in {"mock_calendar_fallback", "production_calendar_fallback"}:
        st.warning(_t(
            "Google event details are unavailable; showing Google free/busy, demo events, and Kazakhstan holidays.",
            "Детали событий Google недоступны; показаны Google busy/free, демо-события и праздники Казахстана.",
        ))
    else:
        st.info(_t("Connect Google Calendar and refresh to load events.", "Подключите Google Calendar и обновите, чтобы загрузить события."))
    if events_payload.get("warning"):
        with st.expander(_t("Developer details: event loading", "Developer details: загрузка событий"), expanded=False):
            st.caption(events_payload["warning"])

    _render_day_grid(events_payload, start_date, days, view_label)

    freebusy_payload = st.session_state.get("calendar_freebusy")
    st.subheader(_t("Busy / free windows", "Занятые и свободные окна"))
    if freebusy_payload:
        if freebusy_payload.get("source") == "google_freebusy":
            st.success(_t("Source: real Google freeBusy.", "Источник: реальный Google freeBusy."))
        else:
            st.warning(_t(f"Source: {freebusy_payload.get('source')}.", f"Источник: {freebusy_payload.get('source')}."))
        busy_col, free_col = st.columns(2)
        with busy_col:
            st.markdown(f"**{_t('Busy windows', 'Занятые окна')}**")
            for slot in freebusy_payload.get("busy_slots", []):
                _render_html(f'<div class="vm-event vm-event-work"><div class="vm-event-time">{html.escape(slot)}</div><div class="vm-event-title">{html.escape(_t("Busy", "Занято"))}</div></div>')
        with free_col:
            st.markdown(f"**{_t('Free windows', 'Свободные окна')}**")
            for slot in freebusy_payload.get("available_slots", []):
                _render_html(f'<div class="vm-event vm-event-free"><div class="vm-event-time">{html.escape(slot)}</div><div class="vm-event-title">{html.escape(_t("Use for goals", "Использовать для целей"))}</div></div>')
    else:
        st.info(_t("Refresh calendar to display busy/free windows.", "Обновите календарь, чтобы увидеть занятые и свободные окна."))

with connection_col:
    st.subheader(_t("Connection", "Подключение"))
    metric_card(_t("Connection", "Подключение"), _t("Connected", "Подключен") if status_payload.get("connected") else _t("Not connected", "Не подключен"), "Google Calendar")
    st.write("")
    metric_card(_t("Token", "Токен"), _t("Real token", "Реальный token") if status_payload.get("token_saved") and not status_payload.get("token_demo") else (_t("Demo token", "Demo token") if status_payload.get("token_demo") else _t("Not saved", "Не сохранен")), status_payload.get("token_path", ""))
    st.write("")
    metric_card(_t("Mode", "Режим"), status_payload.get("mode", "unknown"), "GOOGLE_CLIENT_ID / SECRET")

    if status_payload.get("token_demo") and status_payload.get("configured"):
        st.warning(_t("A demo token is saved. Remove it and reconnect with real OAuth.", "Сохранён demo token. Удалите его и подключитесь через реальный OAuth."))
        if st.button(_t("Remove demo token", "Удалить demo token"), use_container_width=True):
            calendar_routes.TOKEN_PATH.unlink(missing_ok=True)
            for key in ["calendar_callback", "calendar_freebusy", "calendar_events"]:
                st.session_state.pop(key, None)
            st.rerun()

    if status_payload.get("token_saved"):
        if st.button(_t("Disconnect Google Calendar", "Отключить Google Calendar"), use_container_width=True):
            calendar_routes.TOKEN_PATH.unlink(missing_ok=True)
            for key in ["calendar_callback", "calendar_freebusy", "calendar_events", "calendar_connect"]:
                st.session_state.pop(key, None)
            st.rerun()
    elif st.button(_t("Connect Google Calendar", "Подключить Google Calendar"), use_container_width=True):
        st.session_state["calendar_connect"] = _connect()
        st.rerun()

    connect_payload = st.session_state.get("calendar_connect")
    if connect_payload:
        st.link_button(_t("Open Google OAuth", "Открыть Google OAuth"), connect_payload["auth_url"], use_container_width=True)
        st.caption(_t("Copy only the `code` value from the localhost redirect URL.", "Скопируйте только значение `code` из localhost redirect URL."))
        callback_code = st.text_input(_t("OAuth code", "OAuth code"), placeholder="4/0AbUR2V...")
        if st.button(_t("Save real token", "Сохранить реальный token"), use_container_width=True):
            if not callback_code:
                st.error(_t("Paste the real Google callback code first.", "Сначала вставьте реальный Google callback code."))
            else:
                payload, error = _backend_get(f"/calendar/callback?{urlencode({'code': callback_code, 'state': connect_payload['state']})}")
                if payload:
                    st.session_state["calendar_callback"] = payload
                    st.session_state.pop("calendar_freebusy", None)
                    st.session_state.pop("calendar_events", None)
                    st.success(_t("Google token saved.", "Google token сохранён."))
                    st.rerun()
                else:
                    st.error(f"OAuth callback failed: {error}")

    if st.button(_t("Use free slots for goals", "Использовать свободные окна для целей"), use_container_width=True):
        st.session_state["calendar_context_for_planning"] = st.session_state.get("calendar_freebusy", {})
        st.success(_t("Availability sent to Goal Planning.", "Доступность отправлена в планирование целей."))

    st.caption(
        _t(
            "Holiday source: eGov.kz production calendar, last checked 2026-05-18.",
            "Источник праздников: производственный календарь eGov.kz, проверено 18.05.2026.",
        )
    )
    with st.expander(_t("Developer details", "Developer details"), expanded=False):
        st.json({"status": status_payload, "connect": st.session_state.get("calendar_connect", {})})
        st.json(st.session_state.get("calendar_freebusy", {}))
