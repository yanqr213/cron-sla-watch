# Contributing

Thanks for helping improve `cron-sla-watch`.

## Development

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

Keep the project standard-library first unless a dependency clearly improves reliability for offline audit use cases.

## Pull requests

- Add or update tests for behavior changes.
- Keep CLI output stable enough for CI use.
- Document new input columns, statuses, and exit-code behavior.
- Do not commit credentials, tokens, private logs, or production host names.

## Issue reports

Please include the command, redacted sample inputs, expected result, actual result, Python version, and operating system.
