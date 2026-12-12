# VYBE Intelligence handoff

The versioned base URL is `http://127.0.0.1:8000/api/v1/intelligence` for same-machine development. Configure each consumer with the actual base URL for its environment. A browser or process on another computer uses the Intelligence host's trusted LAN address, with the matching browser origin in `CORS_ORIGINS`. [Development setup](../docs/development.md)

## Frontend

1. Read `/health` for liveness and `/system/capabilities` for dataset, artifact and snapshot readiness.
2. Read `/catalog/overview` for genre and artist-country counts, dataset period and comparable stream activity. Add repeated `include=breakout`, `include=market` or `include=lifecycle` for catalog-level detail.
3. Use `/artists` for roster pagination and `/artists/{artist_id}/intelligence` for the core artist profile. Request a second profile with the appropriate section selected when the user opens a detailed card.
4. Plot `sections.forecast.data.forecast_points` with dates, predicted values and nullable bounds. Display `reliability.reliability_warnings`, the interval level and the evidence timing. A historical projection can be available while its evaluation or intervals are unavailable.
5. Use `include=similarity` for the top five hybrid matches, and `/similarity/map` for the separate PCA view. Use `/market/trends?genre=Jazz` and `points[].comparable_streams` for a matched-cohort chart. Use `include=market` for a primary-genre card and `include=recommendations` for structured actions and risks.

```ts
import type { ArtistIntelligence } from "./types";

const query = new URLSearchParams([
  ["include", "activity"],
  ["include", "forecast"],
  ["horizon_days", "14"],
  ["interval_level", "80"],
]);
const response = await fetch(`${INTELLIGENCE_API_BASE_URL}/artists/vybe-016/intelligence?${query}`);
if (!response.ok) throw new Error(`Intelligence API returned ${response.status}`);
const profile: ArtistIntelligence = await response.json();
const chart = profile.sections.forecast.status === "available"
  ? profile.sections.forecast.data?.forecast_points
  : undefined;
```

Use the section status to distinguish lazy loading, no data and insufficient evidence. Read `reason` and keep successful sections visible for a partial response. Null measurements require an empty state. A 404 means an unknown artist, a 422 means invalid query syntax or values, a 400 means `full` was combined with other sections, and a 503 means the dataset is unconfigured.

## AI Studio

Request `trend_dna`, `breakout`, `lifecycle`, `recommendations` and, when needed, `forecast`, `similarity` or `market`. Use `artist_id`, `dataset_id`, `dataset_revision`, `provenance` and `as_of` to validate identity and cutoff. Read `recommendations.data.observed_evidence` and `forecast_evidence` separately. Use `items[].suggested_action.code`, required conditions, related IDs, assumptions, and the independent `risks` array to ground creative strategies. Cite a numerical value only when the corresponding typed evidence contains it.

## Simulator

Use the same identity and cutoff fields, `activity.data.latest_observed_streams` and `average_daily_observed_streams` for initial activity, `breakout.data.final_score` and fragility fields for descriptive scoring, and `lifecycle.data.current_state` for causal state. Map recommendation action codes to possible player decisions. Keep modeled scenario effects and their assumptions separate from historical observations and experimental forecast evidence.

```python
import os
import httpx

base = os.environ.get(
    "INTELLIGENCE_API_BASE_URL", "http://127.0.0.1:8000/api/v1/intelligence"
).rstrip("/")
response = httpx.get(
    f"{base}/artists/vybe-016/intelligence",
    params=[("include", name) for name in ("activity", "breakout", "lifecycle", "recommendations")],
    timeout=15.0,
)
response.raise_for_status()
profile = response.json()
actions = profile["sections"]["recommendations"]["data"]
```

## Real data collector

Use the [proposed input contract](data_contract.json) for handoff review. It separates required stable provider-scoped IDs, names, per-artist calendar days and streams from optional genre, artist country, listeners and saves. Include provider, source reference, collection timestamp and timezone, measurement definition, immutable revision and a rights reference with explicitly permitted display, redistribution, analytics, training and serving uses as applicable. A rate definition and date grain must agree across the observations being compared.

Use nonnegative integral counts. An explicit zero is a measured zero. Null and missing days indicate unknown values. Require unique artist IDs, a unique artist/date observation and an artist record for each observation. Only enable a ratio when matching metric definitions and usable denominators are available. Trend DNA exposes 7–90-day windows. Feature gates and market cohort coverage determine what can be computed. The canonical synthetic forecast uses 180 days and revision-bound trained artifacts; future authorized real data needs separate compatibility and validation.

The real-data adapter is implemented (`/real/...` routes, `REAL_DATASET_DIR`); no authorized real history has been delivered yet, so streaming routes hold identity only. Separate `/public-interest` routes serve real Wikipedia pageviews, which are not listening data. Preserve dataset isolation and external IDs, validate metric provenance and coverage, and version any adapter that changes data semantics. Private synthetic profile labels are outside this handoff.
