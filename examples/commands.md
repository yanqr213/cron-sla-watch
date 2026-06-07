# Example Commands

```bash
cron-sla-watch \
  --crontab examples/crontab.txt \
  --timers examples/timers.csv \
  --runs examples/runs.csv \
  --now 2026-06-07T18:00:00 \
  --lookback-hours 24 \
  --sla-minutes 15 \
  --format markdown
```

```bash
cron-sla-watch \
  --crontab examples/crontab.txt \
  --runs examples/runs.csv \
  --now 2026-06-07T18:00:00 \
  --format json \
  --output report.json \
  --fail-on critical
```
