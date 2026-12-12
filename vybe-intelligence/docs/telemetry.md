# Local telemetry

Set `TELEMETRY_ENABLED=true` and start the backend on loopback. `GET /api/v1/intelligence/telemetry/summary` returns JSON. It responds with HTTP 404 by default. Configure `HOST` as `127.0.0.1` for local inspection.

```powershell
$env:TELEMETRY_ENABLED = 'true'
uv run --locked python -m app
```

In another terminal:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/intelligence/telemetry/summary'
```

The app registry aggregates HTTP counts, mean and maximum latency to response headers, and errors at status 400 or above. The summary route is excluded from counts. Route labels use the matched template and group unmatched requests together. Access events contain that template, status, and duration. Uvicorn's raw access log is disabled in the application launcher.

Timing uses a monotonic clock. Uncached Trend DNA counts actual feature builds, and uncached breakout counts score builds including any Trend DNA cache lookup or calculation. Ranking, history and sensitivity durations include their cache lookups. Each cache reports measured hits, misses, hit rate and capacity. Dataset timing spans public snapshot load and validation, with null duration when no dataset is configured. Uptime begins when the registry initializes after loading the snapshot.

Aggregates are isolated per application instance. Latency uses constant-storage counters and sums. There are no retained per-request samples or latency percentiles in the diagnostic response. Benchmarks report sample percentiles separately. JSON and structured local logs provide the monitoring interface.

Lifecycle adds `lifecycle`, `lifecycle_history`, `lifecycle_change_points`, `lifecycle_segmentation` and `lifecycle_aggregation` durations. The timeline and segmentation caches report hits independently. `lifecycle_outcomes` counts newly calculated classified or unavailable timelines and exceptions during their calculation. Cache hits reuse the result without incrementing those outcomes. Route templates and fixed operation names bound metric labels.

Forecasting adds `forecast` (a newly calculated forecast, including fallbacks), `forecast_inference` (live feature building and model inference, excluding snapshot replays) and `forecast_ranking` durations. `forecast_outcomes` counts newly calculated forecasts as `selected_model`, `a_priori_default`, `fallback`, `unavailable` or `error`; cache hits do not increment it. The `forecast` cache reports hits and misses of the bounded in-process forecast cache. The `forecast_snapshot` entry counts calculations answered from the precomputed dataset-end snapshot (hits) against those computed live (misses), with the snapshot size as entries and capacity. `forecast_artifact_status` is `available`, `missing`, `incompatible` or `not_configured`, `forecast_artifact_load_ms` is the measured bundle load and checksum time at startup, and `active_forecast_models` lists the versioned models selected in the loaded artifacts. Labels remain route templates and fixed operation names; artist IDs, cutoffs and query strings never become labels.
