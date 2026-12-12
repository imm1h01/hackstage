# VYBE Intelligence architecture

The service is a standalone FastAPI backend. Other VYBE repositories consume documented HTTP responses. The application loads and verifies one public dataset snapshot at startup, shares it and bounded caches across analytical services, and assembles typed results at an inclusive cutoff.

```mermaid
flowchart LR
    Clients["Frontend, AI Studio, Simulator"] --> API["FastAPI and OpenAPI"]
    API --> Unified["Unified profiles and catalog overview"]
    API --> Modules["Standalone analytical endpoints"]
    Unified --> Modules
    Modules --> Snapshot["Validated artist roster and daily observations"]
    Modules --> Artifacts["Revision-bound forecast models and snapshots"]
    API --> Telemetry["Optional local aggregate telemetry"]
```

The diagram's module link means shared calls within the process. Unified requests perform no internal HTTP requests.

| Module | Responsibility |
|---|---|
| Dataset and export | Public synthetic artist roster, historical daily observations, manifest validation, JSON and CSV delivery |
| Trend DNA | Causal trailing indicators, anomaly evidence, deterministic signals and data quality |
| Breakout | Descriptive weighted opportunity score, fragility adjustment, rankings, comparison and sensitivity |
| Lifecycle | Causal states and transitions, sequential change points, viral events, drawdown and recovery, plus separately labeled retrospective segmentation |
| Forecasting | Frozen XGBoost and ridge artifacts, ETS, selected 50/50 ETS–XGBoost ensemble, snapshot serving, intervals and time-gated reliability |
| Similarity | Behavioral, aligned trajectory and hybrid ranking and pair comparison, plus behavioral PCA |
| Market Radar | Comparable-cohort growth, stream concentration, primary genre and artist-country context |
| Recommendations | Versioned deterministic review actions and preserved conflicting evidence |
| Unified delivery | One cutoff, section selection, stable typed availability, concise observations and optional analytical sections |
| System and telemetry | Liveness, runtime capability flags and optional bounded route, timing and cache aggregates |

Unified profiles cache up to 96 responses per app instance using dataset revision, methodology versions, artist, cutoff, window, forecast horizon, interval level and selected sections. The catalog overview reuses the bounded Market stream grid. Catalog lifecycle, genre ranking and Breakout leaders are opt-in. The API executes no full predictive ranking or catalog-wide strategy job on a unified request. Cached work stays in the server process that served it.

Expected unavailable module states preserve the rest of the response. Nullable data and reason codes distinguish skipped, unavailable and insufficient evidence. Unexpected exceptions remain server errors. Default debug mode is disabled. Capabilities report snapshot and artifact readiness separately from the service's liveness.

The complete route list follows the generated OpenAPI contract. Swagger, ReDoc, the OpenAPI JSON and bundled documentation assets are infrastructure routes outside that versioned API count.

## Versioned API inventory

**53 GET operations** under `/api/v1/intelligence`.

### System

- `GET /health`
- `GET /system/info`

### Breakout Intelligence

- `GET /scoring/definitions`
- `GET /artists/compare`
- `GET /artists/{artist_id}/breakout`
- `GET /artists/{artist_id}/breakout/history`
- `GET /artists/{artist_id}/breakout/sensitivity`
- `GET /rankings/breakout`
- `GET /rankings/momentum`

### Synthetic dataset

- `GET /artists`
- `GET /artists/{artist_id}`
- `GET /artists/{artist_id}/history`
- `GET /dataset/summary`
- `GET /exports/artists.json`
- `GET /exports/metrics.csv`

### Trend DNA

- `GET /artists/{artist_id}/features`
- `GET /artists/{artist_id}/trend-dna`
- `GET /artists/{artist_id}/signals`
- `GET /artists/{artist_id}/anomalies`
- `GET /features/definitions`
- `GET /features/summary`

### Trend lifecycle

- `GET /lifecycle/definitions`
- `GET /artists/{artist_id}/lifecycle`
- `GET /artists/{artist_id}/lifecycle/history`
- `GET /artists/{artist_id}/lifecycle/transitions`
- `GET /artists/{artist_id}/change-points`
- `GET /artists/{artist_id}/regimes`
- `GET /artists/{artist_id}/viral-events`
- `GET /lifecycle/summary`
- `GET /lifecycle/transitions`

### Predictive Forecasting

- `GET /forecasting/definitions`
- `GET /forecasting/models`
- `GET /forecasting/leaderboard`
- `GET /forecasting/summary`
- `GET /rankings/predictive-breakout`
- `GET /artists/{artist_id}/forecast`
- `GET /artists/{artist_id}/forecast/evaluation`

### Artist Similarity

- `GET /similarity/definitions`
- `GET /artists/{artist_id}/similar`
- `GET /artists/{artist_id}/similarity/{other_artist_id}`
- `GET /similarity/map`

### Market Opportunity Radar

- `GET /market/definitions`
- `GET /market/genres`
- `GET /market/countries`
- `GET /market/genres/{genre}`
- `GET /market/trends`
- `GET /market/opportunities`

### Strategic Recommendations

- `GET /recommendations/definitions`
- `GET /artists/{artist_id}/recommendations`

### Unified Intelligence

- `GET /artists/{artist_id}/intelligence`
- `GET /catalog/overview`
- `GET /system/capabilities`

### Technical diagnostics

- `GET /telemetry/summary`
