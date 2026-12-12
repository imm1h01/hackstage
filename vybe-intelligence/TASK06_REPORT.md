# Task 06 — Artist Similarity and Behavioral Intelligence

The backend now serves ranked matches, direct comparisons, methodology and a catalog PCA projection. P0 is complete. P1 includes PCA and opt-in telemetry. Clustering and dynamic time warping are deferred. The catalog and forecasting artifacts are unchanged.

## Mathematical design

- **Behavioral** uses `100 - sqrt(sum(w * (left - right)^2) / sum(w))` on shared finite Trend DNA scores. It requires at least four features and 60% of the configured feature weight. Weights are momentum 10%, acceleration 10%, trend persistence 10%, consistency 20%, virality 15%, engagement 18% and audience loyalty proxy 17%. Correlated growth indicators share a 30% budget. Growth sustainability and anomaly score were omitted because they overlap other coordinates.
- **Trajectory** uses `100 * (0.70 * (Pearson + 1)/2 + 0.30 * exp(-RMSE/0.25))` on paired, mean-centered `log1p` streams. It requires at least five paired days and 75% of the requested window. Constant series yield an unavailable shape. Paired medians report activity levels separately.
- **Hybrid** combines 60% behavioral and 40% trajectory and requires both components. The numerical scores ignore artist identity, metadata, Breakout and Lifecycle. These are included as context on results. Rankings exclude the query artist and unavailable candidates. Equal scores sort by artist ID.
- **PCA** standardizes complete rows at the requested cutoff, weights their columns by the square root of the configured feature weights, and uses the first two singular vectors. The latest 30-day map covers **120 artists** and explains **23.41%** and **18.33%** of weighted variance on its two axes.

All modes use observations through the inclusive cutoff. The cache uses the dataset manifest hash, feature and similarity versions, artist ID, cutoff and window. Private labels remain offline. [Full methodology](docs/similarity.md)

## Actual matches from the synthetic catalog

For **Aven Copperline** (`vybe-001`), hybrid mode, 30 days ending 2025-06-29, all **119** other artists were eligible.

| Artist | ID | Hybrid | Behavioral | Trajectory |
| --- | --- | ---: | ---: | ---: |
| Demi Juniperfall | `vybe-030` | 87.71 | 94.00 | 78.26 |
| Juno Starhollow | `vybe-080` | 87.31 | 93.65 | 77.80 |
| Juno Driftglass | `vybe-074` | 87.15 | 91.30 | 80.92 |

Aven and Demi shared a trend-persistence score of **66.67**, a virality score of **0.00**, and momentum scores of **50.72** and **50.27**. Their consistency scores differed by **12.33 points** (**11.71** and **24.04**). Aven and Juno Starhollow had similar loyalty proxies (**10.77** and **10.73**) and differed in persistence (**66.67** and **83.33**). [Actual match response](integration/examples/similar_artists.json)

## API and integration

| GET path under `/api/v1/intelligence` | Result |
| --- | --- |
| `/artists/{artist_id}/similar` | Ranked and paginated matches, with optional exact genre and country filters |
| `/artists/{artist_id}/similarity/{other_artist_id}` | Pair comparison with comparable features, trajectory evidence and warnings |
| `/similarity/definitions` | Modes, weights, formulas, evidence thresholds and limits |
| `/similarity/map` | PCA coordinates and explained variance for the selected window and cutoff |

The frontend contract is in [OpenAPI](integration/openapi.json), [TypeScript](integration/types.ts), the [integration guide](integration/README.md#artist-similarity) and [examples](integration/examples/). Opt-in `TELEMETRY_ENABLED=true` exposes fixed operation timings and the bounded `similarity_features` cache.

## Measured performance

Local Windows loopback HTTP, latest 30-day window, hybrid mode. The follow-up ran sequentially after pytest. Ranking reused the two artists from the pair request. The PCA call reused ranking features and computed Lifecycle context for the rest of the catalog.

| Operation | First request | Repeat median |
| --- | ---: | ---: |
| Pair comparison | 366.85 ms | 3.81 ms, 5 repeats |
| Catalog ranking, top 3 | 1,489.48 ms | 67.20 ms, 5 repeats |
| PCA map with enriched catalog | 12,422.97 ms | 7.29 ms, 3 repeats |

During the initial verification, the first pair and ranking requests used separate fresh app processes and took 401.06 ms and 3,883.58 ms. The first map call followed the ranking and took 24,712.73 ms while pytest was active.

## Verification

- `uv sync --locked` and `python -m scripts.validate_dataset` passed. The validator confirmed **120 artists**, **21,600 observations**, **180 days per artist**, and all eight offline profile labels. All four canonical SHA-256 values matched Task 05.
- All **20** tracked dataset and forecast files matched HEAD byte for byte. The production artifact loader successfully verified and loaded the compatible bundle, all four XGBoost/ridge pairs, 124,800 frozen holdout predictions and the serving snapshot.
- Ruff lint and format passed across **134 Python files**. Pytest passed **246 tests** (**222 baseline + 24 new**) in **93.75 s**. One existing Starlette/HTTPX deprecation warning remains.
- All four new routes returned 200 and matched the generated examples. HTTP also verified the OpenAPI contract, a historical comparison, 404/422 validation, opt-in telemetry, and existing health, forecast, Breakout and Lifecycle routes. Strict TypeScript compilation passed against the actual HTTP payloads. The temporary servers were stopped.

## Files and remaining limitations

- **Created** `app/intelligence/similarity.py`, `app/api/intelligence/similarity.py`, `app/schemas/similarity.py`, `tests/test_similarity.py`, `docs/similarity.md`, `TASK06_REPORT.md` and `integration/examples/{similar_artists,artist_similarity,similarity_definitions,similarity_map}.json`.
- **Modified** `app/main.py`, `app/core/telemetry.py`, `app/api/intelligence/telemetry.py`, `scripts/generate_integration_kit.py`, `README.md`, `docs/{disclosures,integration,methodology}.md`, `integration/{README.md,openapi.json,types.ts}` and `integration/examples/telemetry_summary.json`.
- Similarity describes synthetic behavioral or stream-shape evidence. The dataset lacks audio and verified fan overlap. PCA is a partial, cutoff-specific projection. First-time catalog queries compute missing feature and lifecycle context, which adds latency.

Suggested commit message `feat: add explainable artist similarity and catalog PCA`. No commit or push was made. Task 07 has not started.
