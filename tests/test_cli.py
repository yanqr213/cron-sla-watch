import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

from cron_sla_watch.cli import INPUT_ERROR, main


class CliTests(unittest.TestCase):
    def test_cli_json_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            crontab = root / "crontab.txt"
            runs = root / "runs.csv"
            output = root / "report.json"
            crontab.write_text("0 11 * * * /bin/job # name:job\n", encoding="utf-8")
            runs.write_text(
                "task,scheduled_at,started_at,status,exit_code\n"
                "job,2026-06-07T11:00:00,2026-06-07T11:01:00,success,0\n",
                encoding="utf-8",
            )
            code = run_cli(
                "--crontab",
                str(crontab),
                "--runs",
                str(runs),
                "--now",
                "2026-06-07T11:30:00",
                "--format",
                "json",
                "--output",
                str(output),
            )
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["status"], "ok")

    def test_cli_missing_file_is_input_error(self):
        code = run_cli("--crontab", "missing.txt", "--runs", "missing-runs.csv")
        self.assertEqual(code, INPUT_ERROR)

    def test_cli_requires_task_definitions(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs.csv"
            runs.write_text("task,started_at,status\njob,2026-06-07T11:00:00,success\n", encoding="utf-8")
            code = run_cli("--runs", str(runs))
            self.assertEqual(code, INPUT_ERROR)

    def test_cli_critical_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            crontab = root / "crontab.txt"
            runs = root / "runs.csv"
            crontab.write_text("0 11 * * * /bin/job # name:job\n", encoding="utf-8")
            runs.write_text("task,started_at,status\njob,2026-06-07T10:00:00,success\n", encoding="utf-8")
            code = run_cli(
                "--crontab",
                str(crontab),
                "--runs",
                str(runs),
                "--now",
                "2026-06-07T11:30:00",
            )
            self.assertEqual(code, 2)


def run_cli(*args):
    with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
        return main(list(args))


if __name__ == "__main__":
    unittest.main()
