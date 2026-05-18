from dataclasses import asdict, dataclass
from datetime import time

from app.schemas.life_schedule import ScheduleBlock


MINUTES_PER_DAY = 24 * 60


@dataclass(frozen=True)
class CapacityMetrics:
    sleep_minutes: int
    work_minutes: int
    commute_minutes: int
    fixed_minutes: int
    free_minutes: int
    recovery_minutes: int
    goal_capacity_minutes: int
    overload_score: float

    def model_dump(self) -> dict:
        return asdict(self)


def time_to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def minutes_to_time(value: int) -> time:
    normalized = value % MINUTES_PER_DAY
    return time(hour=normalized // 60, minute=normalized % 60)


def block_duration_minutes(block: ScheduleBlock) -> int:
    start = time_to_minutes(block.start_time)
    end = time_to_minutes(block.end_time)
    if end <= start:
        end += MINUTES_PER_DAY
    return end - start


def calculate_capacity(
    blocks: list[ScheduleBlock],
    required_rest_buffer: int = 60,
    overload_threshold_minutes: int = 600,
) -> CapacityMetrics:
    sleep_minutes = sum(block_duration_minutes(block) for block in blocks if block.category == "sleep")
    work_minutes = sum(block_duration_minutes(block) for block in blocks if block.category == "work")
    commute_minutes = sum(block_duration_minutes(block) for block in blocks if block.category == "commute")
    recovery_minutes = sum(block_duration_minutes(block) for block in blocks if block.category == "rest")
    fixed_minutes = sum(block_duration_minutes(block) for block in blocks if block.is_fixed)
    free_minutes = max(0, MINUTES_PER_DAY - fixed_minutes)
    goal_capacity_minutes = max(0, free_minutes - required_rest_buffer)
    overload_score = round(min(1.0, fixed_minutes / overload_threshold_minutes), 2)
    return CapacityMetrics(
        sleep_minutes=sleep_minutes,
        work_minutes=work_minutes,
        commute_minutes=commute_minutes,
        fixed_minutes=fixed_minutes,
        free_minutes=free_minutes,
        recovery_minutes=recovery_minutes,
        goal_capacity_minutes=goal_capacity_minutes,
        overload_score=overload_score,
    )


def _split_interval(start: int, end: int) -> list[tuple[int, int]]:
    if end <= start:
        return [(start, MINUTES_PER_DAY), (0, end)]
    return [(start, end)]


def find_free_windows(
    blocks: list[ScheduleBlock],
    day_start: time = time(6, 0),
    day_end: time = time(23, 0),
    minimum_window_minutes: int = 25,
) -> list[ScheduleBlock]:
    search_start = time_to_minutes(day_start)
    search_end = time_to_minutes(day_end)
    busy: list[tuple[int, int]] = []

    for block in blocks:
        if not block.is_fixed:
            continue
        start = time_to_minutes(block.start_time)
        end = time_to_minutes(block.end_time)
        for interval_start, interval_end in _split_interval(start, end):
            clipped_start = max(search_start, interval_start)
            clipped_end = min(search_end, interval_end)
            if clipped_start < clipped_end:
                busy.append((clipped_start, clipped_end))

    busy.sort()
    windows: list[ScheduleBlock] = []
    cursor = search_start
    for start, end in busy:
        if start - cursor >= minimum_window_minutes:
            windows.append(
                ScheduleBlock(
                    title="Free window",
                    category="free",
                    start_time=minutes_to_time(cursor),
                    end_time=minutes_to_time(start),
                    is_fixed=False,
                )
            )
        cursor = max(cursor, end)

    if search_end - cursor >= minimum_window_minutes:
        windows.append(
            ScheduleBlock(
                title="Free window",
                category="free",
                start_time=minutes_to_time(cursor),
                end_time=minutes_to_time(search_end),
                is_fixed=False,
            )
        )

    return windows
