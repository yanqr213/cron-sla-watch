import unittest
from datetime import datetime, timedelta

from cron_sla_watch.audit import (
    CRITICAL,
    OK,
    WARNING,
    AuditConfig,
    RunRecord,
    TaskDefinition,
    audit_tasks,
    exit_code_for,
    format_datetime,
    parse_datetime,
    worst_status,
)
from cron_sla_watch.cron import CronSchedule
from cron_sla_watch.reports import render_json, render_markdown


class AuditTests(unittest.TestCase):
    def config(self):
        return AuditConfig(
            now=datetime(2026, 6, 7, 12, 0),
            lookback=timedelta(hours=1),
            sla=timedelta(minutes=10),
            stale=timedelta(hours=2),
            max_consecutive_failures=2,
        )

    def test_ok_task(self):
        task = TaskDefinition("job", "test", CronSchedule.parse("0 * * * *"))
        runs = [RunRecord("job", datetime(2026, 6, 7, 11, 0), datetime(2026, 6, 7, 11, 1), None, "success", 0)]
        audit = audit_tasks([task], runs, self.config())[0]
        self.assertEqual(audit.status, OK)
        self.assertEqual(audit.missed_count, 0)

    def test_missed_window_is_critical(self):
        task = TaskDefinition("job", "test", CronSchedule.parse("0 * * * *"))
        audit = audit_tasks([task], [], self.config())[0]
        self.assertEqual(audit.status, CRITICAL)
        self.assertEqual(audit.missed_count, 1)

    def test_late_run_is_warning_when_scheduled_at_matches(self):
        task = TaskDefinition("job", "test", CronSchedule.parse("0 * * * *"))
        runs = [RunRecord("job", datetime(2026, 6, 7, 11, 0), datetime(2026, 6, 7, 11, 15), None, "success", 0)]
        audit = audit_tasks([task], runs, self.config())[0]
        self.assertEqual(audit.status, WARNING)
        self.assertEqual(audit.late_count, 1)

    def test_consecutive_failures_are_critical(self):
        task = TaskDefinition("job", "test", None, next_hint=datetime(2026, 6, 7, 13, 0))
        runs = [
            RunRecord("job", None, datetime(2026, 6, 7, 11, 0), None, "failed", 1),
            RunRecord("job", None, datetime(2026, 6, 7, 11, 5), None, "failed", 1),
        ]
        audit = audit_tasks([task], runs, self.config())[0]
        self.assertEqual(audit.status, CRITICAL)
        self.assertEqual(audit.consecutive_failures, 2)

    def test_silent_task_warns(self):
        task = TaskDefinition("job", "test", None, next_hint=datetime(2026, 6, 7, 13, 0))
        runs = [RunRecord("job", None, datetime(2026, 6, 7, 8, 0), None, "success", 0)]
        audit = audit_tasks([task], runs, self.config())[0]
        self.assertEqual(audit.status, WARNING)
        self.assertTrue(audit.silent)

    def test_runs_only_task_is_included(self):
        runs = [RunRecord("orphan", None, datetime(2026, 6, 7, 11, 30), None, "success", 0)]
        audit = audit_tasks([], runs, self.config())[0]
        self.assertEqual(audit.task.name, "orphan")

    def test_next_run_estimated(self):
        task = TaskDefinition("job", "test", CronSchedule.parse("30 * * * *"))
        runs = [RunRecord("job", datetime(2026, 6, 7, 11, 30), datetime(2026, 6, 7, 11, 31), None, "success", 0)]
        audit = audit_tasks([task], runs, self.config())[0]
        self.assertEqual(audit.next_run, datetime(2026, 6, 7, 12, 30))

    def test_exit_codes(self):
        task = TaskDefinition("job", "test", None, next_hint=datetime(2026, 6, 7, 13, 0))
        audit = audit_tasks([task], [], self.config())[0]
        self.assertEqual(worst_status([audit]), WARNING)
        self.assertEqual(exit_code_for([audit], fail_on=WARNING), 1)
        self.assertEqual(exit_code_for([audit], fail_on=CRITICAL), 0)

    def test_datetime_z_round_trip(self):
        parsed = parse_datetime("2026-06-07T12:00:00Z")
        self.assertEqual(format_datetime(parsed), "2026-06-07T12:00Z")

    def test_markdown_report_contains_table(self):
        task = TaskDefinition("job", "test", None, next_hint=datetime(2026, 6, 7, 13, 0))
        audit = audit_tasks([task], [], self.config())[0]
        text = render_markdown([audit], self.config())
        self.assertIn("| Task | Source | Status |", text)
        self.assertIn("job", text)

    def test_json_report_contains_status(self):
        task = TaskDefinition("job", "test", None, next_hint=datetime(2026, 6, 7, 13, 0))
        audit = audit_tasks([task], [], self.config())[0]
        text = render_json([audit], self.config())
        self.assertIn('"status": "warning"', text)


if __name__ == "__main__":
    unittest.main()
