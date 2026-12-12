# Integrate with VYBE Intelligence

The Intelligence service listens on port **8000** by default. Configure `VYBE_INTELLIGENCE_BASE_URL=http://localhost:8000/api/v1/intelligence` in each consuming service and append the endpoint path. Browser apps can expose this public URL through their framework's client configuration, such as `NEXT_PUBLIC_VYBE_INTELLIGENCE_BASE_URL` in Next.js.

| Local service | Port |
| --- | ---: |
| VYBE Frontend | 3000 |
| Intelligence API | 8000 |
| Simulator API | 8001 |
| AI Studio API | 8002 |

`127.0.0.1` is suitable for local development. In a container, set `HOST=0.0.0.0` when the service needs to accept connections on its container interfaces. Point other containers at the appropriate service hostname, for example `http://vybe-intelligence:8000/api/v1/intelligence` when that DNS name exists. Browser code uses a host URL reachable from the browser.

## HTTP contracts

Paths in this table are relative to the configured Intelligence base URL. Successful responses are JSON unless the endpoint specifies CSV.

| Method and path | Response fields |
| --- | --- |
| `GET /health` | `status` (literal `ok`), `service` (string), `version` (string) |
| `GET /system/info` | Service identity and capabilities. `data_mode` is `synthetic` or `not_configured`. |
| `GET /artists` | Paginated roster with `q`, `genre`, and `country` filters |
| `GET /artists/{artist_id}` | Artist profile and provenance |
| `GET /artists/{artist_id}/history` | Paginated metrics with inclusive `start_date` and `end_date` filters |
| `GET /artists/{artist_id}/features` | Twelve feature entries with raw values, scores and coverage |
| `GET /artists/{artist_id}/trend-dna` | Feature profile with deterministic signals |
| `GET /artists/{artist_id}/signals` | Signal IDs, severity and calculated supporting values |
| `GET /artists/{artist_id}/anomalies` | Dated stream deviations with baseline evidence and provenance |
| `GET /features/definitions` | Versioned definitions, input requirements and score directions |
| `GET /features/summary` | Page of profiles with `genre` and `market` filters |
| `GET /artists/{artist_id}/breakout` | Explainable score, fragility, risk and coverage |
| `GET /artists/{artist_id}/breakout/history` | Bounded series of historical scores |
| `GET /artists/{artist_id}/breakout/sensitivity` | Local input changes and resulting differences |
| `GET /artists/compare` | Two to five profiles on shared analytical inputs |
| `GET /rankings/breakout`, `GET /rankings/momentum` | Leaderboards with cohort counts and exclusions |
| `GET /scoring/definitions` | Exact weights, method version and category bands |
| `GET /telemetry/summary` | Opt-in technical diagnostics |
| `GET /artists/{artist_id}/lifecycle` | Lifecycle state, evidence, peaks, drawdown and recovery |
| `GET /artists/{artist_id}/lifecycle/history` | Causal sampled timeline |
| `GET /artists/{artist_id}/lifecycle/transitions` | Confirmed chronological transitions |
| `GET /artists/{artist_id}/change-points` | Detected changes with onset and detection dates |
| `GET /artists/{artist_id}/regimes` | Disjoint statistical activity segments |
| `GET /artists/{artist_id}/viral-events` | Positive bursts, retention and eligible decay fits |
| `GET /lifecycle/definitions` | Versioned lifecycle definitions and thresholds |
| `GET /lifecycle/summary`, `GET /lifecycle/transitions` | Cohort distribution, discovery lists and transition feed |
| `GET /artists/{artist_id}/forecast` | Experimental 7/14/30-day forecast of daily streams or listeners with intervals, model selection and provenance |
| `GET /artists/{artist_id}/forecast/evaluation` | Retrospective frozen holdout forecasts next to observed values |
| `GET /rankings/predictive-breakout` | Artists ordered by forecast end-block growth, with the descriptive Breakout score alongside |
| `GET /forecasting/models` | Model catalog, artifact checksums, serving snapshot status and dependencies |
| `GET /forecasting/leaderboard` | Measured development or final-holdout metrics per model |
| `GET /forecasting/definitions` | Versions, split dates, formulas, feature groups and limitations |
| `GET /artists/{artist_id}/similar` | Ranked similar artists with filters, pagination and explanations |
| `GET /artists/{artist_id}/similarity/{other_artist_id}` | Point-in-time comparison with component scores and feature differences |
| `GET /similarity/definitions` | Similarity methodology, thresholds and limitations |
| `GET /similarity/map` | PCA coordinates and explained variance |
| `GET /market/genres` | Paginated primary-genre catalog statistics |
| `GET /market/genres/{genre}` | Genre details with causal lifecycle counts |
| `GET /market/countries` | Artist-country catalog cohorts |
| `GET /market/trends` | Daily observed and comparable cohort streams |
| `GET /market/opportunities` | Ranked genre scores, contributions and signals |
| `GET /market/definitions` | Supported metrics, thresholds, score and limitations |
| `GET /artists/{artist_id}/recommendations` | Prioritized decisions to investigate, evidence and linked risks |
| `GET /recommendations/definitions` | Versioned criteria, priority policy and limitations |
| `GET /artists/{artist_id}/intelligence` | Artist profile with typed, selectively computed sections |
| `GET /catalog/overview` | Catalog activity, roster counts and optional ranking or lifecycle context |
| `GET /system/capabilities` | Modules, supported configurations and runtime readiness |
| `GET /forecasting/summary` | Catalog forecast coverage, models used and growth distribution |
| `GET /dataset/summary` | Provenance, dimensions and date range |
| `GET /exports/artists.json` | Complete roster with provenance |
| `GET /exports/metrics.csv` | Complete observations with provenance columns |

Use health for process liveness. `modules` includes `artist_dataset` when the service loaded the data. The [frontend integration kit](../integration/README.md) contains request examples, error behavior, TypeScript types and trusted-network setup.

Swagger UI, ReDoc and the OpenAPI contract sit at the server root under [`/docs`](http://localhost:8000/docs), [`/redoc`](http://localhost:8000/redoc) and [`/openapi.json`](http://localhost:8000/openapi.json).

The analytic routes accept `window_days` (7, 14, 30, 60 or 90, default 30). For a single cutoff, supply an inclusive ISO `as_of` date. The feature summary route also accepts `limit` (1–50, default 10), zero-based `offset`, and case-insensitive exact `genre` and `market` filters. Market is the artist's catalog country. For frontend handling of null scores and warnings, see the [integration kit](../integration/README.md).

For artist comparison send repeated `artist_ids` parameters. Each historical point uses its own date as cutoff. The history endpoint accepts required `start_date` and `end_date` with optional `interval_days`. The ranking routes accept `limit`, `offset`, `genre`, `country`, `market` and `min_feature_coverage`. See [Breakout scoring](breakout_scoring.md) for coverage, exclusions and score reconciliation.

Lifecycle accepts `metric=streams` or `metric=listeners`. The lifecycle history uses `end_date` as its outer cutoff. For change points and regimes, request `analysis_mode=point_in_time` or `retrospective` explicitly when matching views. Lifecycle summary and the transition feed support state, genre and country filters. [Lifecycle API examples and interpretation](../integration/README.md)

Forecasting accepts `metric=streams|listeners`, `horizon_days=7|14|30`, `interval_level=80|95` and an inclusive `as_of`. Forecast values are predictions on synthetic data. Intervals are experimental prediction intervals, and listener totals are null because daily listeners are not additive. The predictive ranking is separate from the descriptive Breakout score. See [Forecasting](forecasting.md) for the method and measured results and the [integration kit](../integration/README.md) for frontend handling.

## Forecast reliability

Forecast and predictive-ranking responses include a `reliability` object (version `forecast-reliability-1.0.0`). It separates input completeness, historical accuracy, interval calibration and ranking evidence, each with sample counts and an explicit `unavailable_reason`. Holdout evidence is withheld for `as_of` dates before the last holdout target. Display guidance is in [integration/README.md](../integration/README.md#reliability-metadata-and-display-guidance), and the warning rules are in `/forecasting/definitions` (`reliability_rules`).

## Similarity

Behavioral, trajectory and hybrid modes use synthetic observations through the requested inclusive `as_of`. For card and comparison views, use `similarity` for component scores, evidence coverage and warnings. For a scatter plot, use the PCA projection at one cutoff and window. See the [frontend contract](../integration/README.md#artist-similarity) and [methodology](similarity.md).

## Market Opportunity Radar

Market responses describe the synthetic catalog at an inclusive cutoff. Use `comparable_streams` for like-for-like trend lines, `catalog_concentration` for shares and HHI, and `opportunity_score.contributions` with `signals` for cohort ranking. Artist country is roster metadata. [Frontend contract](../integration/README.md#market-opportunity-radar)

## Strategic recommendations

The frontend, AI Studio and simulator share the recommendation contract. Use `suggested_action.code` as a decision identifier, retain the evidence source and cutoff, and carry the `risks` even when filtering the displayed actions. [Cross-service contract and examples](../integration/README.md#strategic-recommendations)

## Unified intelligence

Request the core artist profile first, then use repeated `include` parameters for the sections needed by each view. All sections share one dataset revision and inclusive cutoff. Forecast uses streams and the requested horizon and interval. The recommendation engine retains its fixed 14-day, 80% snapshot policy. [Cross-service handoff](../integration/CROSS_SERVICE_HANDOFF.md)

## CORS

The default allowed browser origins are `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:8501` and `http://127.0.0.1:8501`. Replacing the list in `.env` replaces all defaults. Use a JSON array of explicit origins including their scheme and port as applicable. Leave off paths and trailing slashes.

```dotenv
CORS_ORIGINS=["http://localhost:3000","https://vybe.example"]
```

Browser clients can issue cross-origin GET requests from these origins. CORS is enforced by browsers. Server-to-server HTTPX or Node.js requests do not need an origin entry.

## JavaScript fetch

This example runs in Node.js or a Next.js server component. For a Next.js client component, read the corresponding `NEXT_PUBLIC_` variable instead.

```javascript
const baseUrl = (
  process.env.VYBE_INTELLIGENCE_BASE_URL ??
  "http://localhost:8000/api/v1/intelligence"
).replace(/\/+$/, "");

const response = await fetch(`${baseUrl}/system/info`, {
  headers: { Accept: "application/json" },
  signal: AbortSignal.timeout(3000),
});
if (!response.ok) {
  throw new Error(`Intelligence API returned HTTP ${response.status}`);
}

const system = await response.json();
console.log(system.name, system.environment);
```

## Python HTTPX

```python
import os

import httpx

base_url = os.getenv(
    "VYBE_INTELLIGENCE_BASE_URL",
    "http://localhost:8000/api/v1/intelligence",
).rstrip("/")

with httpx.Client(timeout=3.0) as client:
    response = client.get(f"{base_url}/health", headers={"Accept": "application/json"})
    response.raise_for_status()
    health = response.json()

print(health["status"], health["version"])
```

## API versioning

The `v1` segment identifies the HTTP contract. `APP_VERSION` identifies the software release. Document compatible additions under v1, and publish breaking contract changes under a new API prefix after coordinating migration with consumers. If `API_PREFIX` changes for an environment, update that environment's client base URLs and REST Client settings together.
