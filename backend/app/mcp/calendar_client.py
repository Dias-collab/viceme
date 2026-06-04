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
        if _blocks_goal_placement(block)
    ]
    available_slots = []

    candidate_blocks = schedule.flexible_windows or [
        ScheduleBlock(title="Morning free window", category="free", start_time=time(7, 30), end_time=time(8, 0), is_fixed=False),
        ScheduleBlock(title="Evening free window", category="free", start_time=time(19, 30), end_time=time(20, 15), is_fixed=False),
    ]
    for block in candidate_blocks:
        if block_duration_minutes(block) < 15:
            continue
        interval = _normalize_interval((time_to_minutes(block.start_time), time_to_minutes(block.end_time)))
        for free_interval in _subtract_intervals(interval, [*busy_intervals, *fixed_intervals]):
            if free_interval[1] - free_interval[0] >= 15:
                available_slots.append(_format_interval(free_interval))

    blocked_slots = [_format_interval(interval) for interval in fixed_intervals]
    return {"busy_slots": busy_slots, "blocked_slots": blocked_slots, "available_slots": available_slots}


def get_calendar_availability(target_date: date | str, life_schedule: LifeSchedule | dict) -> dict[str, list[str]]:
    busy = get_busy_slots(target_date)["busy_slots"]
    return suggest_free_slots(life_schedule=life_schedule, busy_slots=busy)


def move_tasks_to_free_slots(tasks: list[str], available_slots: list[str], session_minutes: int = 25) -> list[dict[str, str]]:
    planned = []
    slot_index = 0
    for task in tasks:
        while slot_index < len(available_slots):
            interval = _slot_to_interval(available_slots[slot_index])
            start, end = interval
            if end - start < session_minutes:
                slot_index += 1
                continue
            planned.append(
                {
                    "title": task,
                    "start_time": f"{minutes_to_time(start):%H:%M}",
                    "end_time": f"{minutes_to_time(start + session_minutes):%H:%M}",
                    "source_slot": available_slots[slot_index],
                }
            )
            slot_index += 1
            break
    return planned


def export_planned_blocks_ics(planned_blocks: list[dict[str, str]], target_date: date | str) -> str:
    day = _parse_date(target_date)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//VICEME//Planned Blocks//EN",
        "CALSCALE:GREGORIAN",
    ]
    for index, block in enumerate(planned_blocks, start=1):
        start_dt = datetime.combine(day, _parse_time(block["start_time"]))
        end_dt = datetime.combine(day, _parse_time(block["end_time"]))
        uid = f"viceme-{day.isoformat()}-{index}@local"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{datetime.utcnow():%Y%m%dT%H%M%SZ}",
                f"DTSTART:{start_dt:%Y%m%dT%H%M%S}",
                f"DTEND:{end_dt:%Y%m%dT%H%M%S}",
                f"SUMMARY:{_ics_escape(block.get('title', 'VICEME planned block'))}",
                "DESCRIPTION:Generated by VICEME from free/busy and life schedule.",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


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


def _blocks_goal_placement(block: ScheduleBlock) -> bool:
    return block.is_fixed and block.category in {"sleep", "work", "commute", "meal", "routine", "rest"}


def _normalize_interval(interval: tuple[int, int]) -> tuple[int, int]:
    start, end = interval
    if end <= start:
        end += 24 * 60
    return start, end


def _subtract_intervals(interval: tuple[int, int], blockers: list[tuple[int, int]]) -> list[tuple[int, int]]:
    free = [interval]
    normalized_blockers = [_normalize_interval(blocker) for blocker in blockers]
    for blocker_start, blocker_end in normalized_blockers:
        next_free = []
        for start, end in free:
            if blocker_end <= start or blocker_start >= end:
                next_free.append((start, end))
                continue
            if blocker_start > start:
                next_free.append((start, blocker_start))
            if blocker_end < end:
                next_free.append((blocker_end, end))
        free = next_free
    return free


def _ics_escape(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
