# Develop VYBE Intelligence

Install uv, then open a terminal at the repository root. [Official uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/)

```powershell
uv python install 3.13
uv sync --locked
uv run --locked python -m app
```

Every command in this guide assumes `uv` is on PATH, which is the portable setup for a fresh clone. Some local Windows checkouts also carry an ignored, machine-specific `.tools\uv.exe`; substitute `.\.tools\uv.exe` for `uv` there. Nothing in the project requires `.tools`.

On a Windows checkout that has a local `.tools\uv.exe` and an already synchronized `.venv`, you can start the service immediately with `.\.venv\Scripts\python.exe -m app`. The workspace's VS Code settings discover `.venv` and enable Pytest and Ruff.

```powershell
# Desktop checkout with a vendored Python installation and uv
$env:UV_PYTHON_INSTALL_DIR = (Resolve-Path .tools\python).Path
.\.tools\uv.exe sync --locked
.\.tools\uv.exe run --locked python -m app
```

Use the `UV_PYTHON_INSTALL_DIR` line only when this checkout contains `.tools\python`. Once the server responds, warm the actual server process if needed:

```powershell
uv run --locked python -m scripts.warmup_demo --base-url http://127.0.0.1:8000/api/v1/intelligence
```

The default core warm-up is bounded. Pass `--extended` for the additional catalog ranking, lifecycle and PCA routes. Keep `APP_DEBUG=false` for demos and trusted-network use so unexpected errors do not send tracebacks. [Demo runbook](demo.md)

## Environment

Optional values can go in a local `.env` copied from `.env.example`. Process environment variables take precedence. Restart the service after changing configuration.

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_NAME` | `VYBE Intelligence Core` | API title and reported service identity |
| `APP_VERSION` | `0.1.0` | Software version shown in HTTP responses and OpenAPI |
| `APP_ENV` | `development` | Reported environment name |
| `APP_DEBUG` | `false` | FastAPI debug mode |
| `API_PREFIX` | `/api/v1/intelligence` | API prefix, with a leading slash and no trailing slash |
| `DATASET_DIR` | `data/synthetic` | Path to the manifest and public data artifacts |
| `HOST` | `127.0.0.1` | Bind address used by `python -m app` |
| `PORT` | `8000` | Bind port used by `python -m app` |
| `CORS_ORIGINS` | Localhost and loopback on ports 3000 and 8501 | JSON array of exact browser origins |
| `LOG_LEVEL` | `INFO` | Console log level used by `python -m app` |
| `FORECAST_ARTIFACT_DIR` | `artifacts/forecasting` in the repository | Directory with the forecasting manifest, models, selection, calibration and snapshot |

Log levels are `DEBUG`, `INFO`, `WARNING`, `ERROR` and `CRITICAL`. In PowerShell, set a JSON list as `$env:CORS_ORIGINS = '["http://localhost:3000"]'`. Use `[]` to disable cross-origin browser access. Keep local `.env` files outside version control.

## Dependencies and checks

`pyproject.toml` declares dependencies. `uv.lock` records the exact resolution. The default development group contains HTTPX, Pytest and Ruff. Use `uv add <package>` for runtime dependencies, `uv add --dev <package>` for developer tools, and `uv lock --upgrade-package <package>` for targeted upgrades. Review changes in both project files.

```powershell
uv sync --locked
uv run --locked python -m scripts.validate_dataset
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -v
```

Apply formatting with `uv run --locked ruff format .`. The tests use FastAPI TestClient with isolated settings and the committed synthetic data. They require no external credentials or network services.

## Dataset and integration artifacts

The repository includes the validated synthetic snapshot under `data/synthetic`. The backend reads the JSON manifest and artist roster plus the daily metrics Parquet file. The validator also reads the separate `evaluation.parquet` labels. The service can run with only the three public artifacts. A missing dataset directory yields `data_mode: "not_configured"` and HTTP 503 on data routes. An existing incomplete or invalid public snapshot fails startup.

Generate into a fresh path to avoid replacing the canonical snapshot. The defaults are seed `20261212` and first date `2025-01-01`. Reuse the locked Python dependencies to reproduce the same records.

```powershell
$datasetRun = Join-Path $env:TEMP "vybe-data-$([guid]::NewGuid())"
uv run --locked python -m scripts.generate_dataset --output $datasetRun
uv run --locked python -m scripts.validate_dataset --data-dir $datasetRun
```

After changing the public contract, update `integration/types.ts` and capture fresh examples:

```powershell
uv run --locked python -m scripts.generate_integration_kit
uv run --locked pytest -v
```

## Forecasting artifacts

The committed `artifacts/forecasting` bundle (about 4.7 MB) holds the frozen model selection, interval calibration, the pooled XGBoost models in native UBJSON and ridge coefficients in JSON, the evaluation report, the frozen holdout predictions and a serving snapshot for the dataset end. `manifest.json` records the SHA-256 of every file, the dataset ID and metrics checksum, all versions, the seed, thread count and dependency versions. The service verifies these at startup and never loads pickle files. `.gitattributes` marks the bundle `-text` so Windows checkouts keep the exact checksummed bytes. An incompatible or missing bundle falls back to the pre-declared ETS default without intervals and reports the reason in `/forecasting/models`.

Rebuild the bundle only with the training script. It runs the development backtest, freezes selection and calibration, fits the serving models, evaluates the final holdout once from the frozen files and writes the serving snapshot. The canonical run measured about 10 minutes of training and holdout evaluation plus a few minutes for the snapshot with four worker processes. Write experiments to a separate directory and pass it to the service with `FORECAST_ARTIFACT_DIR`.

```powershell
uv run --locked python -m scripts.train_forecasting --docs-report
uv run --locked python -m scripts.evaluate_forecasting
uv run --locked python -m scripts.train_forecasting --snapshot-only
uv run --locked python -m scripts.benchmark_forecasting --report docs/forecasting_benchmarks.json
```

`evaluate_forecasting` re-runs the holdout evaluation from the frozen artifacts without refitting selection, calibration or weights. `--snapshot-only` rebuilds the serving snapshot from the existing models. For a quick smoke run use `--fast --output (Join-Path $env:TEMP "vybe-forecast-$([guid]::NewGuid())")`, which trains on the first 16 artists and refuses to overwrite the committed bundle. Other options are `--metrics`, `--threads`, `--workers`, `--seed` and `--skip-holdout`.

## Line endings and checksums

The service refuses to start forecasting or serve data whose bytes differ from the recorded SHA-256 checksums. `.gitattributes` marks `data/synthetic/**` and `artifacts/forecasting/**` as `-text`, so Git never converts their line endings, even with `core.autocrlf=true` on Windows. Do not edit or re-save these files with an editor; regenerate them only with their scripts. A Windows clone of a commit without this rule receives CRLF JSON and fails the checksum check at startup. After pulling the rule, restore the protected files once (this discards local edits to them):

```powershell
Remove-Item -Recurse -Force data/synthetic, artifacts/forecasting
git checkout HEAD -- data/synthetic artifacts/forecasting
```

## Independent synthetic evaluation

`scripts.evaluate_forecasting_independent` applies the frozen 2025-05-30 artifacts to a dataset generated with seed 20261213. It writes the regenerable dataset to the ignored `.evaluation/` workspace and the results to `docs/forecasting_independent_evaluation.json`. It refuses workspaces inside `data/` or `artifacts/` and changes no production file. It is an offline experiment: run it once per protocol version, never to tune. See [forecasting_generalization.md](forecasting_generalization.md).

```powershell
uv run --locked python -m scripts.evaluate_forecasting_independent
```

## Real artist data

Real data is optional and kept outside `data/synthetic`. Import authorized daily CSVs with the bundled collector, then point the service at the export. Without `REAL_DATASET_DIR` the service serves identity metadata only. Keep inputs and exports under the ignored `data/real/` or `private/` folders.

```powershell
uv run --locked python -m vybe_collector import-csv --spec private/import-spec.json --output data/real/bundle
uv run --locked python -m vybe_collector validate --dataset data/real/bundle --for-handoff
$env:REAL_DATASET_DIR = "data/real/bundle"
uv run --locked python -m app
uv run --locked python -m scripts.benchmark_real_artists --dataset-path data/real/bundle
```

The roster under `benchmarks/` comes from `scripts.resolve_real_artist_roster` (Wikidata sitelinks as a visibility proxy, not audience popularity).

## Public-interest data

`data/public_interest` is a committed, checksum-verified pageview snapshot used by `/real/.../public-interest` routes. To refresh it and rerun the benchmark:

```powershell
$env:WIKIMEDIA_CONTACT = "<project contact>"
uv run --locked python -m scripts.collect_pageviews
uv run --locked python -m scripts.benchmark_public_interest
uv run --locked python -m scripts.generate_integration_kit
```

Raw responses are cached under `private/pageview_cache`, so an interrupted run resumes. Cached files are keyed by article and date range.

## Troubleshooting

- If uv is missing from PATH after installation, open a new PowerShell window.
- If Python 3.13 is unavailable, run `uv python install 3.13` and check network access to the Python distribution host if installation fails. The project selects Python 3.13 through `.python-version`.
- If port 8000 is occupied, set `$env:PORT = '8010'`, restart the service, and update the local URLs used by clients. Remove the override afterward with `Remove-Item Env:PORT`.
- If a browser blocks a cross-origin request, compare its request `Origin` header with `CORS_ORIGINS`. The scheme, hostname and port must match.
- If VS Code discovers no tests after syncing, select the project's `.venv` in **Python: Select Interpreter** and refresh its test view.
- If Pytest cannot access its default temporary directory, pass a fresh directory with `uv run --locked pytest -v --basetemp (Join-Path $env:TEMP "vybe-pytest-$([guid]::NewGuid())")` in PowerShell.

## Git workflow

Create a focused feature branch from `main` once an initial commit exists. Run the checks and review `git status --short` before staging. Include the lockfile when dependencies change and update the integration guide if the HTTP contract changes. Open a pull request against `main` after reviewing the diff.
