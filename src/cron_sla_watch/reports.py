from __future__ import annotations

import json
from datetime import timedelta
from typing import Iterable

from .audit import AuditConfig, TaskAudit, format_datetime, worst_status


def render_json(audits: Iterable[TaskAudit], config: AuditConfig) -> str:
    audit_list = list(audits)
    payload = {
        "generated_at": format_datetime(config.now),
        "lookback_seconds": int(config.lookback.total_seconds()),
        "sla_seconds": int(config.sla.total_seconds()),
        "stale_seconds": int(config.stale.total_seconds()),
        "status": worst_status(audit_list),
        "tasks": [_audit_to_dict(audit) for audit in audit_list],
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def render_markdown(audits: Iterable[TaskAudit], config: AuditConfig) -> str:
    audit_list = list(audits)
    lines = [
        "# Cron SLA Watch Report",
        "",
        f"- Generated at: `{format_datetime(config.now)}`",
        f"- Overall status: **{worst_status(audit_list).upper()}**",
        f"- Lookback: `{_human_delta(config.lookback)}`",
        f"- Latency SLA: `{_human_delta(config.sla)}`",
        f"- Stale threshold: `{_human_delta(config.stale)}`",
        "",
        "| Task | Source | Status | Due | Observed | Missed | Late | Consecutive failures | Last run | Next run | Notes |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
    ]
    for audit in audit_list:
        lines.append(
            "| "
            + " | ".join(
                [
                    _escape(audit.task.name),
                    _escape(audit.task.source),
                    audit.status,
                    str(audit.due_count),
                    str(audit.observed_count),
                    str(audit.missed_count),
                    str(audit.late_count),
                    str(audit.consecutive_failures),
                    format_datetime(audit.last_run) or "-",
                    format_datetime(audit.next_run) or "-",
                    _escape("; ".join(audit.messages)),
                ]
            )
            + " |"
        )
    lines.append("")
    return "\n".join(lines)


def _audit_to_dict(audit: TaskAudit) -> dict[str, object]:
    return {
        "task": audit.task.name,
        "source": audit.task.source,
        "status": audit.status,
        "schedule": audit.task.schedule.expression if audit.task.schedule else None,
        "command": audit.task.command,
        "due_count": audit.due_count,
        "observed_count": audit.observed_count,
        "missed_count": audit.missed_count,
        "late_count": audit.late_count,
        "consecutive_failures": audit.consecutive_failures,
        "silent": audit.silent,
        "last_run": format_datetime(audit.last_run) or None,
        "next_run": format_datetime(audit.next_run) or None,
        "max_latency_seconds": audit.max_latency_seconds,
        "messages": audit.messages,
    }


def _human_delta(value: timedelta) -> str:
    seconds = int(value.total_seconds())
    if seconds % 3600 == 0:
        return f"{seconds // 3600}h"
    if seconds % 60 == 0:
        return f"{seconds // 60}m"
    return f"{seconds}s"


def _escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")
