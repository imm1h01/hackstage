# Task 07 — Market Opportunity Radar

The backend now aggregates synthetic catalog activity by primary genre and artist country. It exposes historical stream series, comparable-cohort growth, concentration, score contributions and deterministic opportunity and risk signals. P0 is implemented. P1 includes artist-country cohorts and opt-in telemetry. The catalog overview endpoint and forecast-derived context were deferred.

## Aggregation and scoring

- Observed totals sum finite, nonnegative daily stream events. The observed daily average divides by dates with observations. Observation coverage divides valid artist-days by requested artist-days.
- Growth uses the same complete-window artists in both halves. Split the window into equal first and last halves, omitting the center day for odd windows. Sum the artists' mean daily streams in each half and compute `100 * (recent / previous - 1)` when the previous total is positive. Median and quartiles use artist-level rates with positive baselines. Breadth is the fraction of these rates above zero.
- Daily series expose observed totals with contributor counts and missingness, plus `comparable_streams` over the fixed complete cohort. Full-window stream shares among complete artists produce the top-one and top-three concentration and `HHI = sum(share_i ** 2)` on a 0–1 scale. Shares are null when activity is zero or absent.
- The opportunity score is `0.30 * (50 + 50 * tanh(growth_pct / 25)) + 0.30 * (100 * breadth) + 0.40 * median_breakout`. Base and final scores are equal. Eligibility requires five complete artists, 80% complete roster coverage, five valid positive baselines and at least five Breakout scores covering 80% of complete artists.
- Signals use measured evidence and fixed thresholds for broad growth, positive breadth, promising cohorts, concentrated growth, decline or insufficient evidence. Trend DNA medians and causal Lifecycle counts provide context. Country is roster metadata. [Methodology](docs/market_intelligence.md)

## Observed results

Latest cutoff **2025-06-29**, trailing 30 days, all catalog countries. All 120 artists had complete stream windows.

| Rank | Genre | Artists | Observed streams | Aggregate growth | Median artist growth | Positive breadth | Score | HHI |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | Jazz | 14 | 1,252,682 | −0.77% | +3.86% | 71.43% | 53.38 | 0.09089 |
| 2 | Hip-hop | 23 | 1,564,549 | −3.74% | −0.26% | 43.48% | 42.86 | 0.08166 |
| 3 | Indie | 21 | 1,505,433 | −5.00% | −1.67% | 47.62% | 42.74 | 0.07448 |
| 4 | Pop | 24 | 2,127,395 | −4.81% | −3.82% | 37.50% | 40.25 | 0.06350 |
| 5 | R&B | 21 | 1,975,638 | −7.79% | −0.95% | 42.86% | 39.11 | 0.05960 |
| 6 | Electronic | 17 | 1,554,982 | −12.58% | −3.99% | 35.29% | 35.15 | 0.07455 |

Jazz earned a positive breadth signal even as its aggregate activity fell. Its positive-change representatives were `vybe-036`, `vybe-100` and `vybe-004`. Electronic triggered the decline risk, with `vybe-016`, `vybe-082` and `vybe-033` as representative declines. Jazz's largest artist accounted for **14.00%** of its streams and the top three for **39.13%**. The Hip-hop top-one share was **17.95%**. In the country view, BR recorded **+1.43%** aggregate growth for 17 artists, and CA recorded **−13.77%** for 18 artists. These are synthetic roster cohorts.

## API and integration

| GET path under `/api/v1/intelligence` | Response |
| --- | --- |
| `/market/genres` | Paginated genre cohorts with lifecycle distribution |
| `/market/genres/{genre}` | Genre details for the selected filters |
| `/market/trends` | Observed and complete-cohort daily stream series |
| `/market/opportunities` | Ranked genre scores, contributions and signals |
| `/market/definitions` | Capabilities, formulas, gates, thresholds and score semantics |
| `/market/countries` | Paginated artist-country cohorts |

[OpenAPI](integration/openapi.json), [TypeScript](integration/types.ts), the [frontend guide](integration/README.md#market-opportunity-radar) and six [verified examples](integration/examples/) are included. The optional market telemetry uses fixed operation names and aggregates the 12-entry stream-grid cache and 128-entry cohort cache.

## Performance and verification

On local Windows loopback HTTP, the first latest-date 30-day opportunity ranking across all six genres took **1,107.14 ms**. Seven repeat requests had a **4.91 ms** median. Opportunity ranking avoids computing Lifecycle timelines and forecasts. Genre and country pages enrich their requested cohorts with cached Lifecycle calculations.

- Locked dependency sync, dataset validation, Ruff lint and format passed. Ruff checked formatting on 140 Python files.
- The full Pytest suite passed **272 tests** (**246 baseline + 26 new**) in **108.81 s**. One existing Starlette/HTTPX deprecation warning remains.
- The dataset validated as **120 artists and 21,600 daily observations** across 180 days. All four canonical SHA-256 values matched Task 05. All 20 protected dataset and artifact files matched HEAD byte for byte. All 13 manifest-linked forecasting checksums passed, and the production loader loaded all four model pairs, the serving snapshot and 124,800 frozen holdout predictions.
- All six new routes returned HTTP 200 and matched the generated examples. Live checks also covered the exact OpenAPI contract, a historical cutoff, 404/422 errors, opt-in telemetry and the existing Dataset, Breakout, Lifecycle, Forecasting and Similarity endpoints. Strict TypeScript compilation passed against the live responses. The temporary server was stopped.

## Files and future data boundary

- **Created** `app/intelligence/market.py`, `app/api/intelligence/market.py`, `app/schemas/market.py`, `tests/test_market.py`, `docs/market_intelligence.md`, `TASK07_REPORT.md` and `integration/examples/market_{genres,genre_detail,trends,opportunities,definitions,countries}.json`.
- **Modified** `app/main.py`, `app/core/telemetry.py`, `app/api/intelligence/telemetry.py`, `scripts/generate_integration_kit.py`, `README.md`, `docs/{disclosures,integration,methodology}.md`, `integration/{README.md,openapi.json,types.ts}` and `integration/examples/telemetry_summary.json`.
- Authorized real data requires an agreed adapter for artist identity, primary genre, country semantics, date and metric units, coverage and missing-value meaning. Real snapshots require source-specific provenance and revision keys. Current geography describes the artist roster. Audience demand, saturation, market fit, market regions and industry share remain unavailable.

Suggested commit message `feat: add catalog market opportunity radar`. No commit or push was made. Task 08 has not started.
