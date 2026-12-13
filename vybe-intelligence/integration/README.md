# VYBE Intelligence frontend integration

Use the [OpenAPI contract](openapi.json) and import the types from [types.ts](types.ts). The examples for the original catalog routes use the committed synthetic dataset. The `/real` routes report independently sourced observations and availability.

| GET path relative to the API base URL | Type | Example |
| --- | --- | --- |
| `/artists?limit=3` | `ArtistPage` | [artists.json](examples/artists.json) |
| `/artists/vybe-001` | `ArtistProfile` | [artist_profile.json](examples/artist_profile.json) |
| `/artists/vybe-001/history?limit=3` | `ArtistHistory` | [artist_history.json](examples/artist_history.json) |
| `/artists/vybe-001/features` | `ArtistFeatures` | [artist_features.json](examples/artist_features.json) |
| `/artists/vybe-001/trend-dna` | `TrendDNA` | [trend_dna.json](examples/trend_dna.json) |
| `/artists/vybe-001/signals` | `ArtistSignals` | [artist_signals.json](examples/artist_signals.json) |
| `/artists/vybe-002/anomalies?window_days=90` | `ArtistAnomalies` | [artist_anomalies.json](examples/artist_anomalies.json) |
| `/features/definitions` | `FeatureDefinitions` | [feature_definitions.json](examples/feature_definitions.json) |
| `/features/summary?limit=2` | `FeatureSummary` | [feature_summary.json](examples/feature_summary.json) |
| `/artists/vybe-001/breakout` | `BreakoutProfile` | [breakout.json](examples/breakout.json) |
| `/rankings/breakout?limit=3` | `Ranking` | [breakout_rankings.json](examples/breakout_rankings.json) |
| `/rankings/momentum?limit=3` | `Ranking` | [momentum_rankings.json](examples/momentum_rankings.json) |
| `/artists/vybe-001/breakout/history?start_date=2025-03-01&end_date=2025-03-22` | `BreakoutHistory` | [breakout_history.json](examples/breakout_history.json) |
| `/artists/vybe-001/breakout/sensitivity` | `Sensitivity` | [breakout_sensitivity.json](examples/breakout_sensitivity.json) |
| `/artists/compare?artist_ids=vybe-001&artist_ids=vybe-002` | `ArtistComparison` | [artist_comparison.json](examples/artist_comparison.json) |
| `/scoring/definitions` | `ScoringDefinitions` | [scoring_definitions.json](examples/scoring_definitions.json) |
| `/telemetry/summary` | `TelemetrySummary` | [telemetry_summary.json](examples/telemetry_summary.json) |
| `/artists/vybe-001/lifecycle` | `LifecycleProfile` | [lifecycle.json](examples/lifecycle.json) |
| `/artists/vybe-010/lifecycle/history?start_date=2025-03-20&end_date=2025-05-01` | `LifecycleHistory` | [lifecycle_history.json](examples/lifecycle_history.json) |
| `/artists/vybe-010/lifecycle/transitions` | `ArtistTransitions` | [lifecycle_transitions.json](examples/lifecycle_transitions.json) |
| `/artists/vybe-010/change-points` | `ArtistChangePoints` | [change_points.json](examples/change_points.json) |
| `/artists/vybe-010/regimes` | `ArtistRegimes` | [regimes.json](examples/regimes.json) |
| `/artists/vybe-012/viral-events` | `ArtistViralEvents` | [viral_events.json](examples/viral_events.json) |
| `/lifecycle/definitions` | `LifecycleDefinitions` | [lifecycle_definitions.json](examples/lifecycle_definitions.json) |
| `/lifecycle/summary?limit=3` | `LifecycleSummary` | [lifecycle_summary.json](examples/lifecycle_summary.json) |
| `/lifecycle/transitions?limit=5` | `TransitionFeed` | [lifecycle_transition_feed.json](examples/lifecycle_transition_feed.json) |
| `/artists/vybe-001/forecast?horizon_days=7` | `ArtistForecast` | [forecast_7d.json](examples/forecast_7d.json) |
| `/artists/vybe-001/forecast?horizon_days=14` | `ArtistForecast` | [forecast_14d.json](examples/forecast_14d.json) |
| `/artists/vybe-001/forecast?horizon_days=30` | `ArtistForecast` | [forecast_30d.json](examples/forecast_30d.json) |
| `/artists/vybe-001/forecast?metric=listeners&horizon_days=14&interval_level=95` | `ArtistForecast` | [forecast_listeners.json](examples/forecast_listeners.json) |
| `/artists/vybe-001/forecast?horizon_days=14&as_of=2025-04-01` | `ArtistForecast` | [forecast_point_in_time.json](examples/forecast_point_in_time.json) |
| `/artists/vybe-001/forecast/evaluation?horizon_days=7` | `ArtistForecastEvaluation` | [forecast_evaluation.json](examples/forecast_evaluation.json) |
| `/rankings/predictive-breakout?horizon_days=14&limit=3` | `PredictiveRanking` | [predictive_breakout_rankings.json](examples/predictive_breakout_rankings.json) |
| `/forecasting/models` | `ForecastingModels` | [forecasting_models.json](examples/forecasting_models.json) |
| `/forecasting/leaderboard?horizon_days=7` | `ForecastLeaderboard` | [forecasting_leaderboard.json](examples/forecasting_leaderboard.json) |
| `/forecasting/definitions` | `ForecastingDefinitions` | [forecasting_definitions.json](examples/forecasting_definitions.json) |
| `/forecasting/summary?horizon_days=30` | `ForecastingSummary` | [forecasting_summary.json](examples/forecasting_summary.json) |
| `/dataset/summary` | `DatasetSummary` | [dataset_summary.json](examples/dataset_summary.json) |
| `/exports/artists.json` | `ArtistExport` | Complete public artist roster |
| `/exports/metrics.csv` | CSV | All public daily observations |
| `/health` | `HealthResponse` | Service liveness |
| `/system/info` | `SystemInfoResponse` | `data_mode` and loaded modules |

Artist IDs such as `vybe-001` are stable for the committed catalog. Keep the ID when linking profiles and history. Lists use `limit` (1–180) and zero-based `offset`. `total` is the count after filtering and before pagination. Request `offset + limit` to advance when that value is below `total`. Artist results are ordered by ID and history is ordered by date, oldest first.

Artist filters are case-insensitive. Use `genre` for an exact match, `country` for a two-letter code, or `q` for a substring of the display name. Combine filters by supplying them together. History accepts inclusive `start_date` and `end_date` as ISO 8601 calendar dates (`YYYY-MM-DD`). A missing artist returns 404, an inverted date range returns 400, invalid query/path values return 422 and dataset routes return 503 when no dataset is configured.

The JSON export contains a provenance object and the complete roster. Every CSV row includes `source`, `dataset_id`, and `generator_version` alongside `artist_id`, `date`, `streams`, `listeners` and `saves`. Use these provenance fields when displaying or storing exports. Evaluation labels are private.

## Trend DNA

The analytic artist routes and comparison summary accept `window_days` (7, 14, 30, 60 or 90, default 30) and an inclusive `as_of` date in `YYYY-MM-DD` format. Omit the cutoff to use the latest dataset date. The comparison route accepts `limit` (1–50, default 10), zero-based `offset`, and case-insensitive exact `genre` and `market` filters. The market filter uses the artist's catalog country. Results use stable artist ID order.

Use the feature name as the stable axis or card key. A numeric score is bounded by 0 and 100. Display the raw value with `raw_unit` and annotate the score with its `score_direction`. Use a gap or an unavailable marker for null and surface `unavailable_reason`, `warnings` and `valid_observations`. Compare profiles at the same window, cutoff, dataset and feature version. A higher risk or anomaly score denotes more risk or stronger statistical unusualness. For anomaly charts, events provide chronological dates, observed streams, baseline streams, signed deviation, severity and provenance. Signals provide short observations with factual numeric evidence.

To regenerate these examples and the OpenAPI snapshot, run `uv run --locked python -m scripts.generate_integration_kit`. See [methodology](../docs/methodology.md) for formulas and normalization.

## Breakout Intelligence

The individual score, sensitivity, comparison and rankings use the same `window_days` and optional inclusive `as_of` parameters as Trend DNA. A response supplies the dataset provenance, both model versions and the descriptive methodology. Score values and penalties are 0–100 points and configured weights, effective weights and weighted coverage are fractions. Use the timestamps and versions when comparing responses or constructing cache keys.

- Use `final_score` and `category` for the gauge. Categories and exact boundaries come from `/scoring/definitions`. With `unadjusted`, a base is available and the final score is null. With `unavailable`, the base and final score are null. Display `warnings` and `data_confidence` alongside the score.
- For a contribution waterfall, add each non-null `weighted_contribution`, then subtract the reported fragility penalty. The final score has a floor of zero. Use `original_value`, `scoring_input` and `score_direction` for detail text. Risk flags are independent observations. A risk status of `unavailable` means its input evidence is missing.
- Rankings accept `limit` (1–50, default 10), `offset` (zero-based), exact case-insensitive `genre`, `country` and `market`, and `min_feature_coverage` (0–1, default 0.80). Country and market both filter the catalog country. Ranks are one-based within the eligible filtered cohort and ties use ascending artist ID. `matching_count = eligible_count + excluded_count`. Continue paging until `offset + limit ≥ eligible_count`. Breakout ranks use the final score. Momentum ranks use original normalized momentum and can carry a null final score.
- Comparison uses repeated `artist_ids` for two to five unique IDs. `differences` are left minus right in input order, with null when either final score is unavailable. Use `features` alongside the score for side-by-side indicators.
- History uses inclusive `start_date` and `end_date` (ISO calendar dates), `window_days`, and `interval_days` (1–90, default 7). The date span is capped at 180 days and 60 points. Use each `points[].date` as its own cutoff and retain gaps for unavailable scores.
- Sensitivity accepts `perturbation` in normalized feature points (greater than 0 and at most 25, default 10). `actual_perturbation` is signed and may be smaller at a boundary. Use `score_delta` and `penalty_delta` as returned. Null indicates the underlying score or penalty could not be calculated.
- `/telemetry/summary` uses local counters and returns 404 unless `TELEMETRY_ENABLED=true`. The example captures an actual enabled app after two identical breakout requests.

## Lifecycle

Lifecycle accepts `window_days` (7, 14, 30, 60 or 90), `metric=streams|listeners` and inclusive ISO `as_of`. Use `current_state` for the confirmed label and `candidate_state` for the latest evidence. Keep `state_entry_date` nullable when `left_censored` is true. The duration then covers the observed portion of the run. `/lifecycle/definitions` supplies stable identifiers, descriptions and thresholds.

History requires inclusive `start_date` and `end_date` and accepts `interval_days` (1–90, default 7). It permits up to 180 days and 60 returned points. Every point uses its own date. Treat null activity values as gaps. Use metric units for raw counts, log units per day for slope, log units per day squared for acceleration, and fractions for drawdown and recovery. A recovered fraction can exceed 1. The 0–100 trend strength is a descriptive magnitude.

Render transition onset and confirmation separately. Change points provide both estimated date and detection date. The default `/change-points` mode is `point_in_time`. The default `/regimes` mode is `retrospective`. Use the same explicit `analysis_mode` on both for linked timelines. Retrospective boundaries may be revised as more data arrives. Confirmed peaks have a confirmation date, and ongoing events or peak candidates can have null closing or confirmation dates. Decay fields are nullable.

Summary and feed accept `genre`, `country`, `lifecycle_state`, `limit` (1–50, default 10), and zero-based `offset`. Summary state filters apply to the current confirmed state. Its counts and percentages always cover all matching artists, including unavailable cases, before list pagination. The feed state filter applies to the destination state. Feed `start_date` and `end_date` filter confirmation dates, default to the 30 days ending at the cutoff, and can span up to 180 days. For tooltips, show the measured evidence, coverage and warnings instead of extrapolating across missing days.

## Predictive forecasting (experimental)

Forecasts are model predictions on synthetic data, not observations. Every forecast payload carries `data_source: "synthetic"`, `experimental: true`, versions and provenance. Display them as projections and keep them visually separate from observed history.

- `/artists/{artist_id}/forecast` accepts `metric=streams|listeners`, `horizon_days=7|14|30` (default 30), `interval_level=80|95` (default 80) and inclusive ISO `as_of`. Omit `as_of` for the latest dataset date. Other horizons, metrics and levels return 422. `forecast_points` start the day after `as_of`, one per calendar day, with `days_ahead` 1..H.
- Treat `lower_bound` and `upper_bound` as experimental prediction intervals for individual daily values, not confidence intervals for a mean. They are null when `prediction_intervals.available` is false; show `prediction_intervals.unavailable_reason` instead. Compare the nominal level with `holdout_daily_empirical_coverage` when present.
- `forecast_summary.total_predicted_value` is a sum of daily streams. It is null for listeners because daily listeners are not additive (`total_unavailable_reason`). `expected_growth_pct` compares the mean of the last 7 forecast days with the mean of the 7 observed days ending at `as_of` (`historical_baseline`). `growth_lower_pct` and `growth_upper_pct` use the end-block interval and can be null.
- `model_id`, `model_version`, `model_family` and `training_cutoff` identify the model actually used. `model_selection` explains the development-validated choice, any fallback (`fallback_used`, `attempted_models`) and the candidate scores. Before the selection cutoff `scope` is `a_priori_default`: the service then uses ETS without intervals, because selection and calibration evidence postdate that `as_of`.
- `evaluation_metrics` are catalog-level final-holdout scores for the used model. They appear only when `as_of` is on or after the last holdout target date, and `warnings` then omits `holdout_evaluation_postdates_as_of`. They describe synthetic data only and are not per-artist accuracy.
- `/artists/{artist_id}/forecast/evaluation` is retrospective: it returns the frozen holdout forecasts for that artist next to the observed values, so you can draw predicted versus actual lines.
- `/rankings/predictive-breakout` orders artists by forecast `expected_growth` or by `conservative_growth` (the lower interval bound). It accepts the forecast parameters plus `minimum_activity` (default 100 per day), `genre`, `country`, `limit` (1–50) and `offset`. `matching_count = eligible_count + excluded_count`, and `exclusion_counts` names each reason. Each entry carries the descriptive Breakout score separately; the two scores answer different questions and should not be merged.
- `/forecasting/models`, `/forecasting/leaderboard` (`period=final_holdout|development`), `/forecasting/definitions` and `/forecasting/summary` describe models, artifacts, measured evaluation, formulas and the catalog growth distribution. The leaderboard returns 404 if no evaluation report is deployed.

### Reliability metadata and display guidance

Each forecast has `reliability`, each predictive ranking has `reliability`, and `/forecasting/definitions` lists `reliability_rules`, `output_semantics`, `suggested_discovery_horizon_days` (14) and `recommended_display_interval_level` (80). These fields are additive; existing fields and API defaults are unchanged.

- `reliability` keeps separate kinds of evidence apart: input completeness (`input_data_status`), historical accuracy (`historical_accuracy`), interval calibration (`interval_calibration`) and historical ranking performance (`historical_ranking`). There is no composite confidence score. Do not derive one, and do not show `1 - wape` as an accuracy percentage.
- Every evidence block has `available` and `unavailable_reason`. When `evidence_timing.timing` is `postdates_as_of`, all holdout numbers are null because they did not exist at that `as_of`. Show "Validation evidence not available for this date", not zeros.
- Show the sample size with every score: `evaluation_origin_count` and `evaluation_forecast_count`. Label scores as catalog-level results on synthetic data (`evaluation_dataset_type`), not per-artist accuracy.
- `historical_ranking` describes the eligible holdout catalog at the standard activity floor of 100 per day. Filters and custom activity floors change the returned cohort. Conservative ranking evidence is available at 80% only. Requests with `order_by=conservative_growth&interval_level=95` still return ranked artists, with `unavailable_reason=no_holdout_ranking_record_for_interval_level` for the ranking evidence.
- Map `reliability_warnings` to short badges. `synthetic_validation_only` is always present. Show `experimental_long_horizon` and `limited_evaluation_origins` on 30-day views, `wide_prediction_interval` beside the band, and `weak_historical_breakout_precision` on rankings whose horizon underperformed descriptive references. The exact rules are in `reliability_rules`.
- Default to the 14-day horizon for discovery views (`suggested_discovery_horizon_days`). This is product guidance from synthetic results, not a proven optimum. The API default stays 30 days, so request `horizon_days=14` explicitly. Keep 7 and 30 days available and label 30 days as experimental.
- Draw the 80% band by default and offer 95% as an option. Show `interval_calibration.forecast_interval_relative_width` or the band itself, because high coverage with a very wide band is not informative.
- Describe point forecasts and totals as median-like projections (`point_forecast_semantics`). Describe `expected_growth_pct` and `ranking_value` as growth estimates, not expectations or probabilities.
- Historical `as_of` requests compute live. Show a loading state and use a client timeout of at least 60 seconds for historical catalog rankings.

A forecast for the latest cutoff is served from a checksummed precomputed snapshot and normally returns in well under a second. A historical `as_of` runs the models live and can take several hundred milliseconds per artist. A cold historical catalog ranking can take tens of seconds. Repeat requests can reuse cached per-artist forecasts. Use a longer client timeout for those requests.

## Artist similarity

All paths below are under `/api/v1/intelligence`.

| GET path | Query options | Example |
|---|---|---|
| `/artists/{artist_id}/similar` | `mode`, `as_of`, `window_days`, `limit`, `offset`, `genre`, `country` | [Similar artist cards](examples/similar_artists.json) |
| `/artists/{artist_id}/similarity/{other_artist_id}` | `mode`, `as_of`, `window_days` | [Pair and feature differences](examples/artist_similarity.json) |
| `/similarity/definitions` | None | [Method and thresholds](examples/similarity_definitions.json) |
| `/similarity/map` | `as_of`, `window_days` | [PCA coordinates](examples/similarity_map.json) |

`mode` defaults to `hybrid` (60% behavioral, 40% trajectory). `behavioral` measures distance between Trend DNA scores and `trajectory` compares aligned stream shape. Each score is on a descriptive 0–100 scale. Higher means closer, and the score does not express a probability. `as_of` is inclusive and defaults to the last dataset date. Windows are 7, 14, 30 (default), 60 and 90 calendar days. Match pagination uses `limit` 1–50 (default 10) and zero-based `offset`. Genre and country are exact, case-insensitive candidate filters. Leave genre unset for cross-genre discovery or use the query artist's genre for same-genre discovery.

For cards, use `items[].artist` and `items[].similarity` for context, score, coverage and explanations. For the pair table, use `comparable_features` and check `similarity.unavailable_reason` when `overall_similarity` is null. `feature_coverage` measures shared configured weight on a 0–1 scale. Trajectory evidence has its own `paired_days` and `coverage`. Missing scores stay null, and `warnings` can flag partial coverage, missing overlap, constant series or synthetic provenance. The map provides `items[].x` and `items[].y` plus `explained_variance_ratio` in axis order. The coordinates represent synthetic behavior at the selected cutoff.

```ts
const query = new URLSearchParams({ mode: "hybrid", window_days: "30", limit: "5" });
const response = await fetch(`${INTELLIGENCE_API_BASE_URL}/artists/vybe-001/similar?${query}`);
if (!response.ok) throw new Error(`Similarity API returned ${response.status}`);
const matches: SimilarArtists = await response.json();
```

Set `INTELLIGENCE_API_BASE_URL` to the versioned API base, for example `http://127.0.0.1:8000/api/v1/intelligence`. See [similarity methodology](../docs/similarity.md) for formulas and limitations.

## Market Opportunity Radar

| GET path under `/api/v1/intelligence` | Result | Example |
|---|---|---|
| `/market/genres` | Paginated genre cohorts and lifecycle counts | [Genres](examples/market_genres.json) |
| `/market/genres/{genre}` | One genre cohort | [Genre detail](examples/market_genre_detail.json) |
| `/market/countries` | Paginated cohorts by artist country | [Countries](examples/market_countries.json) |
| `/market/trends` | Calendar-day stream series for filtered artists | [Trends](examples/market_trends.json) |
| `/market/opportunities` | Genre scores, contributions, representative IDs and risks | [Opportunities](examples/market_opportunities.json) |
| `/market/definitions` | Capability gaps and methodology | [Definitions](examples/market_definitions.json) |

Use inclusive `as_of` (`YYYY-MM-DD`, default last dataset date) and `window_days` (7, 14, 30, 60 or 90, default 30) on analytics routes. Exact case-insensitive `genre` and `country` filters are supported on all analytics routes. On genre detail, supply the URL-encoded genre in the path. Pages use `limit` (1–50, default 10) and zero-based `offset`. Genre and country pages are alphabetical. Opportunity pages rank available scores first and preserve rows with insufficient evidence at the end.

- Chart `points[].comparable_streams` for fixed-cohort comparisons. Use `observed_streams`, `missing_observations` and `coverage` together for observed activity. The units are stream events per date. Incomplete dates can have partial totals or nulls.
- Show `aggregate_growth_pct` and `artist_growth_pct.median` separately. The former compares aggregated daily means. The latter describes typical artist growth and reports a sample count.
- Format `catalog_concentration.top_artist_share` and `top_three_share` as percentages. HHI is on a 0–1 scale. All three are computed within the complete cohort and stay null when there is no measurable activity.
- Use `opportunity_score.final_score` on a 0–100 evidence scale and `opportunity_score.contributions` for attribution. Show `unavailable_reason` when the score is null. Use `signals[].kind` to distinguish opportunities, risks and evidence gaps. Lifecycle counts appear on genre and country responses.

Current results represent the synthetic catalog. Country comes from artist metadata, and the current data lacks audience geography, market saturation and market fit. [Definitions and formulas](../docs/market_intelligence.md)

## Strategic recommendations

| GET path under `/api/v1/intelligence` | Result |
| --- | --- |
| `/artists/{artist_id}/recommendations` | Prioritized actions, supporting evidence and risks |
| `/recommendations/definitions` | Versioned rules, thresholds and prioritization |

Artist requests accept inclusive ISO `as_of`, `window_days` (7, 14, 30, 60 or 90), the exact category and priority identifiers, and `limit` (1–20, default 10). Omitting the cutoff and window uses the latest catalog date and 30 days. Category and priority filter `items`; `matched_count` is the filtered count before limiting. Use the definitions response for categories and criteria. Priorities are ordinal review guidance and urgency controls order within a priority.

- **Frontend** renders `items` using stable recommendation IDs and keeps the separate `risks` visible. Use each datum's `unit` and `source`. A successful empty list means no rule matched the requested filters.
- **AI Studio** uses `suggested_action.code`, required conditions and structured evidence to propose creative variations. Keep observational statements tied to `observed_evidence`; keep model projections and intervals tied to `forecast_evidence`. Carry the assumptions, limitations and linked risks into the result.
- **Simulator** maps action codes to possible decisions. Keep any simulated effects as scenario assumptions. The artist, genre and comparable IDs identify the context for a decision.

Missing evidence never becomes a zero measurement. Some rules require additional observations and emit a data-collection action. Historical requests return null forecast context with a reason. The latest-date snapshot can provide a 14-day growth estimate and an 80% interval, with explicit reliability and fallback fields. The suggested actions are conditional hypotheses based on synthetic evidence.

Examples include [post-viral risk](examples/artist_recommendations.json), [discovery with comparable artists](examples/artist_discovery_recommendations.json), [historical recovery and genre context](examples/artist_recovery_recommendations.json) and [rule definitions](examples/recommendation_definitions.json). [Full methodology](../docs/recommendations.md)

## Unified intelligence

Base URL for same-machine development is `http://127.0.0.1:8000/api/v1/intelligence`. Configure the frontend's API base URL with the actual Intelligence host and port. Use `GET /artists/{artist_id}/intelligence` for the default activity, Trend DNA, Breakout and Lifecycle profile. Select other sections with repeated `include` query parameters, for example `include=forecast&include=recommendations`, or select all ten with `include=full` by itself.

Supported section names are `activity`, `trend_dna`, `breakout`, `lifecycle`, `signals`, `anomalies`, `forecast`, `similarity`, `market` and `recommendations`. Identity and provenance are always present. `as_of` is an inclusive ISO date, defaulting to dataset end. Windows are 7, 14, 30 (default), 60 and 90. Forecast is for daily stream events, with `horizon_days` 7, 14 (default) or 30 and `interval_level` 80 (default) or 95. Recommendation forecast evidence uses its separately declared fixed 14-day/80% snapshot policy. Historical forecasts keep subsequent holdout metrics hidden.

Every section carries `status`, `reason` and nullable `data`. Unrequested sections have `not_requested` and null data. Unavailable or insufficient sections may preserve typed diagnostic data and use a stable reason. Check status and nested data coverage before rendering measurements. Successful sections remain usable in a partial response. Holdout metrics and interval bounds can be null even when predicted points exist.

`GET /catalog/overview` returns catalog dimensions and matched-cohort activity. Append `include=breakout`, `include=market` or `include=lifecycle` to opt into catalog analytics, with `limit` from 1 to 10 for ranking pages. `GET /system/capabilities` distinguishes a responding backend from available dataset or forecast artifacts. [Cross-service handoff](CROSS_SERVICE_HANDOFF.md)

Examples: [default artist](examples/artist_intelligence.json), [full](examples/artist_intelligence_full.json), [historical](examples/artist_intelligence_historical.json), [partial](examples/artist_intelligence_partial.json), [catalog overview](examples/catalog_overview.json) and [capabilities](examples/system_capabilities.json).

## Local development

Run `uv sync --locked` and `uv run --locked python -m app` from the backend repository root. Set `VYBE_INTELLIGENCE_BASE_URL` to `http://127.0.0.1:8000/api/v1/intelligence`. For browser code, use your framework's public configuration, such as `NEXT_PUBLIC_VYBE_INTELLIGENCE_BASE_URL` in Next.js. The backend allows both localhost and loopback on port 3000 by default.

```javascript
const baseUrl = (
  process.env.VYBE_INTELLIGENCE_BASE_URL ??
  "http://127.0.0.1:8000/api/v1/intelligence"
).replace(/\/+$/, "");

export async function fetchArtists({ limit = 25, offset = 0, genre } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (genre) params.set("genre", genre);

  const response = await fetch(baseUrl + "/artists?" + params, {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(3000),
  });
  if (!response.ok) {
    throw new Error("Intelligence API returned HTTP " + response.status);
  }
  return response.json();
}

export async function fetchTrendDna(artistId, { windowDays = 30, asOf } = {}) {
  const params = new URLSearchParams({ window_days: String(windowDays) });
  if (asOf) params.set("as_of", asOf);

  const path = "/artists/" + encodeURIComponent(artistId) + "/trend-dna";
  const response = await fetch(baseUrl + path + "?" + params, {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(3000),
  });
  if (!response.ok) {
    throw new Error("Intelligence API returned HTTP " + response.status);
  }
  return response.json();
}

export async function fetchBreakoutComparison(artistIds, { windowDays = 30, asOf } = {}) {
  const params = new URLSearchParams({ window_days: String(windowDays) });
  if (asOf) params.set("as_of", asOf);
  for (const id of artistIds) params.append("artist_ids", id);

  const response = await fetch(baseUrl + "/artists/compare?" + params, {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(3000),
  });
  if (!response.ok) {
    throw new Error("Intelligence API returned HTTP " + response.status);
  }
  return response.json();
}

export async function fetchLifecycle(artistId, { windowDays = 30, metric = "streams", asOf } = {}) {
  const params = new URLSearchParams({ window_days: String(windowDays), metric });
  if (asOf) params.set("as_of", asOf);
  const path = "/artists/" + encodeURIComponent(artistId) + "/lifecycle";
  const response = await fetch(baseUrl + path + "?" + params, {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(30000),
  });
  if (!response.ok) throw new Error("Intelligence API returned HTTP " + response.status);
  return response.json();
}

export async function fetchForecast(
  artistId,
  { metric = "streams", horizonDays = 30, intervalLevel = 80, asOf } = {},
) {
  const params = new URLSearchParams({
    metric,
    horizon_days: String(horizonDays),
    interval_level: String(intervalLevel),
  });
  if (asOf) params.set("as_of", asOf);
  const path = "/artists/" + encodeURIComponent(artistId) + "/forecast";
  const response = await fetch(baseUrl + path + "?" + params, {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(asOf ? 30000 : 5000),
  });
  if (!response.ok) throw new Error("Intelligence API returned HTTP " + response.status);
  return response.json();
}

export async function fetchPredictiveRanking({
  metric = "streams",
  horizonDays = 14,
  orderBy = "expected_growth",
  limit = 10,
  offset = 0,
  genre,
  asOf,
} = {}) {
  const params = new URLSearchParams({
    metric,
    horizon_days: String(horizonDays),
    order_by: orderBy,
    limit: String(limit),
    offset: String(offset),
  });
  if (genre) params.set("genre", genre);
  if (asOf) params.set("as_of", asOf);
  const response = await fetch(baseUrl + "/rankings/predictive-breakout?" + params, {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(asOf ? 180000 : 10000),
  });
  if (!response.ok) throw new Error("Intelligence API returned HTTP " + response.status);
  return response.json();
}
```

Read an artist ID from the roster and request `/artists/{artist_id}` or `/artists/{artist_id}/history`. Use `/docs` at the server root to try the endpoints interactively.

## Trusted-network access

Bind `HOST` to the backend machine's private LAN IP, keep `PORT=8000`, and allow inbound TCP 8000 only from the trusted client or subnet on the private firewall profile. For a backend at `192.168.1.20`, set the client's base URL to `http://192.168.1.20:8000/api/v1/intelligence`. From the client machine, request `<base-url>/health` before connecting the frontend.

For browser requests, set the backend's `CORS_ORIGINS` to a JSON array containing the exact origin serving the frontend. For example, use `["http://192.168.1.30:3000"]` if the frontend is served at that address. If the browser opens `http://localhost:3000` on its own machine, use that origin instead. Restart the backend after editing `.env`.

Keep the development service on a trusted LAN. CORS is a browser policy. A public deployment needs authentication, HTTPS and network access controls configured separately.

## Real artists (experimental)

Real-artist routes live under `/real` and never mix with the synthetic catalog. Existing synthetic routes and IDs are unchanged. The dataset is selected by route, not by a query flag.

| GET route under `/api/v1/intelligence/real` | Purpose |
| --- | --- |
| `/artists/search?q=&limit=&live=&offset=` | `live=true` combines the local catalog, MusicBrainz and Wikidata. `live=false` searches the local catalog. Pass `next_offset` to fetch the next page |
| `/artists?q=&limit=&offset=` | Known identities |
| `/artists/{artist_id}` | Profile, provider IDs, per-metric permissions and a capability map |
| `/artists/{artist_id}/listening` | On-demand ListenBrainz community totals and top recordings and release groups, with retrieval time |
| `/artists/{artist_id}/history?as_of=&limit=&offset=` | Observed daily values; gaps stay `null` |
| `/artists/{artist_id}/intelligence?as_of=&window_days=` | Momentum, acceleration, consistency and anomalies from streams |
| `/artists/{artist_id}/forecast?metric=&horizon_days=&as_of=` | Local ETS with naive-family fallback; 7, 14 (default) or 30 days |
| `/dataset/coverage` | Dataset status, revision, coverage and limitations |
| `/system/capabilities` | Dataset status only |

Render by `capabilities[...].status` and `reason`, never by guessing from missing fields. A search hit is identity metadata only: `historical_data_available` is false until an authorized export is imported. When `match_status` is `candidate` or `ambiguous` is true, ask the user to choose. Forecasts have no intervals (`no_real_data_calibration`) and no measured real-world accuracy; never show synthetic holdout scores beside them. Lifecycle, breakout, similarity and recommendation models from the original catalog remain unavailable for real artists. Examples `examples/real_*.json` show the state with no authorized dataset configured.

### Observed popularity and niche comparison

| GET path | Response |
| --- | --- |
| `/real/market/trends?country=RO&limit=20` | `RealMarketTrends` (deprecated) |
| `/real/market/opportunities?country=RO&artist_country=RO&limit=24&offset=0` | `RealMarketOpportunities` (deprecated) |
| `/real/market/niche/{artist_id}?country=RO` | `RealNicheMarketFit` (deprecated) |
| `/real/niche/catalog-summary` | `NicheCatalogSummary` |

The three `/real/market` routes are deprecated in OpenAPI. The VYBE app no longer calls them: it compares niche artists with the Apple Music and Deezer charts that the Next.js app collects, using one set of VYBE genre categories for charts and catalog artists. The routes keep their documented contract for existing clients. `NicheCatalogSummary` items carry every catalog genre in `genres`, and `genre` keeps the first one.

The popularity benchmark uses the latest completed monthly ListenBrainz chart, capped at 1,000 artist entries, and supplements it with recognized MusicBrainz genre tags and artist areas. Counts are listens submitted by the worldwide ListenBrainz community. Artist rows keep their original chart rank after filtering or removing explicitly spoken-audio entries. Assign the underlying listen count to each recognized genre independently. Genre totals overlap and represent listens attributed through artist tags rather than a recording-level genre census. Show the observed period, source, and available genre coverage beside the rankings. [ListenBrainz statistics](https://listenbrainz.readthedocs.io/en/latest/users/api/statistics.html#get--1-stats-sitewide-artists) · [MusicBrainz metadata](https://listenbrainz.readthedocs.io/en/latest/users/api/metadata.html#get--1-metadata-artist-)

`country` is a two-letter code and `region` is a supported catalog region name. They select reference artists by origin, never by listener location. The service uses a country or regional reference only with at least five artists having recognized genres and non-zero listens. It falls back from the requested country to its region, then to the worldwide chart. `benchmark_scope`, `benchmark_country`, `benchmark_region` and `reason` expose the selected cohort and any fallback. `artist_country` and `artist_region` filter only the niche candidates. `limit` ranges from 1 to 50.

The versioned `genre-listen-share-v1` score is the percentage of listens among genre-tagged reference artists attributable to artists sharing at least one normalized genre with the candidate. A matched reference artist counts once, even when several genres overlap. Missing niche genres or reference coverage produce a null score. A candidate with tags and no overlap gets 0. This is a market-fit comparison, not a forecast or a measurement of the candidate's popularity. Candidate cumulative ListenBrainz counts, Wikipedia pageview growth and verified catalog metadata remain separately attributed evidence. The list compares every eligible verified niche artist before pagination; the compact catalog route supplies profile summaries for all eligible niche artists without contacting external providers.

To enable history, set `REAL_DATASET_DIR` to a collector export whose sources grant storage and handoff (see `docs/development.md`).

Search exposes provider statuses in `providers`. The legacy `provider_status` field still describes Wikidata. Catalog artist IDs and links retain their original format. MusicBrainz and Wikidata discoveries can be resolved by their provider-qualified IDs after a restart. Previously displayed discovery identities use a bounded SQLite fallback at `REAL_IDENTITY_CACHE_PATH` when upstream lookup is unavailable. ListenBrainz totals are cumulative community counts. Missing counts are `null`.

## Public interest (Wikipedia pageviews)

The underground scouting catalog is available at `GET /api/v1/intelligence/real/niche/artists`. It accepts `q`, `region`, `country`, `genre`, `tier`, `platform`, `history`, `forecast`, `breakout`, `sort=observed_growth`, `eligibility`, `offset` and `limit`. Repeat `genre` (up to 200 values) to match artists listing any of the given catalog genres. Retrieve full discovery metadata from `GET /api/v1/intelligence/real/niche/artists/{artist_id}`. The resulting MusicBrainz IDs open the normal real profile and supported historic routes.

The catalog list and `/real/niche/catalog-summary` return eligible artists by default (`eligibility=eligible`); `eligibility=all` adds excluded and unverified ones. Each record carries `streaming` (the public Deezer profile: followers, release dates, newest labels and genres), `local_visibility` (`vybe-local-niche-1`: followers against the artist's country reference, `niche_score` from 100 to 0) and `eligibility` (`vybe-eligibility-1`: `status`, `reasons`, `life`, `signed_label`, `first_release_year`). The default order puts recently active artists first, then the highest local niche score. The single-artist route returns excluded artists too, so clients can show why VYBE does not evaluate them. See `DATA_COLLECTION.md` for the rules.

Real daily human pageviews of each roster artist's English Wikipedia article, licensed CC0, under metric `public_interest_views`. This is not listening: never label it as streams, listeners or plays.

| GET route under `/api/v1/intelligence/real` | Purpose |
| --- | --- |
| `/public-interest/coverage` | Snapshot period, revision and coverage |
| `/artists/{artist_id}/public-interest?as_of=&limit=&offset=` | Observed daily views; unreported days are `null` |
| `/artists/{artist_id}/public-interest/intelligence?as_of=&window_days=` | Momentum, acceleration, consistency, anomalies and capability map |
| `/artists/{artist_id}/public-interest/forecast?as_of=&horizon_days=` | Local ETS forecast for 7, 14 or 30 days, without intervals |

`historical_data_available` on the profile refers to authorized streaming history. Use the `public_interest_views` and `public_interest_forecasting` capabilities for this metric. The roster uses the bundled snapshot. Profiles with a verified English Wikipedia article outside that snapshot request up to 365 completed days from Wikimedia. The same analytics and forecast routes serve both sources. Refresh the roster snapshot with `python -m scripts.collect_pageviews` and restart. See `examples/public_interest_*.json`.
