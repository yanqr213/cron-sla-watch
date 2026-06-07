from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from .cron import CronSchedule, parse_crontab


OK = "ok"
WARNING = "warning"
CRITICAL = "critical"


@dataclass
class TaskDefinition:
    name: str
    source: str
    schedule: CronSchedule | None = None
    command: str = ""
    next_hint: datetime | None = None
    last_hint: datetime | None = None


@dataclass
class RunRecord:
    task: str
    scheduled_at: datetime | None
    started_at: datetime
    finished_at: datetime | None
    status: str
    exit_code: int | None = None
    message: str = ""

    @property
    def succeeded(self) -> bool:
        status = self.status.lower()
        return status in {"ok", "success", "succeeded", "passed"} and (self.exit_code in (None, 0))


@dataclass
class AuditConfig:
    now: datetime
    lookback: timedelta = timedelta(hours=24)
    sla: timedelta = timedelta(minutes=15)
    stale: timedelta = timedelta(hours=24)
    max_consecutive_failures: int = 2


@dataclass
class TaskAudit:
    task: TaskDefinition
    status: str
    due_count: int = 0
    observed_count: int = 0
    missed_count: int = 0
    late_count: int = 0
    consecutive_failures: int = 0
    silent: bool = False
    last_run: datetime | None = None
    next_run: datetime | None = None
    max_latency_seconds: int | None = None
    messages: list[str] = field(default_factory=list)


def parse_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed
    return parsed.astimezone(timezone.utc)


def format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    text = value.isoformat(timespec="minutes")
    return text.replace("+00:00", "Z")


def load_crontab(path: Path) -> list[TaskDefinition]:
    text = path.read_text(encoding="utf-8")
    return [
        TaskDefinition(name=name, source=f"crontab:{path.name}", schedule=schedule, command=command)
        for name, schedule, command in parse_crontab(text)
    ]


def load_timers_csv(path: Path) -> list[TaskDefinition]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"{path}: missing CSV header")
        lower = {name.lower(): name for name in reader.fieldnames}
        name_col = _first_present(lower, "task", "name", "unit", "activates")
        if not name_col:
            raise ValueError(f"{path}: expected a task/name/unit column")
        tasks: list[TaskDefinition] = []
        for row_number, row in enumerate(reader, start=2):
            name = (row.get(name_col) or "").strip()
            if not name:
                raise ValueError(f"{path}: row {row_number} has empty task name")
            schedule_text = _row_get(row, lower, "schedule", "cron", "cron_expression")
            schedule = CronSchedule.parse(schedule_text) if schedule_text else None
            tasks.append(
                TaskDefinition(
                    name=name,
                    source=f"timer:{path.name}",
                    schedule=schedule,
                    command=_row_get(row, lower, "activates", "description"),
                    next_hint=parse_datetime(_row_get(row, lower, "next", "next_run", "next_at")),
                    last_hint=parse_datetime(_row_get(row, lower, "last", "last_run", "last_at")),
                )
            )
        return tasks


def load_runs_csv(path: Path) -> list[RunRecord]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"{path}: missing CSV header")
        lower = {name.lower(): name for name in reader.fieldnames}
        task_col = _first_present(lower, "task", "name", "unit")
        started_col = _first_present(lower, "started_at", "start", "started")
        status_col = _first_present(lower, "status", "result")
        if not task_col or not started_col or not status_col:
            raise ValueError(f"{path}: expected task, started_at, and status columns")
        records: list[RunRecord] = []
        for row_number, row in enumerate(reader, start=2):
            task = (row.get(task_col) or "").strip()
            started_at = parse_datetime(row.get(started_col))
            if not task or started_at is None:
                raise ValueError(f"{path}: row {row_number} has empty task or started_at")
            exit_code_text = _row_get(row, lower, "exit_code", "code")
            records.append(
                RunRecord(
                    task=task,
                    scheduled_at=parse_datetime(_row_get(row, lower, "scheduled_at", "scheduled", "due_at")),
                    started_at=started_at,
                    finished_at=parse_datetime(_row_get(row, lower, "finished_at", "end", "finished")),
                    status=(row.get(status_col) or "").strip(),
                    exit_code=int(exit_code_text) if exit_code_text else None,
                    message=_row_get(row, lower, "message", "note", "error"),
                )
            )
        return records


def audit_tasks(tasks: Iterable[TaskDefinition], runs: Iterable[RunRecord], config: AuditConfig) -> list[TaskAudit]:
    task_list = list(tasks)
    by_task: dict[str, list[RunRecord]] = {task.name: [] for task in task_list}
    for run in runs:
        by_task.setdefault(run.task, []).append(run)

    audits = [_audit_one(task, by_task.get(task.name, []), config) for task in task_list]
    known = {task.name for task in task_list}
    for task_name, task_runs in sorted(by_task.items()):
        if task_name not in known:
            audits.append(_audit_one(TaskDefinition(task_name, "runs-only"), task_runs, config))
    return audits


def worst_status(audits: Iterable[TaskAudit]) -> str:
    order = {OK: 0, WARNING: 1, CRITICAL: 2}
    return max((audit.status for audit in audits), key=lambda status: order[status], default=OK)


def exit_code_for(audits: Iterable[TaskAudit], *, fail_on: str) -> int:
    worst = worst_status(audits)
    if worst == CRITICAL:
        return 2
    if worst == WARNING and fail_on == WARNING:
        return 1
    return 0


def _audit_one(task: TaskDefinition, runs: list[RunRecord], config: AuditConfig) -> TaskAudit:
    window_start = config.now - config.lookback
    relevant = sorted((run for run in runs if run.started_at <= config.now), key=lambda run: run.started_at)
    observed = [run for run in relevant if run.started_at >= window_start]
    all_due = list(task.schedule.iter_between(window_start, config.now)) if task.schedule else []
    due = [
        due_at
        for due_at in all_due
        if due_at + config.sla <= config.now or any(run.scheduled_at == due_at for run in relevant)
    ]

    missed = 0
    late = 0
    latencies: list[int] = []
    for due_at in due:
        match = _find_run_for_due(due_at, relevant, config.sla)
        if match is None:
            missed += 1
        elif match.started_at - due_at > config.sla:
            late += 1
            latencies.append(int((match.started_at - due_at).total_seconds()))
        elif match.started_at >= due_at:
            latencies.append(int((match.started_at - due_at).total_seconds()))

    last_run = relevant[-1].started_at if relevant else task.last_hint
    next_run = task.schedule.next_after(config.now) if task.schedule else task.next_hint
    consecutive_failures = _consecutive_failures(relevant)
    silent = last_run is None or (config.now - last_run) > config.stale

    messages: list[str] = []
    status = OK
    if missed:
        status = CRITICAL
        messages.append(f"{missed} scheduled window(s) missed")
    if consecutive_failures >= config.max_consecutive_failures:
        status = CRITICAL
        messages.append(f"{consecutive_failures} consecutive failure(s)")
    if late:
        status = _max_status(status, WARNING)
        messages.append(f"{late} run(s) exceeded latency SLA")
    if silent:
        status = _max_status(status, WARNING)
        messages.append("task is silent beyond stale threshold")
    if task.schedule is None and task.next_hint is None:
        status = _max_status(status, WARNING)
        messages.append("no schedule or timer next-run hint available")

    return TaskAudit(
        task=task,
        status=status,
        due_count=len(due),
        observed_count=len(observed),
        missed_count=missed,
        late_count=late,
        consecutive_failures=consecutive_failures,
        silent=silent,
        last_run=last_run,
        next_run=next_run,
        max_latency_seconds=max(latencies) if latencies else None,
        messages=messages or ["healthy"],
    )


def _find_run_for_due(due_at: datetime, runs: list[RunRecord], sla: timedelta) -> RunRecord | None:
    if not runs:
        return None
    candidates = [
        run
        for run in runs
        if (run.scheduled_at == due_at) or (due_at <= run.started_at <= due_at + sla)
    ]
    return candidates[0] if candidates else None


def _consecutive_failures(runs: list[RunRecord]) -> int:
    count = 0
    for run in reversed(runs):
        if run.succeeded:
            break
        count += 1
    return count


def _max_status(left: str, right: str) -> str:
    order = {OK: 0, WARNING: 1, CRITICAL: 2}
    return left if order[left] >= order[right] else right


def _first_present(lower_fieldnames: dict[str, str], *names: str) -> str | None:
    for name in names:
        if name in lower_fieldnames:
            return lower_fieldnames[name]
    return None


def _row_get(row: dict[str, str], lower_fieldnames: dict[str, str], *names: str) -> str:
    column = _first_present(lower_fieldnames, *names)
    if not column:
        return ""
    return (row.get(column) or "").strip()
