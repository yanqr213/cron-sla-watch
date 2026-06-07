from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Sequence

from .audit import (
    WARNING,
    AuditConfig,
    audit_tasks,
    exit_code_for,
    load_crontab,
    load_runs_csv,
    load_timers_csv,
    parse_datetime,
)
from .reports import render_json, render_markdown


INPUT_ERROR = 64


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cron-sla-watch",
        description="Offline SLA health auditor for cron jobs, systemd timers, and scheduled task run logs.",
    )
    parser.add_argument("--crontab", action="append", type=Path, default=[], help="Path to a crontab text file.")
    parser.add_argument("--timers", action="append", type=Path, default=[], help="Path to a systemd timer summary CSV.")
    parser.add_argument("--runs", required=True, type=Path, help="Path to a task run log CSV.")
    parser.add_argument("--now", help="Audit time as ISO-8601. Defaults to current local time.")
    parser.add_argument("--lookback-hours", type=float, default=24.0, help="Audit lookback window in hours.")
    parser.add_argument("--sla-minutes", type=float, default=15.0, help="Allowed start latency after scheduled time.")
    parser.add_argument("--stale-minutes", type=float, default=24 * 60.0, help="Warn when a task has no run newer than this.")
    parser.add_argument("--max-consecutive-failures", type=int, default=2, help="Critical after this many failures in a row.")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown", help="Report format.")
    parser.add_argument("--output", type=Path, help="Write report to a file instead of stdout.")
    parser.add_argument("--fail-on", choices=("warning", "critical"), default="warning", help="CI exit threshold.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = AuditConfig(
            now=parse_datetime(args.now) if args.now else datetime.now().replace(microsecond=0),
            lookback=timedelta(hours=args.lookback_hours),
            sla=timedelta(minutes=args.sla_minutes),
            stale=timedelta(minutes=args.stale_minutes),
            max_consecutive_failures=args.max_consecutive_failures,
        )
        _validate_args(args, config)

        tasks = []
        for crontab in args.crontab:
            tasks.extend(load_crontab(crontab))
        for timers in args.timers:
            tasks.extend(load_timers_csv(timers))
        if not tasks:
            raise ValueError("At least one --crontab or --timers input is required.")

        runs = load_runs_csv(args.runs)
        audits = audit_tasks(tasks, runs, config)
        report = render_json(audits, config) if args.format == "json" else render_markdown(audits, config)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(report, encoding="utf-8")
        else:
            sys.stdout.write(report)
        return exit_code_for(audits, fail_on=args.fail_on)
    except Exception as exc:
        print(f"cron-sla-watch: error: {exc}", file=sys.stderr)
        return INPUT_ERROR


def _validate_args(args: argparse.Namespace, config: AuditConfig) -> None:
    if config.now is None:
        raise ValueError("--now could not be parsed")
    if args.lookback_hours <= 0:
        raise ValueError("--lookback-hours must be positive")
    if args.sla_minutes < 0:
        raise ValueError("--sla-minutes cannot be negative")
    if args.stale_minutes <= 0:
        raise ValueError("--stale-minutes must be positive")
    if args.max_consecutive_failures <= 0:
        raise ValueError("--max-consecutive-failures must be positive")
    for path in [*args.crontab, *args.timers, args.runs]:
        if not path.exists():
            raise ValueError(f"Input file not found: {path}")
