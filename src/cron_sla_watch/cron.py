from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable


FIELD_RANGES = {
    "minute": (0, 59),
    "hour": (0, 23),
    "day": (1, 31),
    "month": (1, 12),
    "weekday": (0, 7),
}


class CronParseError(ValueError):
    """Raised when a supported cron expression cannot be parsed."""


def _parse_atom(atom: str, minimum: int, maximum: int) -> tuple[int, int]:
    if "-" in atom:
        left, right = atom.split("-", 1)
        if not left or not right:
            raise CronParseError(f"Invalid range '{atom}'")
        start, end = int(left), int(right)
        if start > end:
            raise CronParseError(f"Invalid descending range '{atom}'")
    else:
        start = end = int(atom)
    if start < minimum or end > maximum:
        raise CronParseError(f"Value '{atom}' outside {minimum}-{maximum}")
    return start, end


def parse_field(text: str, minimum: int, maximum: int, *, weekday: bool = False) -> set[int]:
    """Parse a standard cron field supporting *, */n, a-b, and comma lists."""
    if not text:
        raise CronParseError("Empty cron field")
    values: set[int] = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            raise CronParseError(f"Invalid empty list item in '{text}'")
        if "/" in part:
            base, step_text = part.split("/", 1)
            if not step_text:
                raise CronParseError(f"Missing step in '{part}'")
            step = int(step_text)
            if step <= 0:
                raise CronParseError(f"Step must be positive in '{part}'")
        else:
            base, step = part, 1

        if base == "*":
            start, end = minimum, maximum
        else:
            start, end = _parse_atom(base, minimum, maximum)
        values.update(range(start, end + 1, step))

    if weekday:
        normalized = {0 if value == 7 else value for value in values}
        values = normalized
    if not values:
        raise CronParseError(f"Cron field '{text}' produced no values")
    return values


@dataclass(frozen=True)
class CronSchedule:
    minute: set[int]
    hour: set[int]
    day: set[int]
    month: set[int]
    weekday: set[int]
    expression: str
    day_any: bool = False
    weekday_any: bool = False

    @classmethod
    def parse(cls, expression: str) -> "CronSchedule":
        parts = expression.split()
        if len(parts) != 5:
            raise CronParseError(f"Expected 5 cron fields, got {len(parts)}: {expression}")
        minute, hour, day, month, weekday = parts
        return cls(
            parse_field(minute, *FIELD_RANGES["minute"]),
            parse_field(hour, *FIELD_RANGES["hour"]),
            parse_field(day, *FIELD_RANGES["day"]),
            parse_field(month, *FIELD_RANGES["month"]),
            parse_field(weekday, *FIELD_RANGES["weekday"], weekday=True),
            expression,
            day == "*",
            weekday == "*",
        )

    def matches(self, moment: datetime) -> bool:
        cron_weekday = (moment.weekday() + 1) % 7
        day_matches = moment.day in self.day
        weekday_matches = cron_weekday in self.weekday
        if self.day_any or self.weekday_any:
            calendar_matches = day_matches and weekday_matches
        else:
            calendar_matches = day_matches or weekday_matches
        return (
            moment.minute in self.minute
            and moment.hour in self.hour
            and moment.month in self.month
            and calendar_matches
        )

    def iter_between(self, start: datetime, end: datetime) -> Iterable[datetime]:
        if end < start:
            return
        current = _floor_minute(start)
        while current <= end:
            if self.matches(current):
                yield current
            current += timedelta(minutes=1)

    def previous(self, before: datetime, *, search_days: int = 370) -> datetime | None:
        current = _floor_minute(before)
        limit = current - timedelta(days=search_days)
        while current >= limit:
            if self.matches(current):
                return current
            current -= timedelta(minutes=1)
        return None

    def next_after(self, after: datetime, *, search_days: int = 370) -> datetime | None:
        current = _floor_minute(after) + timedelta(minutes=1)
        limit = current + timedelta(days=search_days)
        while current <= limit:
            if self.matches(current):
                return current
            current += timedelta(minutes=1)
        return None


def _floor_minute(moment: datetime) -> datetime:
    return moment.replace(second=0, microsecond=0)


def parse_crontab(text: str) -> list[tuple[str, CronSchedule, str]]:
    """Parse crontab text into (task_name, schedule, command)."""
    entries: list[tuple[str, CronSchedule, str]] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line and not line.startswith(("@", "*")) and len(line.split()) == 1:
            continue
        parts = line.split(maxsplit=5)
        if len(parts) < 6:
            raise CronParseError(f"Line {line_number}: expected 5 fields plus command")
        expression = " ".join(parts[:5])
        command = parts[5].strip()
        schedule = CronSchedule.parse(expression)
        task_name = _task_name_from_command(command)
        entries.append((task_name, schedule, command))
    return entries


def _task_name_from_command(command: str) -> str:
    marker = "# name:"
    if marker in command:
        name = command.split(marker, 1)[1].strip()
        if name:
            return name
    stripped = command.split("#", 1)[0].strip()
    if not stripped:
        return command.strip() or "unnamed"
    return stripped
