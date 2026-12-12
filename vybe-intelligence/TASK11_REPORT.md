# Task 11: open real-world data and forecast benchmark

Date: 2026-12-12. P0 is complete on real data. P1 (ListenBrainz) is deferred.

**What is measured:** daily human pageviews of each artist's English Wikipedia article (`public_interest_views`). This is public interest, not listening. Nothing here measures or predicts streams, listeners or saves.

## Data

- Source: Wikimedia Analytics per-article pageviews API, `en.wikipedia`, `all-access`, agent `user`. License CC0 1.0.
- Period: 2026-06-15 to 2026-12-11 (180 completed days).
- 100 of 100 artists, 17,995 of 18,000 artist-days. The 5 unreported days are one niche artist's and stay `null`.
- Snapshot: `data/public_interest/` with provenance, article titles and a SHA-256 checksum.
- Requests ran one at a time, 4 per second at most, with bounded retries and a resumable cache. The User-Agent named the project but **no contact address**. Wikimedia's policy asks for one, so set `WIKIMEDIA_CONTACT` before collecting again.

## Benchmark

Rolling origins with a step of max(horizon, 14) days, up to 6 per artist, at least 60 days of history. Models saw only data up to each origin. Fixed configurations; nothing was tuned on the outcomes. All three models are compared on the same paths. ETS never needed its fallback.

Every cell: 50 requested, resolved, with observations, eligible, forecast and evaluated. No artist was excluded. One niche 30-day origin was skipped for incomplete actuals. No path had a zero denominator.

| Cohort | Days | Model | Paths | WAPE | Macro WAPE | MAE | MASE | Direction |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mainstream | 7 | ETS | 300 | **0.283** | **0.248** | 2042 | 1.92 | 0.50 |
| | | Naive | 300 | 0.290 | 0.255 | 2099 | 1.95 | 0.54 |
| | | Seasonal naive | 300 | 0.314 | 0.289 | 2272 | 2.10 | 0.27 |
| Mainstream | 14 | ETS | 300 | **0.295** | **0.281** | 2072 | 1.84 | 0.43 |
| | | Naive | 300 | 0.298 | 0.283 | 2095 | 1.87 | 0.45 |
| | | Seasonal naive | 300 | 0.415 | 0.379 | 2915 | 2.16 | 0.22 |
| Mainstream | 30 | ETS | 200 | 0.440 | 0.357 | 3221 | 2.43 | 0.44 |
| | | Naive | 200 | 0.426 | 0.351 | 3119 | 2.47 | 0.45 |
| | | Seasonal naive | 200 | **0.327** | **0.295** | 2391 | 2.30 | 0.21 |
| Niche | 7 | ETS | 300 | **0.265** | **0.321** | 19 | 0.99 | 0.44 |
| | | Naive | 300 | 0.286 | 0.384 | 20 | 1.17 | 0.43 |
| | | Seasonal naive | 300 | 0.353 | 0.420 | 25 | 1.27 | 0.17 |
| Niche | 14 | ETS | 300 | **0.413** | **0.383** | 29 | 1.19 | 0.35 |
| | | Naive | 300 | 0.455 | 0.459 | 32 | 1.38 | 0.38 |
| | | Seasonal naive | 300 | 0.419 | 0.454 | 30 | 1.38 | 0.14 |
| Niche | 30 | ETS | 199 | **0.382** | **0.375** | 30 | 1.39 | 0.41 |
| | | Naive | 199 | 0.493 | 0.463 | 39 | 1.73 | 0.44 |
| | | Seasonal naive | 199 | 0.464 | 0.463 | 36 | 1.65 | 0.13 |

Reading the results:

- ETS has the lowest WAPE in five of six cells. It loses clearly to seasonal naive for mainstream artists at 30 days.
- Its margin over naive for mainstream artists is small. No significance test was run.
- Direction (up, flat or down) is weak everywhere, and naive matches or beats ETS in most cells.
- WAPE is an error ratio. `1 - WAPE` is not an accuracy.
- MAE is not comparable across cohorts: median daily views are about 5,554 (mainstream) and 28 (niche).

Cohorts are provisional. They come from Wikipedia-language sitelink counts in a curated pool, which measures encyclopedic visibility, not music consumption, and is related to pageviews.

Outputs: `benchmarks/public_interest_results.json` (with per-artist WAPE), `public_interest_results.csv`, `mainstream_vs_niche_interest.json`.

## API

Four new routes under `/api/v1/intelligence/real` (61 operations to 65): `/public-interest/coverage`, and per artist `/public-interest`, `/public-interest/intelligence`, `/public-interest/forecast`. Existing routes keep their fields; the profile capability map gains two keys.

Momentum, acceleration, consistency and anomalies reuse the existing rules on pageviews and are unvalidated for this metric. Lifecycle stays unavailable because its thresholds were set for stream volumes. Breakout, similarity, market and recommendations are unavailable. XGBoost and synthetic interval calibration are not applied.

## ListenBrainz (deferred)

- `/1/popularity/artist` returns all-time totals only, not a daily history.
- The artist listeners statistic returns top listeners for a range, with user names, not daily counts.
- Daily counts would require processing the full listens dump (246 GB).

No ListenBrainz data is stored.

## Verification

- Pytest: 365 passed (previous baseline 357).
- Ruff lint and format: passed. TypeScript strict compile of `integration/types.ts`: passed.
- Live Wikimedia requests; live loopback server returned a 7-day forecast for all 100 artists, then was stopped.
- `scripts.validate_dataset` passed; `git status` shows no change in `data/synthetic` or `artifacts/`.

## Commands

```powershell
.\.tools\uv.exe run --locked python -m scripts.collect_pageviews
```

```powershell
.\.tools\uv.exe run --locked python -m scripts.benchmark_public_interest
```

## Recommended commit message

The working tree also holds the uncommitted Task 9 and 10 work.

```
Add unified API, real-artist intelligence and pageview benchmark (Tasks 9-11)
```
