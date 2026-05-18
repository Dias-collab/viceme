from __future__ import annotations

import json
from datetime import date, datetime, time
from pathlib import Path

from app.orchestrator.capacity import block_duration_minutes, minutes_to_time, time_to_minutes
from app.observability.ttl_cache import TTLCache, stable_cache_key
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock


DEFAULT_BUSY_SLOTS = ["09:00-12:00", "14:00-15:00"]
_BUSY_SLOTS_CACHE = TTLCache[dict[str, list[str]]](ttl_seconds=10 * 60, max_size=128)
_FREE_SLOTS_CACHE = TTLCache[dict[str, list[str]]](ttl_seconds=5 * 60, max_size=128)
_LAST_CALENDAR_CACHE_STATE = {"cache_hit": False, "cache_miss": False}


def list_calendar_events() -> list[dict[str, str]]:
    return [{"title": "Study block", "start": "09:00", "end": "10:30"}]


def get_busy_slots(target_date: date | str, calendar_path: Path | str | None = None) -> dict[str, list[str]]:
    target = _parse_date(target_date)
    cache_key = stable_cache_key("calendar_busy", {"date": target.isoformat(), "calendar_path": str(calendar_path or "")})
    cached = _BUSY_SLOTS_CACHE.get_or_set(cache_key, lambda: _get_busy_slots_uncached(target, calendar_path))
    _LAST_CALENDAR_CACHE_STATE.update({"cache_hit": cached.cache_hit, "cache_miss": not cached.cache_hit})
    return cached.value


def _get_busy_slots_uncached(target: date, calendar_path: Path | str | None = None) -> dict[str, list[str]]:
    events = _load_mock_events(calendar_path)
    slots = []
    for event in events:
        start = datetime.fromisoformat(event["start"])
        end = datetime.fromisoformat(event["end"])
        if start.date() == target:
            slots.append(f"{start:%H:%M}-{end:%H:%M}")
    return {"busy_slots": slots or DEFAULT_BUSY_SLOTS}


def suggest_free_slots(life_schedule: LifeSchedule | dict, busy_slots: list[str]) -> dict[str, list[str]]:
    schedule = life_schedule if isinstance(life_schedule, LifeSchedule) else LifeSchedule.model_validate(life_schedule)
    schedule_key = schedule.model_dump(mode="json")
    cache_key = stable_cache_key("calendar_free", {"schedule": schedule_key, "busy_slots": busy_slots})
    cached = _FREE_SLOTS_CACHE.get_or_set(cache_key, lambda: _suggest_free_slots_uncached(schedule, busy_slots))
    _LAST_CALENDAR_CACHE_STATE.update({"cache_hit": cached.cache_hit, "cache_miss": not cached.cache_hit})
    return cached.value


def get_calendar_cache_state() -> dict:
    return dict(_LAST_CALENDAR_CACHE_STATE)


def _suggest_free_slots_uncached(schedule: LifeSchedule, busy_slots: list[str]) -> dict[str, list[str]]:
    busy_intervals = [_slot_to_interval(slot) for slot in busy_slots]
    fixed_intervals = [
        (time_to_minutes(block.start_time), time_to_minutes(block.end_time))
        for block in schedule.weekday_blocks
        if block.is_fixed and block.category != "free"
    ]
    available_slots = []

    candidate_blocks = schedule.flexible_windows or [
        ScheduleBlock(title="Morning free window", category="free", start_time=time(7, 30), end_time=time(8, 0), is_fixed=False),
        ScheduleBlock(title="Evening free window", category="free", start_time=time(19, 30), end_time=time(20, 15), is_fixed=False),
    ]
    for block in candidate_blocks:
        if block_duration_minutes(block) < 15:
            continue
        interval = (time_to_minutes(block.start_time), time_to_minutes(block.end_time))
        if not _overlaps_any(interval, [*busy_intervals, *fixed_intervals]):
            available_slots.append(_format_interval(interval))

    return {"busy_slots": busy_slots, "available_slots": available_slots}


def get_calendar_availability(target_date: date | str, life_schedule: LifeSchedule | dict) -> dict[str, list[str]]:
    busy = get_busy_slots(target_date)["busy_slots"]
    return suggest_free_slots(life_schedule=life_schedule, busy_slots=busy)


def _load_mock_events(calendar_path: Path | str | None) -> list[dict[str, str]]:
    if calendar_path is None:
        calendar_path = Path(__file__).resolve().parents[3] / "data" / "mock_calendar.json"
    path = Path(calendar_path)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_date(value: date | str) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def _slot_to_interval(slot: str) -> tuple[int, int]:
    start, end = slot.split("-", maxsplit=1)
    return time_to_minutes(_parse_time(start)), time_to_minutes(_parse_time(end))


def _parse_time(value: str) -> time:
    hour, minute = value.split(":", maxsplit=1)
    return time(hour=int(hour), minute=int(minute))


def _format_interval(interval: tuple[int, int]) -> str:
    return f"{minutes_to_time(interval[0]):%H:%M}-{minutes_to_time(interval[1]):%H:%M}"


def _overlaps_any(interval: tuple[int, int], others: list[tuple[int, int]]) -> bool:
    start, end = interval
    return any(start < other_end and end > other_start for other_start, other_end in others)
