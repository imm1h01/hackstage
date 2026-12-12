# VYBE — The Breakout Lab

**Don't follow the next hit. Build it.**

VYBE Intelligence Core is the standalone music intelligence service for VYBE, a HACKSTAGE 2026 project that brings artist discovery, trend analysis and forecasting into a record-label strategy simulator. The VYBE frontend, Simulator and AI Studio run in independent repositories and integrate with Intelligence over HTTP.

## Status

This backend-only service provides a versioned API, configurable CORS, and a reproducible synthetic dataset of 120 fictional artists and 21,600 daily observations across 180 days and eight temporal profiles. The VYBE frontend team owns all product UI and UX.

Trend DNA provides windowed artist features, statistical anomalies, deterministic signals, and data-quality evidence. Historical requests use an inclusive cutoff and support 7, 14, 30, 60 and 90 calendar days. See [Feature engineering](docs/feature_engineering.md) and [Formulas and normalization](docs/methodology.md).

Breakout Intelligence adds descriptive opportunity scores, contribution breakdowns, fragility adjustments, rankings, artist comparison, score history and local sensitivity. See [Breakout scoring](docs/breakout_scoring.md), the [synthetic evaluation report](docs/breakout_evaluation.json), and [local telemetry](docs/telemetry.md).

Trend Lifecycle adds causal artist states and transitions, statistical breaks, separate retrospective regimes, viral events, confirmed peaks, drawdown and recovery. See [Lifecycle methodology](docs/lifecycle.md) and the [offline lifecycle evaluation](docs/lifecycle_evaluation.json).

Predictive Forecasting adds experimental 7, 14 and 30-day forecasts of daily streams and listeners. Candidates are naive and trend baselines, ETS, and pooled ridge and XGBoost models with a pre-declared ETS + XGBoost ensemble. A model is chosen on rolling-origin development backtests and evaluated once on a final holdout. Forecasts carry experimental conformal prediction intervals, and a predictive ranking sits separately from the descriptive Breakout score. Results describe synthetic data only. See [Forecasting](docs/forecasting.md), the [holdout evaluation](docs/forecasting_evaluation.json) and the [benchmarks](docs/forecasting_benchmarks.json). Each forecast and ranking carries additive `reliability` evidence with explicit sample counts and warnings. An offline [independent-seed evaluation](docs/forecasting_generalization.md) applies the frozen artifacts to newly generated trajectories: 7 and 14-day skill transfers, while 30-day skill and the 30-day ranking remain weak.

Artist Similarity adds behavioral and trajectory comparisons, ranked matches with feature evidence, and a PCA catalog map based on synthetic metrics. See [Similarity methodology](docs/similarity.md) and [frontend integration](integration/README.md#artist-similarity).

Market Opportunity Radar adds genre and artist-country cohorts, matched-cohort stream trends, catalog concentration and explainable opportunity scores. See [Market Intelligence](docs/market_intelligence.md).

Strategic Recommendations proposes review and monitoring actions from causal catalog evidence, with structured risks and optional market, similarity and forecast context. See [Recommendation rules](docs/recommendations.md).

Real artists (experimental) have isolated routes under `/api/v1/intelligence/real`: identity search always, streaming histories and forecasts only from an authorized export, and real Wikipedia pageviews (public interest, not listening) with their own forecasts. [Frontend guide](integration/README.md) · [Task 10 report](TASK10_REPORT.md) · [Task 11 report](TASK11_REPORT.md)

Unified Intelligence exposes typed artist profiles with selectable sections, a lightweight catalog overview and runtime capability discovery. [Architecture and endpoint inventory](docs/architecture.md) · [Demo runbook](docs/demo.md) · [Cross-service handoff](integration/CROSS_SERVICE_HANDOFF.md)

| Layer | Technology |
| --- | --- |
| Runtime and dependency management | Python 3.13 and uv |
| API, configuration and serving | FastAPI, Pydantic v2, Pydantic Settings and Uvicorn |
| Data and numerical analysis | Polars and NumPy |
| Forecasting | statsmodels (ETS) and XGBoost, with artifacts in native UBJSON and JSON |
| Local checks and CI | Pytest, HTTPX, Ruff and GitHub Actions |

## Architecture

```mermaid
flowchart LR
    Frontend["VYBE Frontend"] -->|"HTTP / JSON"| API
    Simulator["VYBE Simulator"] -->|"HTTP / JSON"| API
    Studio["VYBE AI Studio"] -->|"HTTP / JSON"| API
    subgraph Core["vybe-intelligence"]
        API["FastAPI /api/v1/intelligence"] --> System["Health and system information"]
        Settings["Pydantic Settings"] --> API
        API --> Docs["Swagger UI, ReDoc and OpenAPI"]
    end
```

## Run locally

Open a terminal at the repository root. Install uv for your operating system if needed, then let it install Python 3.13 and restore the lockfile. [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/)

```sh
uv python install 3.13
uv sync --locked
uv run --locked python -m app
```

On Windows PowerShell, use the same commands. To create a local configuration file, run this once and edit the values you need.

```powershell
Copy-Item .env.example .env
uv run --locked python -m app
```

The server binds to `127.0.0.1:8000` by default. Stop it with **Ctrl+C**. After setup, the API and its documentation work locally without internet access.

## API

The default base URL for teammates is `http://localhost:8000/api/v1/intelligence`.

| Request | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/intelligence/health` | Liveness, service name and version |
| GET | `/api/v1/intelligence/system/info` | Environment and enabled capabilities |
| GET | `/api/v1/intelligence/artists` | Filter and page through fictional artists |
| GET | `/api/v1/intelligence/artists/{artist_id}` | Public artist profile |
| GET | `/api/v1/intelligence/artists/{artist_id}/history` | Page through daily metrics |
| GET | `/api/v1/intelligence/artists/{artist_id}/features` | Browse individual indicators |
| GET | `/api/v1/intelligence/artists/{artist_id}/trend-dna` | Get a feature profile and signals |
| GET | `/api/v1/intelligence/artists/{artist_id}/signals` | Read deterministic observations |
| GET | `/api/v1/intelligence/artists/{artist_id}/anomalies` | Read dated stream deviations |
| GET | `/api/v1/intelligence/features/definitions` | Inspect units, methods and score directions |
| GET | `/api/v1/intelligence/features/summary` | Filter and page through profiles |
| GET | `/api/v1/intelligence/artists/{artist_id}/breakout` | Score, contributions, fragility, risks and coverage |
| GET | `/api/v1/intelligence/artists/{artist_id}/breakout/history` | Sample historical score points |
| GET | `/api/v1/intelligence/artists/{artist_id}/breakout/sensitivity` | Adjust individual inputs and compare score differences |
| GET | `/api/v1/intelligence/artists/compare` | Compare two to five artists |
| GET | `/api/v1/intelligence/rankings/breakout` | Paginated breakout leaderboard |
| GET | `/api/v1/intelligence/rankings/momentum` | Paginated momentum leaderboard |
| GET | `/api/v1/intelligence/scoring/definitions` | Weights, score formulas and category bands |
| GET | `/api/v1/intelligence/telemetry/summary` | Local diagnostics when enabled |
| GET | `/api/v1/intelligence/artists/{artist_id}/lifecycle` | Current or historical lifecycle profile |
| GET | `/api/v1/intelligence/artists/{artist_id}/lifecycle/history` | Sampled causal timeline |
| GET | `/api/v1/intelligence/artists/{artist_id}/lifecycle/transitions` | Confirmed artist transitions |
| GET | `/api/v1/intelligence/artists/{artist_id}/change-points` | Sequential or retrospective changes |
| GET | `/api/v1/intelligence/artists/{artist_id}/regimes` | Statistical activity segments |
| GET | `/api/v1/intelligence/artists/{artist_id}/viral-events` | Positive bursts and observed post-peak behavior |
| GET | `/api/v1/intelligence/lifecycle/definitions` | Version, rules and thresholds |
| GET | `/api/v1/intelligence/lifecycle/summary` | Filtered state distribution and discovery lists |
| GET | `/api/v1/intelligence/lifecycle/transitions` | Paginated transition feed |
| GET | `/api/v1/intelligence/artists/{artist_id}/forecast` | Experimental forecast with intervals and model metadata |
| GET | `/api/v1/intelligence/artists/{artist_id}/forecast/evaluation` | Frozen holdout forecasts against observed values |
| GET | `/api/v1/intelligence/rankings/predictive-breakout` | Artists ordered by forecast growth |
| GET | `/api/v1/intelligence/forecasting/models` | Models, artifacts and snapshot status |
| GET | `/api/v1/intelligence/forecasting/leaderboard` | Measured development or holdout metrics |
| GET | `/api/v1/intelligence/forecasting/definitions` | Versions, split, formulas and limitations |
| GET | `/api/v1/intelligence/artists/{artist_id}/similar` | Filter and page through explainable similar artists |
| GET | `/api/v1/intelligence/artists/{artist_id}/similarity/{other_artist_id}` | Compare scores, coverage, and feature and trajectory evidence |
| GET | `/api/v1/intelligence/similarity/definitions` | Read modes, thresholds and score semantics |
| GET | `/api/v1/intelligence/similarity/map` | Retrieve the 2D PCA catalog projection |
| GET | `/api/v1/intelligence/market/genres` | Page through primary-genre catalog statistics |
| GET | `/api/v1/intelligence/market/genres/{genre}` | Inspect a genre cohort and its lifecycle distribution |
| GET | `/api/v1/intelligence/market/countries` | Page through artist-country catalog cohorts |
| GET | `/api/v1/intelligence/market/trends` | Retrieve daily observed and comparable stream series |
| GET | `/api/v1/intelligence/market/opportunities` | Rank genre cohorts with score contributions and risks |
| GET | `/api/v1/intelligence/market/definitions` | Read metrics, capabilities and score methodology |
| GET | `/api/v1/intelligence/artists/{artist_id}/recommendations` | Review prioritized actions, evidence and risks |
| GET | `/api/v1/intelligence/recommendations/definitions` | Read recommendation rules, thresholds and limitations |
| GET | `/api/v1/intelligence/artists/{artist_id}/intelligence` | Retrieve an artist profile with explicit section availability |
| GET | `/api/v1/intelligence/catalog/overview` | Read catalog activity and optional leaderboards |
| GET | `/api/v1/intelligence/system/capabilities` | Discover dataset, forecast artifact and module readiness |
| GET | `/api/v1/intelligence/forecasting/summary` | Catalog forecast coverage and growth distribution |
| GET | `/api/v1/intelligence/dataset/summary` | Dataset dimensions and provenance |
| GET | `/api/v1/intelligence/exports/artists.json` | Full public roster with provenance |
| GET | `/api/v1/intelligence/exports/metrics.csv` | All public daily observations |
| GET | `/docs` | Swagger UI |
| GET | `/redoc` | ReDoc |
| GET | `/openapi.json` | OpenAPI contract |

**Health**

```json
{
  "status": "ok",
  "service": "VYBE Intelligence Core",
  "version": "0.1.0"
}
```

**System information**

```json
{
  "name": "VYBE Intelligence Core",
  "version": "0.1.0",
  "environment": "development",
  "modules": ["artist_dataset"],
  "data_mode": "synthetic"
}
```

Set `VYBE_INTELLIGENCE_BASE_URL` in the consuming service. Browser clients outside the default list must also be added to this service's `CORS_ORIGINS` JSON array. Start with the [frontend integration kit](integration/README.md) for generated examples, TypeScript interfaces, and local or trusted-LAN access.

## Verify changes

```sh
uv sync --locked
uv run --locked python -m scripts.validate_dataset
uv run --locked python -m scripts.evaluate_features --window-days 90
uv run --locked python -m scripts.evaluate_breakout
uv run --locked python -m scripts.benchmark_breakout
uv run --locked python -m scripts.evaluate_lifecycle
uv run --locked python -m scripts.benchmark_lifecycle
uv run --locked python -m scripts.evaluate_forecasting
uv run --locked python -m scripts.evaluate_forecasting_independent
uv run --locked python -m scripts.benchmark_forecasting
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -v
```

The CI workflow runs these checks on pushes to `main` and on pull requests. The [development guide](docs/development.md) covers configuration and troubleshooting. VS Code users can run the examples in [requests/intelligence.http](requests/intelligence.http) with REST Client.

## Roadmap and data transparency

The committed data is entirely synthetic. The API labels each dataset response and export with its provenance. Behavior profiles are stored separately for evaluation. See the [development guide](docs/development.md) to reproduce and validate the dataset and the [disclosures](docs/disclosures.md) for sourcing details.
