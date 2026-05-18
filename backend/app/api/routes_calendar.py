from __future__ import annotations

import json
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.config import get_settings
from app.mcp.calendar_client import get_busy_slots, suggest_free_slots
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


router = APIRouter(prefix="/calendar", tags=["calendar"])

TOKEN_PATH = Path(__file__).resolve().parents[3] / "data" / "google_calendar_token.json"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_FREEBUSY_URL = "https://www.googleapis.com/calendar/v3/freeBusy"
GOOGLE_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events"


class CalendarConnectResponse(BaseModel):
    auth_url: str
    state: str
    provider: str = "google"
    token_saved: bool
    configured: bool


class CalendarCallbackResponse(BaseModel):
    connected: bool
    provider: str = "google"
    token_saved: bool
    token_path: str
    configured: bool


class CalendarFreeBusyResponse(BaseModel):
    connected: bool
    date: str
    busy_slots: list[str]
    available_slots: list[str]
    suggestions: list[str]
    source: str
    warning: str | None = None


class CalendarStatusResponse(BaseModel):
    connected: bool
    provider: str = "google"
    token_saved: bool
    token_demo: bool
    configured: bool
    mode: str
    token_path: str


class CalendarEventItem(BaseModel):
    title: str
    start: str
    end: str
    kind: str = "event"
    source: str = "google_calendar"


class CalendarEventsResponse(BaseModel):
    connected: bool
    start_date: str
    days: int
    events: list[CalendarEventItem]
    holidays: list[CalendarEventItem]
    source: str
    warning: str | None = None


@router.get("/connect", response_model=CalendarConnectResponse)
def connect_calendar() -> dict:
    settings = get_settings()
    state = f"viceme-{datetime.now(UTC):%Y%m%d%H%M%S}"
    params = {
        "client_id": settings.google_client_id or "missing-google-client-id",
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/calendar.readonly",
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return {
        "auth_url": f"{GOOGLE_AUTH_URL}?{urlencode(params)}",
        "state": state,
        "token_saved": _token_exists(),
        "configured": _google_configured(),
    }


@router.get("/status", response_model=CalendarStatusResponse)
def calendar_status() -> dict:
    token_saved = _token_exists()
    token_demo = _token_is_demo() if token_saved else False
    configured = _google_configured()
    if token_saved and not token_demo and configured:
        mode = "live_google"
    elif token_saved and token_demo:
        mode = "demo_token"
    elif configured:
        mode = "oauth_ready"
    else:
        mode = "demo_credentials"
    return {
        "connected": token_saved and not token_demo,
        "token_saved": token_saved,
        "token_demo": token_demo,
        "configured": configured,
        "mode": mode,
        "token_path": str(TOKEN_PATH),
    }


@router.get("/callback", response_model=CalendarCallbackResponse)
def calendar_callback(
    code: str | None = Query(default=None),
    state: str = Query(default="streamlit"),
    error: str | None = Query(default=None),
) -> dict:
    if isinstance(error, str) and error:
        raise HTTPException(status_code=400, detail=f"Google OAuth failed: {error}")
    if not isinstance(code, str) or not code:
        raise HTTPException(status_code=400, detail="Google OAuth callback is missing code.")

    if _google_configured():
        token_payload = _exchange_code_for_token(code)
        token_payload["provider"] = "google"
        token_payload["saved_at"] = datetime.now(UTC).isoformat()
        token_payload["state"] = state
    else:
        token_payload = {
            "provider": "google",
            "access_token": f"demo-access-token-{code[-8:]}",
            "refresh_token": f"demo-refresh-token-{state[-8:]}",
            "scope": "https://www.googleapis.com/auth/calendar.readonly",
            "token_type": "Bearer",
            "expires_in": 3600,
            "saved_at": datetime.now(UTC).isoformat(),
            "state": state,
            "demo": True,
        }
    _save_token(token_payload)
    return {
        "connected": True,
        "token_saved": True,
        "token_path": str(TOKEN_PATH),
        "configured": _google_configured(),
    }


@router.get("/freebusy", response_model=CalendarFreeBusyResponse)
def freebusy(target_date: date = Query(default_factory=date.today)) -> dict:
    if not _token_exists():
        raise HTTPException(status_code=401, detail="Google Calendar token is not saved. Complete OAuth first.")

    source = "google_freebusy"
    warning = None
    try:
        busy_slots = _query_google_freebusy(target_date)
    except HTTPException:
        raise
    except Exception as exc:
        # Keeps local demos usable when credentials are absent or the saved token is a demo token.
        busy_slots = get_busy_slots(target_date)["busy_slots"]
        source = "mock_calendar_fallback"
        warning = f"Google freeBusy was not available, fallback used: {exc}"

    availability = suggest_free_slots(_demo_life_schedule(), busy_slots)
    suggestions = _build_schedule_suggestions(availability["available_slots"])
    return {
        "connected": True,
        "date": target_date.isoformat(),
        "busy_slots": availability["busy_slots"],
        "available_slots": availability["available_slots"],
        "suggestions": suggestions,
        "source": source,
        "warning": warning,
    }


@router.get("/events", response_model=CalendarEventsResponse)
def calendar_events(target_date: date = Query(default_factory=date.today), days: int = Query(default=7, ge=1, le=31)) -> dict:
    if not _token_exists():
        raise HTTPException(status_code=401, detail="Google Calendar token is not saved. Complete OAuth first.")

    source = "google_calendar_events"
    warning = None
    try:
        settings = get_settings()
        holiday_calendar_id = getattr(
            settings,
            "google_holiday_calendar_id",
            "en.kazakhstani#holiday@group.v.calendar.google.com",
        )
        events_payload = _query_google_events(target_date, days, settings.google_calendar_id, kind="event")
        holidays_payload = _query_google_events(target_date, days, holiday_calendar_id, kind="holiday")
    except HTTPException:
        raise
    except Exception as exc:
        events_payload = _mock_events_for_range(target_date, days)
        holidays_payload = _holiday_events_for_range(target_date, days)
        source = "mock_calendar_fallback"
        warning = f"Google Calendar events were not available, fallback used: {exc}"

    return {
        "connected": source == "google_calendar_events",
        "start_date": target_date.isoformat(),
        "days": days,
        "events": events_payload,
        "holidays": holidays_payload,
        "source": source,
        "warning": warning,
    }


def _google_configured() -> bool:
    settings = get_settings()
    return bool(settings.google_client_id and settings.google_client_secret and settings.google_redirect_uri)


def _token_exists() -> bool:
    return TOKEN_PATH.exists()


def _token_is_demo() -> bool:
    if not TOKEN_PATH.exists():
        return False
    try:
        return bool(_load_token().get("demo"))
    except Exception:
        return False


def _load_token() -> dict:
    if not TOKEN_PATH.exists():
        raise HTTPException(status_code=401, detail="Google Calendar token is not saved.")
    return json.loads(TOKEN_PATH.read_text(encoding="utf-8"))


def _save_token(token_payload: dict) -> None:
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(json.dumps(token_payload, indent=2), encoding="utf-8")


def _exchange_code_for_token(code: str) -> dict:
    settings = get_settings()
    body = urlencode(
        {
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")
    request = Request(
        GOOGLE_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail=f"Google token exchange failed: {exc}") from exc


def _query_google_freebusy(target_date: date) -> list[str]:
    access_token = _get_valid_access_token()
    if not access_token:
        raise RuntimeError("No real Google access token is available.")

    settings = get_settings()
    start = datetime.combine(target_date, time(0, 0), tzinfo=UTC)
    end = start + timedelta(days=1)
    body = json.dumps(
        {
            "timeMin": start.isoformat().replace("+00:00", "Z"),
            "timeMax": end.isoformat().replace("+00:00", "Z"),
            "items": [{"id": settings.google_calendar_id}],
        }
    ).encode("utf-8")
    request = Request(
        GOOGLE_FREEBUSY_URL,
        data=body,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail=f"Google freeBusy.query failed: {exc}") from exc

    busy_periods = payload.get("calendars", {}).get(settings.google_calendar_id, {}).get("busy", [])
    return [_google_period_to_slot(period) for period in busy_periods]


def _query_google_events(target_date: date, days: int, calendar_id: str, kind: str) -> list[dict[str, str]]:
    access_token = _get_valid_access_token()
    if not access_token:
        raise RuntimeError("No real Google access token is available.")

    start = datetime.combine(target_date, time(0, 0), tzinfo=UTC)
    end = start + timedelta(days=days)
    params = urlencode(
        {
            "timeMin": start.isoformat().replace("+00:00", "Z"),
            "timeMax": end.isoformat().replace("+00:00", "Z"),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": "250",
        }
    )
    url = f"{GOOGLE_EVENTS_URL.format(calendar_id=quote(calendar_id, safe=''))}?{params}"
    request = Request(url, headers={"Authorization": f"Bearer {access_token}"}, method="GET")
    try:
        with urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail=f"Google events query failed: {exc}") from exc
    return [_google_event_to_item(item, kind=kind) for item in payload.get("items", [])]


def _google_event_to_item(item: dict, kind: str) -> dict[str, str]:
    start = item.get("start", {}).get("dateTime") or item.get("start", {}).get("date")
    end = item.get("end", {}).get("dateTime") or item.get("end", {}).get("date") or start
    return {
        "title": item.get("summary", "Untitled"),
        "start": _normalize_event_time(start),
        "end": _normalize_event_time(end),
        "kind": kind,
        "source": "google_calendar",
    }


def _normalize_event_time(value: str | None) -> str:
    if not value:
        return ""
    if "T" not in value:
        return value
    return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%dT%H:%M")


def _get_valid_access_token() -> str | None:
    token = _load_token()
    if token.get("demo"):
        return None
    if token.get("access_token") and not _token_expired(token):
        return token["access_token"]
    if token.get("refresh_token") and _google_configured():
        refreshed = _refresh_access_token(token["refresh_token"])
        updated = {
            **token,
            **refreshed,
            "refresh_token": refreshed.get("refresh_token") or token["refresh_token"],
            "saved_at": datetime.now(UTC).isoformat(),
        }
        _save_token(updated)
        return updated.get("access_token")
    return token.get("access_token")


def _token_expired(token: dict) -> bool:
    saved_at = token.get("saved_at")
    expires_in = int(token.get("expires_in", 0) or 0)
    if not saved_at or not expires_in:
        return False
    try:
        saved_at_dt = datetime.fromisoformat(saved_at.replace("Z", "+00:00"))
    except ValueError:
        return True
    if saved_at_dt.tzinfo is None:
        saved_at_dt = saved_at_dt.replace(tzinfo=UTC)
    return datetime.now(UTC) >= saved_at_dt + timedelta(seconds=max(expires_in - 60, 0))


def _refresh_access_token(refresh_token: str) -> dict:
    settings = get_settings()
    body = urlencode(
        {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
    ).encode("utf-8")
    request = Request(
        GOOGLE_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail=f"Google token refresh failed: {exc}") from exc


def _google_period_to_slot(period: dict) -> str:
    start = datetime.fromisoformat(period["start"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(period["end"].replace("Z", "+00:00"))
    return f"{start:%H:%M}-{end:%H:%M}"


def _build_schedule_suggestions(available_slots: list[str]) -> list[str]:
    if not available_slots:
        return ["No free window found. Reduce session length or move the goal to another day."]
    suggestions = []
    for slot in available_slots:
        start, end = slot.split("-", maxsplit=1)
        suggestions.append(f"Use {start}-{end} for a protected focus or recovery block.")
    return suggestions


def _mock_events_for_range(target_date: date, days: int) -> list[dict[str, str]]:
    seed_events = [
        ("Work block", 0, "09:00", "12:00"),
        ("Project meeting", 0, "14:00", "15:00"),
        ("Study block", 1, "10:00", "11:30"),
        ("Weekly review", 3, "16:00", "17:00"),
    ]
    events = []
    for title, offset, start_time, end_time in seed_events:
        if offset >= days:
            continue
        event_date = target_date + timedelta(days=offset)
        events.append(
            {
                "title": title,
                "start": f"{event_date.isoformat()}T{start_time}",
                "end": f"{event_date.isoformat()}T{end_time}",
                "kind": "event",
                "source": "mock_calendar",
            }
        )
    return events


def _holiday_events_for_range(target_date: date, days: int) -> list[dict[str, str]]:
    holidays = _kazakhstan_holidays(target_date.year)
    if target_date.year != (target_date + timedelta(days=days)).year:
        holidays = {**holidays, **_kazakhstan_holidays((target_date + timedelta(days=days)).year)}
    result = []
    for offset in range(days):
        current = target_date + timedelta(days=offset)
        title = holidays.get(current.strftime("%m-%d"))
        if not title:
            continue
        result.append(
            {
                "title": title,
                "start": current.isoformat(),
                "end": (current + timedelta(days=1)).isoformat(),
                "kind": "holiday",
                "source": "kazakhstan_holiday_fallback",
            }
        )
    return result


def _kazakhstan_holidays(year: int) -> dict[str, str]:
    # Official eGov production calendar includes statutory holidays and 2026 observed transfers.
    base = {
        "01-01": "Новый год",
        "01-02": "Новый год",
        "01-07": "Православное Рождество",
        "03-08": "Международный женский день",
        "03-21": "Наурыз мейрамы",
        "03-22": "Наурыз мейрамы",
        "03-23": "Наурыз мейрамы",
        "05-01": "Праздник единства народа Казахстана",
        "05-07": "День защитника Отечества",
        "05-09": "День Победы",
        "07-06": "День Столицы",
        "08-30": "День Конституции РК",
        "10-25": "День Республики",
        "12-16": "День Независимости",
    }
    if year == 2026:
        base.update(
            {
                "03-09": "Перенос выходного: Международный женский день",
                "03-24": "Перенос выходного: Наурыз",
                "03-25": "Перенос выходного: Наурыз",
                "05-11": "Перенос выходного: День Победы",
                "05-27": "Курбан айт",
                "10-26": "Перенос выходного: День Республики",
            }
        )
    if year == 2025:
        base.update(
            {
                "01-03": "Перенос выходного: Новый год",
                "03-10": "Перенос выходного: Международный женский день",
                "03-24": "Перенос выходного: Наурыз",
                "03-25": "Перенос выходного: Наурыз",
                "06-06": "Курбан айт",
                "07-07": "Перенос выходного: День Столицы",
                "09-01": "Перенос выходного: День Конституции РК",
                "10-27": "Перенос выходного: День Республики",
            }
        )
    return base


def _demo_life_schedule() -> LifeSchedule:
    return LifeSchedule(
        user_id="streamlit-demo-user",
        schedule_name="Calendar connected schedule",
        timezone="Asia/Almaty",
        weekday_blocks=[
            ScheduleBlock(title="Work", category="work", start_time=time(9, 0), end_time=time(18, 0), is_fixed=True),
            ScheduleBlock(title="Dinner", category="meal", start_time=time(19, 0), end_time=time(20, 0), is_fixed=True),
            ScheduleBlock(title="Rest", category="rest", start_time=time(21, 0), end_time=time(22, 0), is_fixed=True),
        ],
        flexible_windows=[
            ScheduleBlock(title="Morning free window", category="free", start_time=time(7, 30), end_time=time(8, 0), is_fixed=False),
            ScheduleBlock(title="Evening free window", category="free", start_time=time(20, 0), end_time=time(21, 0), is_fixed=False),
        ],
    )
