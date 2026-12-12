# Task 08 — Explainable Strategic Recommendation Engine

The backend now turns point-in-time Trend DNA, Breakout, anomaly and causal Lifecycle evidence into versioned decision-support actions. It serves structured recommendations to the frontend, AI Studio and simulator. P0 is implemented. P1 includes latest-day snapshot forecast context, one-genre market context, gated same-genre comparisons and opt-in telemetry. Catalog-wide summaries were deferred.

## Rules and prioritization

The engine uses 19 fixed rules across 11 categories. The criteria below use the existing metrics and score scales. Rules require at least 75% observed stream days unless stated otherwise. Missing inputs skip the dependent rule.

| Category | Rules and thresholds |
|---|---|
| Artist discovery | Momentum ≥56, persistence ≥58 and Breakout ≥48 |
| Growth monitoring | Momentum ≥54 and acceleration ≥53, or eligible 14-day forecast growth ≥10% with the 80% lower growth bound ≥1% |
| Momentum validation | Momentum ≥55 and persistence ≤50 |
| Audience engagement | Momentum ≥55 with engagement ≤30 or loyalty proxy ≤15; also engagement ≥65 with momentum ≤50 |
| Viral event follow-up | Recent event is ongoing, isolated or has declined ≥25% from the observed peak |
| Growth sustainability | Virality ≥55, persistence ≤50 and sustainability ≤40, or Breakout fragility penalty ≥5 points |
| Risk management | Confirmed decline, drawdown ≥25% with momentum ≤45, sequential change ≤−20%, or the forecast follow-up conditions with observed momentum <50 |
| Recovery monitoring | Causal recovery state, confirmed recovery and ≥30% of lost activity recovered |
| Comparable artist research | Observed discovery criteria and a same-genre hybrid match ≥80 |
| Genre opportunity | Genre opportunity score ≥55, aggregate growth ≥5%, growth breadth ≥60% and artist momentum ≥50 |
| Data collection | Stream coverage <75%, or a covered window with missing momentum, persistence or Breakout evidence |

Recent viral events and sequential changes use detection dates within the trailing `min(14, window_days)` calendar days. Recommendations sort by priority, urgency, finding kind and rule ID. Stable IDs include the artist, rule version, date and window. The independent top-level risk list survives filtering and limits. Opportunity actions link concurrent risks and require reviewing them before considering additional exposure. [Rules and evidence policy](docs/recommendations.md)

## Verified catalog examples

| Artist and cutoff | Output | Supporting evidence |
|---|---|---|
| Juno Flintlight (`vybe-076`), 2025-06-29 | Discovery review and comparable artist research | Momentum **58.27**, persistence **100.00**, Breakout **58.46**. Hybrid matches **85.33** for `vybe-003` and **81.93** for `vybe-064`. |
| Brindle Flintlight (`vybe-012`), 2025-06-29 | Post-viral follow-up and drawdown investigation | Isolated peak of **9,001 streams**, robust z **7.85**, drawdown **30.42%**, momentum **25.61**. |
| Brindle Starhollow (`vybe-016`), 2025-02-11 | Confirmed recovery monitoring and genre review | Recovered **101.78%** of lost activity. Genre comparable growth **18.48%**, positive breadth **76.47%**, and genre score **66.75**. Forecast context is null at the historical cutoff. |
| Brindle Starhollow (`vybe-016`), 2025-06-29 | Confirmed decline and conditional forecast validation | The selected ETS/XGBoost ensemble projects **+65.74%** end-block growth, with an 80% interval of **+34.00% to +105.00%**. The forecast action links the decline, drawdown and divergence risks. |

The latest-date snapshot produced 14 artists meeting the forecast projection gates. The forecast rule is limited to 14 days at 80%, checks holdout evidence timing and availability, requires a valid interval and sufficient input data, and excludes fallbacks and reliability warnings beyond synthetic-only validation. No historical forecasting or model training runs in this service.

## API, integration and performance

| GET path under `/api/v1/intelligence` | Contract |
|---|---|
| `/artists/{artist_id}/recommendations` | Inclusive cutoff, window, category, priority and limit. Returns separate observed and forecast evidence, structured actions, risks and assumptions. |
| `/recommendations/definitions` | Rule IDs and versions, thresholds, classifications, action templates, prioritization and forecast policy. |

[OpenAPI](integration/openapi.json), [TypeScript](integration/types.ts), the [cross-service guide](integration/README.md#strategic-recommendations) and four API-generated [examples](integration/examples/) were updated. The latest-date discovery query including same-genre comparables took **712.13 ms** on its first local HTTP request and **4.26 ms** at the median of seven repeats. The per-app cache holds up to **384** entries keyed by dataset revision, methodology version, artist, cutoff and window. Telemetry uses fixed operation names and route templates.

## Verification and integrity

- Locked dependency sync, canonical dataset validation, Ruff lint and format passed. Ruff checked formatting on 147 Python files.
- The full Pytest suite passed **301 tests** (**272 baseline + 29 new**) in **77.64 s**. One existing Starlette/HTTPX deprecation warning remains.
- The validator confirmed **120 artists** and **21,600 observations**. All four canonical SHA-256 values matched Task 05, all **13** manifest-linked forecasting checksums passed, and all **20** tracked dataset and forecast files matched HEAD byte for byte. The production loader loaded all four model pairs, the serving snapshot and 124,800 frozen holdout predictions.
- Both new routes and all four examples matched actual temporary-server HTTP responses. The OpenAPI payload matched exactly. Checks also covered 404/422 errors, historical forecast withholding, a live conflict case, cache telemetry and the existing Dataset, Breakout, Lifecycle, Forecasting, Similarity and Market API. Strict TypeScript compilation passed against the actual responses. The temporary server was stopped.

## Files and limitations

- **Created** `app/intelligence/recommendation_rules.py`, `app/intelligence/recommendations.py`, `app/api/intelligence/recommendations.py`, `app/schemas/recommendations.py`, `tests/test_recommendations.py`, `docs/recommendations.md`, `TASK08_REPORT.md` and four recommendation examples under `integration/examples/`.
- **Modified** `app/main.py`, `app/core/telemetry.py`, `app/api/intelligence/telemetry.py`, `scripts/generate_integration_kit.py`, `README.md`, `docs/{disclosures,integration,methodology}.md`, `integration/{README.md,openapi.json,types.ts}` and `integration/examples/telemetry_summary.json`.
- Current evidence is synthetic. The actions are review hypotheses. Commercial effectiveness, audio similarity, verified audience overlap and individual listener retention need additional data. Authorized real snapshots require a separate provenance, agreed metrics and independent validation. No external repositories or dependency files were changed.

Suggested commit message `feat: add explainable strategic recommendation engine`. No commit or push was made. Task 09 has not started.
