@AGENTS.md

## Claude Code notes

- On this Windows checkout uv may be absent from PATH. Use the vendored binary: `.\.tools\uv.exe run --locked <command>`.
- If Pytest cannot create its default temporary directory (`WinError 5`), pass a fresh writable `--basetemp`, as described in `docs/development.md`.
- Set `PYTHONIOENCODING=utf-8` before printing Polars tables in a Windows console.
- Never refit forecasting selection, calibration or ensemble weights against the final holdout. Regenerate forecasting artifacts only through `scripts/train_forecasting.py`.
- Project skills: `.claude/skills/time-series-validation` for forecasting and leakage work, `.claude/skills/backend-verification` before reporting a task as complete.
