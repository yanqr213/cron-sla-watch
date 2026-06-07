# cron-sla-watch

`cron-sla-watch` 是一个离线 Python CLI，用来审计 cron、systemd timer 和计划任务运行日志的 SLA 健康状态。它读取 crontab 文本、timer 摘要 CSV 和运行日志 CSV，计算错过窗口、启动延迟、连续失败、静默任务和下次运行预估，并输出 Markdown 或 JSON 报告。

它适合 CI、发布前检查、值班巡检和故障复盘：只处理导出的文本/CSV，不连接生产系统，不需要 API token。

## 功能

- 解析常见五字段 cron：`*`、`*/n`、`a-b`、逗号列表和范围步进。
- 读取 crontab 文本、systemd timer 摘要 CSV、任务运行日志 CSV。
- 识别 missed window、late start、consecutive failures、silent task。
- 估算每个任务的下次运行时间。
- 输出 Markdown 或 JSON 报告。
- 提供 CI 可用退出码：`0`、`1`、`2`、`64`。

## 快速开始

```bash
python -m pip install -e .

cron-sla-watch \
  --crontab examples/crontab.txt \
  --timers examples/timers.csv \
  --runs examples/runs.csv \
  --now 2026-06-07T18:00:00 \
  --lookback-hours 24 \
  --sla-minutes 15 \
  --format markdown
```

输出 JSON 供自动化使用：

```bash
cron-sla-watch \
  --crontab examples/crontab.txt \
  --runs examples/runs.csv \
  --now 2026-06-07T18:00:00 \
  --format json \
  --output report.json \
  --fail-on critical
```

## 输入格式

### Crontab 文本

每个有效行必须包含 5 个 cron 字段和一条命令：

```text
*/15 * * * * /usr/local/bin/backup-db # name:backup-db
0 2 * * * /usr/local/bin/rotate-logs # name:rotate-logs
```

支持字段：

- `*`
- `*/n`
- `a-b`
- `0,15,30,45` 这样的逗号列表
- `1-5,10,20-30/2` 这样的组合

可以使用 `# name:<task>` 为任务指定稳定名称，用于和运行日志匹配；没有该标记时使用命令文本作为任务名。

### systemd Timer 摘要 CSV

必需名称列：`task`、`name`、`unit` 或 `activates` 之一。

可选列：

- `schedule`、`cron` 或 `cron_expression`：五字段 cron-like 调度
- `next`、`next_run` 或 `next_at`：ISO-8601 下次运行提示
- `last`、`last_run` 或 `last_at`：ISO-8601 上次运行提示
- `activates` 或 `description`：服务或说明

示例：

```csv
unit,schedule,next,last,activates
cache-warm.timer,0 */6 * * *,2026-06-07T18:00:00,2026-06-07T12:00:03,cache-warm.service
```

### 运行日志 CSV

必需列：

- `task`、`name` 或 `unit`
- `started_at`、`start` 或 `started`
- `status` 或 `result`

可选列：

- `scheduled_at`、`scheduled` 或 `due_at`
- `finished_at`、`end` 或 `finished`
- `exit_code` 或 `code`
- `message`、`note` 或 `error`

成功状态为 `ok`、`success`、`succeeded` 或 `passed`，并且 `exit_code` 为空或 `0`。

## 审计规则

- **错过窗口**：计划时间到 SLA 截止时间之间没有运行记录。
- **启动延迟**：找到对应运行，但启动时间超过 SLA。
- **连续失败**：最近连续失败次数达到 `--max-consecutive-failures`。
- **静默任务**：超过 `--stale-minutes` 没有新的运行记录。
- **下次运行**：优先根据 cron 表达式估算；没有表达式时使用 timer CSV 的 `next` 提示。

## 退出码

- `0`：健康，或使用 `--fail-on critical` 忽略 warning
- `1`：存在 warning 且 `--fail-on warning` 生效
- `2`：存在 critical
- `64`：命令参数或输入文件无效

## 测试

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

仓库内 GitHub Actions 会在 Python 3.10、3.11 和 3.12 上运行同样命令。

## 部署 / CI

典型做法是先导出调度配置和运行日志，再在流水线中执行：

```bash
cron-sla-watch \
  --crontab exported-crontab.txt \
  --timers exported-timers.csv \
  --runs exported-runs.csv \
  --format json \
  --output cron-sla-report.json \
  --fail-on warning
```

如果 warning 只需要出现在报告里、不应阻断流水线，可以使用 `--fail-on critical`。

## 限制

- 仅支持常见五字段 cron。暂不支持 Quartz 秒字段、`L`、`W`、`#`、`@daily` 这类昵称、英文月份/星期。
- 不自动推断主机时区。带 offset 的 ISO 时间会归一到 UTC；不带 offset 的时间按原样比较。
- cron 匹配粒度为分钟。
- 当日字段和星期字段都被限制时，采用常见 cron 的 OR 语义。

---

## English

`cron-sla-watch` is an offline Python CLI for auditing SLA health across cron jobs, systemd timers, and scheduled task run logs. It reads crontab text, timer summary CSV files, and run log CSV files, then reports missed windows, late starts, consecutive failures, silent tasks, and estimated next runs.

The tool is designed for CI, release checks, on-call reviews, and incident retrospectives where you have exported scheduler data and do not want the auditor to contact production systems.

### Features

- Parse common five-field cron syntax: `*`, `*/n`, `a-b`, comma lists, and stepped ranges.
- Load crontab text, systemd timer summary CSV, and task run log CSV.
- Detect missed windows, late starts, consecutive failures, and silent tasks.
- Estimate the next run for each scheduled task.
- Render Markdown or JSON reports.
- Return CI-friendly exit codes: `0`, `1`, `2`, and `64`.

### Quick Start

```bash
python -m pip install -e .

cron-sla-watch \
  --crontab examples/crontab.txt \
  --timers examples/timers.csv \
  --runs examples/runs.csv \
  --now 2026-06-07T18:00:00 \
  --lookback-hours 24 \
  --sla-minutes 15 \
  --format markdown
```

JSON output for automation:

```bash
cron-sla-watch \
  --crontab examples/crontab.txt \
  --runs examples/runs.csv \
  --now 2026-06-07T18:00:00 \
  --format json \
  --output report.json \
  --fail-on critical
```

### Inputs

Each crontab line must contain five cron fields followed by a command. The optional `# name:<task>` marker gives the task a stable name for matching run logs.

Timer CSV files need a name column such as `task`, `name`, `unit`, or `activates`. Optional columns may include a five-field schedule, next/last run hints, and service context.

Run log CSV files need task, start time, and status columns. Optional columns can include scheduled time, finish time, exit code, and message.

### Audit Rules

- **Missed window**: no run starts between the scheduled time and the configured SLA deadline.
- **Late start**: a run is found for the scheduled time, but starts after the SLA deadline.
- **Consecutive failure**: recent runs fail at or above `--max-consecutive-failures`.
- **Silent task**: no observed run newer than `--stale-minutes`.
- **Next run**: estimated from cron schedule when available, otherwise from timer CSV hints.

### Exit Codes

- `0`: healthy, or warnings ignored by `--fail-on critical`
- `1`: warning found and `--fail-on warning` is active
- `2`: critical issue found
- `64`: invalid CLI arguments or input files

### Testing And CI

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

The included GitHub Actions workflow runs the same commands on Python 3.10, 3.11, and 3.12.

### Limitations

The parser supports common five-field cron syntax only. Quartz extensions, seconds fields, `L`, `W`, `#`, nicknames such as `@daily`, and named months or weekdays are not implemented. Time zones are not inferred from hosts; offset-aware ISO timestamps are normalized to UTC, while naive timestamps are compared as provided.

## License

MIT
