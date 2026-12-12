# VYBE Intelligence Core — Backend handoff

The standalone backend is ready for local preliminary judging. It exposes **53 versioned GET operations** and passed **328 tests** on the local Windows checkout. No other VYBE service was exercised end to end. [Task 09 engineering report](TASK09_REPORT.md)

## What ships

| Area | Capability |
|---|---|
| Dataset | Reproducible synthetic roster of **120 artists**, **21,600 daily observations**, 180 days from **2025-01-01 to 2025-06-29**, seed **20261212**, public JSON/CSV routes and separate private labels |
| Descriptive analytics | Trend DNA, anomaly detection, Breakout, ranking, comparison and sensitivity |
| Temporal analytics | Causal lifecycle states and transitions, structural changes, viral events, recovery and labeled retrospective regimes |
| Predictive analytics | Experimental forecasts at **7, 14 and 30 days**, **80% and 95%** intervals, model evaluation and point-in-time reliability |
| Context and strategy | Behavioral and trajectory similarity, PCA, market cohort intelligence and **19** deterministic recommendation rules |
| Delivery | Selectable artist intelligence, catalog overview, capabilities, Swagger, ReDoc, OpenAPI and optional telemetry |

The profile places stable artist and dataset identity alongside the effective cutoff and ten typed section slots. Each slot contains `status`, `reason` and nullable `data`. Default slots compute activity, Trend DNA, Breakout and Lifecycle. The optional profile sections cover signals, anomalies, forecast, similarity, market context and recommendations. See the [complete API inventory](docs/architecture.md), [HTTP and frontend guide](integration/README.md) and [cross-service handoff](integration/CROSS_SERVICE_HANDOFF.md).

## Start the backend

```powershell
uv sync --locked
uv run --locked python -m app
```

In the Desktop checkout with vendored uv and Python:

```powershell
cd 'C:\Users\matte\Desktop\vybe-intelligence'
$env:UV_PYTHON_INSTALL_DIR = (Resolve-Path .tools\python).Path
.\.tools\uv.exe sync --locked
.\.tools\uv.exe run --locked python -m app
```

Default API base is `http://127.0.0.1:8000/api/v1/intelligence`. Use `PORT` for an alternative port and `TELEMETRY_ENABLED=true` to opt into diagnostics. `DATASET_DIR` defaults to `data/synthetic` and `FORECAST_ARTIFACT_DIR` defaults to `artifacts/forecasting`. For teammate access, use the backend machine's trusted LAN address with exact frontend CORS origins. Public deployment requires a separate security review. [Configuration](docs/development.md)

```powershell
uv run --locked python -m scripts.validate_dataset
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -v
uv run --locked python -m scripts.warmup_demo --base-url http://127.0.0.1:8000/api/v1/intelligence
```

On Windows, if pytest cannot create its default temp directory, append `--basetemp (Join-Path $env:TEMP ('vybe-pytest-' + [guid]::NewGuid()))`. Use the vendored executable in place of `uv` if needed. [Demo request sequences](docs/demo.md) · [QA and benchmarks](TASK09_REPORT.md)

## Verified performance and forecasting

Default and full unified profiles measured **131.45 ms** and **691.93 ms** on their first sequential requests, with median repeats **2.51 ms** and **2.25 ms**. The core catalog overview measured **2.39 ms** on its first request after prior shared work. Extended warm-up served 11 successes and populated the same server's cache.

The selected ETS/XGBoost ensemble has canonical streams WAPE of **10.0%, 11.3%, 13.8%** and independent-seed WAPE of **10.4%, 11.6%, 13.8%** at the three horizons. The independent 7-day streams MASE is **1.069**, versus **1.698** for naive. These results describe synthetic data from one generator family. At 30 days, validation is based on one origin, breakout ranking evidence is weak and prediction bands can be wide. [Canonical](docs/forecasting_evaluation.json) · [Independent](docs/forecasting_generalization.md)

## Reproducibility and boundaries

The before/after audit matched 23 protected paths, and all 13 forecast artifact checksums passed. Runtime dependencies are FastAPI, NumPy, Polars, Pydantic, Pydantic Settings, statsmodels, Uvicorn and XGBoost. Development verification uses HTTPX, pytest and Ruff with dependencies locked by uv. AI assistance and bundled documentation licenses are recorded in [disclosures](docs/disclosures.md).

Frontend, AI Studio and simulator contracts were verified against real Intelligence HTTP responses and strict TypeScript. Full platform integration, public deployment, authorized real artist ingestion, unified file export and further predictive validation are deferred. The real-data handoff requires stable IDs, verified usage rights, per-metric provenance, consistent units and calendar, explicit missingness and isolated dataset revisions. [Collector contract](integration/data_contract.json)

Suggested commit `feat: unify artist intelligence and finalize cross-service handoff`.
