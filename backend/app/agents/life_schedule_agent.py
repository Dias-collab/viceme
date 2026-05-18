import json
from datetime import time
from typing import Any

from app.agents.base import AgentResult, BaseAgent
from app.orchestrator.capacity import calculate_capacity, find_free_windows
from app.schemas.life_schedule import LifeSchedule, ScheduleBlock
from app.schemas.profile import UserProfile


class LifeScheduleAgent(BaseAgent):
    name = "life_schedule_agent"

    def run(self, context: dict) -> AgentResult:
        profile = self._parse_profile(context["profile"])
        answers = context.get("day_answers", {})
        weekday_blocks = self._build_day_blocks(answers, weekend=False)
        weekend_blocks = self._build_day_blocks(answers, weekend=True)
        weekday_capacity = calculate_capacity(
            weekday_blocks,
            required_rest_buffer=int(answers.get("required_rest_buffer_minutes", 60)),
            overload_threshold_minutes=int(answers.get("overload_threshold_minutes", 600)),
        )
        weekend_capacity = calculate_capacity(
            weekend_blocks,
            required_rest_buffer=int(answers.get("required_rest_buffer_minutes", 60)),
            overload_threshold_minutes=int(answers.get("overload_threshold_minutes", 600)),
        )
        flexible_windows = find_free_windows(
            weekday_blocks,
            day_start=self._parse_time(answers.get("day_start", "06:00")),
            day_end=self._parse_time(answers.get("day_end", "23:00")),
        )
        warnings = self._build_warnings(weekday_blocks, weekday_capacity)
        schedule = LifeSchedule(
            user_id=str(answers.get("user_id", profile.display_name)),
            schedule_name=str(answers.get("schedule_name", "Default life schedule")),
            timezone=profile.timezone,
            weekday_blocks=weekday_blocks,
            weekend_blocks=weekend_blocks,
            flexible_windows=flexible_windows,
            total_sleep_minutes=weekday_capacity.sleep_minutes,
            total_work_minutes=weekday_capacity.work_minutes,
            total_free_minutes=weekday_capacity.free_minutes,
            overload_threshold_minutes=int(answers.get("overload_threshold_minutes", 600)),
            warnings=warnings,
        )
        payload = {
            "schedule": schedule.model_dump(mode="json"),
            "capacity": {
                "weekday": weekday_capacity.model_dump(),
                "weekend": weekend_capacity.model_dump(),
                "daily_capacity_minutes": weekday_capacity.goal_capacity_minutes,
                "weekly_capacity_minutes": (
                    weekday_capacity.goal_capacity_minutes * 5
                    + weekend_capacity.goal_capacity_minutes * 2
                ),
            },
            "warnings": warnings,
        }
        return AgentResult(name=self.name, output=json.dumps(payload, ensure_ascii=True))

    def _parse_profile(self, value: UserProfile | dict[str, Any]) -> UserProfile:
        if isinstance(value, UserProfile):
            return value
        return UserProfile.model_validate(value)

    def _build_day_blocks(self, answers: dict[str, Any], weekend: bool) -> list[ScheduleBlock]:
        prefix = "weekend_" if weekend else ""
        blocks = [
            ScheduleBlock(
                title="Sleep",
                category="sleep",
                start_time=self._parse_time(answers.get(f"{prefix}sleep_start", answers.get("sleep_start", "23:00"))),
                end_time=self._parse_time(answers.get(f"{prefix}sleep_end", answers.get("sleep_end", "07:00"))),
                is_fixed=True,
                energy_level=2,
                location="Home",
            ),
            ScheduleBlock(
                title="Breakfast",
                category="meal",
                start_time=self._parse_time(answers.get(f"{prefix}breakfast_start", "07:30")),
                end_time=self._parse_time(answers.get(f"{prefix}breakfast_end", "08:00")),
                is_fixed=True,
                energy_level=3,
                location="Home",
            ),
        ]

        if not weekend or answers.get("weekend_work", False):
            work_start = answers.get(f"{prefix}work_start", answers.get("work_start", "09:00"))
            work_end = answers.get(f"{prefix}work_end", answers.get("work_end", "17:00"))
            commute_minutes = int(answers.get("commute_minutes_each_way", 0))
            work_start_time = self._parse_time(work_start)
            work_end_time = self._parse_time(work_end)
            if commute_minutes:
                blocks.append(
                    ScheduleBlock(
                        title="Commute to work",
                        category="commute",
                        start_time=self._shift_time(work_start_time, -commute_minutes),
                        end_time=work_start_time,
                        is_fixed=True,
                        energy_level=2,
                        location=str(answers.get("transport_mode", "in transit")),
                    )
                )
            blocks.append(
                ScheduleBlock(
                    title="Work",
                    category="work",
                    start_time=work_start_time,
                    end_time=work_end_time,
                    is_fixed=True,
                    energy_level=3,
                    location=str(answers.get("work_location", "Work")),
                )
            )
            if commute_minutes:
                blocks.append(
                    ScheduleBlock(
                        title="Commute home",
                        category="commute",
                        start_time=work_end_time,
                        end_time=self._shift_time(work_end_time, commute_minutes),
                        is_fixed=True,
                        energy_level=2,
                        location=str(answers.get("transport_mode", "in transit")),
                    )
                )

        recovery_start = answers.get(f"{prefix}recovery_start", answers.get("recovery_start"))
        recovery_end = answers.get(f"{prefix}recovery_end", answers.get("recovery_end"))
        if recovery_start and recovery_end:
            blocks.append(
                ScheduleBlock(
                    title="Recovery",
                    category="rest",
                    start_time=self._parse_time(recovery_start),
                    end_time=self._parse_time(recovery_end),
                    is_fixed=True,
                    energy_level=2,
                    location="Home",
                )
            )

        for custom in answers.get(f"{prefix}custom_blocks", answers.get("custom_blocks", [])):
            blocks.append(ScheduleBlock.model_validate(custom))

        return sorted(blocks, key=lambda block: (block.start_time.hour, block.start_time.minute))

    def _build_warnings(self, blocks: list[ScheduleBlock], capacity) -> list[str]:
        warnings: list[str] = []
        if capacity.sleep_minutes < 420:
            warnings.append("Sleep duration is below recommended minimum.")
        if capacity.work_minutes and capacity.recovery_minutes == 0:
            warnings.append("No recovery block after work.")
        if capacity.goal_capacity_minutes < 30:
            warnings.append(
                f"Goal planning capacity is low: only {capacity.goal_capacity_minutes} minutes/day."
            )
        if capacity.overload_score >= 0.9:
            warnings.append("Daily fixed commitments are close to overload threshold.")
        return warnings

    def _parse_time(self, value: str | time) -> time:
        if isinstance(value, time):
            return value
        hour, minute = value.split(":")[:2]
        return time(hour=int(hour), minute=int(minute))

    def _shift_time(self, value: time, minutes: int) -> time:
        total = (value.hour * 60 + value.minute + minutes) % (24 * 60)
        return time(hour=total // 60, minute=total % 60)
