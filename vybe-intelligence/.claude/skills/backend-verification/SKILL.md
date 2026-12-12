---
name: backend-verification
description: Verification checklist for VYBE Intelligence before reporting a task complete - dataset validation, Ruff, Pytest, API contracts, live HTTP, TypeScript contracts, telemetry and disclosures.
---

# Backend verification

Run from the repository root. Report only the checks that ran and their real output.

1. `uv sync --locked`. Use `.\.tools\uv.exe` when uv is not on PATH.
2. `uv run --locked python -m scripts.validate_dataset`. Compare `data/synthetic` SHA-256 values with `manifest.json`. The canonical dataset must not change.
3. `uv run --locked ruff check .` and `uv run --locked ruff format --check .`
4. `uv run --locked pytest -v`. Add `--basetemp <fresh dir>` if the default temporary directory is not writable. Compare the test count with the previous baseline.
5. **Contracts.** After any public schema change, run `uv run --locked python -m scripts.generate_integration_kit`, update `integration/types.ts`, then rerun the tests. The snapshot tests compare the examples and `openapi.json` with live responses.
6. **HTTP.** Benchmark scripts start a temporary loopback server on port 8000, or a free port if 8000 is taken. They verify each example over real HTTP and write strict TypeScript declarations with `--typecheck-dir`. Compile them with `tsc --strict --noEmit`. Stop only the servers you started.
7. **Telemetry.** With `TELEMETRY_ENABLED=true`, `/telemetry/summary` must show counters for the new operations. Labels must be route templates or fixed names, never artist IDs or query strings.
8. **Disclosures.** Update `docs/disclosures.md` for new libraries, data sources, AI assistance and external references. Keep synthetic, observed and predicted values clearly labeled.
