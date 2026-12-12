# Forecasting methodology

`forecasting-1.0.0` produces experimental 7, 14 and 30-day forecasts of daily `streams` and daily `listeners` for each synthetic artist. `saves` are not forecast. All inputs are public daily metrics. Behavior profile labels in `evaluation.parquet` are never read by training, selection, calibration or the runtime service; tests enforce this. Every number here describes the committed synthetic dataset only.

## Targets and units

| Metric | Unit | Total over the horizon |
| --- | --- | --- |
| `streams` | streams per day, additive | Sum of the daily forecasts |
| `listeners` | listeners per day | Unavailable: one person can listen on several days, so daily listeners are not additive |

Models forecast on the `log1p` scale and map back with `expm1`. Paths are clipped to the training range of the target and to zero from below. Because no mean bias correction is applied, a back-transformed path approximates a conditional median, and a path total approximates an expected total but is not an unbiased estimate of it.

## Chronological split

The split is derived from the dataset dates (2025-01-01 to 2025-06-29, 180 days).

| Part | Dates | Use |
| --- | --- | --- |
| Feature warm-up | 2025-01-01 to 2025-01-28 | The first origin needs a 28-day lag |
| Development origins | Weekly, 2025-03-14 to 2025-05-23 (11 origins) | Rolling-origin backtests for selection, XGBoost configuration and interval calibration |
| Development target limit | 2025-05-30 | Every development target is dated on or before this day |
| Final holdout | Origins 2025-05-30, 06-06, 06-13, 06-20; targets to 2025-06-29 | Evaluated once with frozen selection, calibration and models |

A development origin is used for horizon H only if `origin + H ≤ 2025-05-30`, giving 11 origins at 7 days, 10 at 14 days and 7 at 30 days. Holdout origins follow the same rule: 4 at 7 days, 3 at 14 days and 1 at 30 days. The 30-day holdout therefore contains a single forecast per artist.

Tasks 03 and 04 analysed the same synthetic dataset, including its last 30 days. The final holdout was untouched by Task 05 selection, calibration and tuning, but it is not pristine with respect to all earlier project work.

## Point-in-time features

For an origin `T`, every feature uses observations dated on or before `T`. The feature schema `forecast-features-1.0.0` has 53 inputs.

- **Series (21).** `log_level` (log1p of the 7-day mean); lag ratios for 1, 2, 3, 7, 14 and 28 days; 14 and 28-day means and the previous week's mean; 7, 14 and 28-day growth; 7 and 28-day volatility of daily log changes; 28-day robust dispersion, minimum and maximum; 14 and 28-day Theil–Sen slopes on `log1p`; drawdown from the 28-day maximum. Ratios are on the log scale relative to the 7-day mean level.
- **Trend DNA context (9).** Raw values of momentum, acceleration, consistency, virality, engagement quality, audience loyalty proxy, growth sustainability, trend persistence and anomaly score, from the existing Trend DNA engine with a 30-day window and inclusive cutoff `T`.
- **Lifecycle context (20).** One-hot confirmed lifecycle state, whether the candidate state differs, days in state and eight evidence values (slopes, acceleration, growth, residual dispersion, positive and negative persistence). The lifecycle engine is a forward pass, so the state at `T` equals the state computed with a cutoff at `T`.
- **Step (3).** Step `h`, the target weekday and the observed value from the same weekday in the last week before `T`.

## Candidate models

| Model | Family | Description |
| --- | --- | --- |
| `naive` | baseline | Last valid observation |
| `seasonal_naive` | baseline | Last observed 7-day cycle |
| `moving_average_7` | baseline | Mean of the last 7 calendar days, at least 4 valid |
| `robust_trend` | baseline | 28-day Theil–Sen slope on `log1p`, damped (φ = 0.97), anchored at the 7-day mean, capped at ±log 3 |
| `ets` | statistical | statsmodels `ETSModel` with additive errors on `log1p` of the last 120 days. AICc chooses among ANN, AAdN, ANA and AAdA for each fit. Needs 28 days and at most 10% missing values (interpolated). Constant or unstable fits fail explicitly. |
| `ridge_global` | machine learning | Pooled ridge regression (penalty 10) on standardized features |
| `xgboost_global` | machine learning | Pooled gradient-boosted trees (`hist`, learning rate 0.05, 300 rounds, depth chosen on development data) |
| `ensemble_ets_xgboost` | ensemble | Fixed equal-weight mean of the ETS and XGBoost daily paths, declared before evaluation |

The pooled models are direct multi-horizon models. Each training row is one artist, origin and step `h = 1..30`, with target `log1p(y[T+h]) − log1p(mean7_T)`. One model serves all horizons. A model trained at cutoff `C` uses only rows whose target date `T+h ≤ C`, which purges overlapping future targets. ARIMA, SARIMA, neural networks and GPU training were not implemented.

## Rolling-origin backtesting

At each development origin, local models are fitted on the history to that origin and the pooled models are retrained on rows with targets on or before it. Metrics are computed on common cells: the artist-origin pairs where every candidate produced a forecast. Coverage, the share of eligible cells a model produced, is reported separately.

| Metric | Definition |
| --- | --- |
| MAE, RMSE | Over all daily points |
| WAPE | Sum of absolute errors divided by the sum of actual values, pooled. Not reported as accuracy. |
| Macro WAPE | Mean of per-forecast WAPE, so large artists cannot hide small ones |
| MASE | Mean absolute error divided by the mean absolute lag-1 change of that artist's series up to the origin, averaged over artist-origin forecasts (macro). A median is also reported. |
| Bias, percentage bias | Mean of forecast minus actual, and its share of the mean actual |
| Directional accuracy | End-block 7-day mean versus the 7 days ending at the origin, classified up, flat (within ±5% on `log1p`) or down, compared with an always-flat reference |
| Interval coverage | Share of daily actuals inside the interval, plus end-block coverage |

MASE above 1 means a multi-step forecast's error exceeds the average one-day change in the history. It is common for multi-step forecasts.

## Leakage controls

- Each feature is computed from observations on or before its origin; a test rebuilds features with all later values replaced by extreme numbers and requires identical forecasts.
- Pooled training rows are purged by target date; serving models are selected by `training_cutoff ≤ as_of`.
- Selection, XGBoost configuration and interval calibration use only development targets dated on or before 2025-05-30, and the holdout is evaluated once from those frozen files.
- Before the selection cutoff the service ignores selection and calibration evidence and uses the pre-declared ETS default without intervals. Holdout metrics and holdout interval coverage appear in a forecast only when `as_of` is on or after the last holdout target date.
- The runtime reads only `manifest.json`, `artists.json` and `metrics.parquet` from the dataset; a test runs the service from a directory without `evaluation.parquet`.
- Behavior profiles are joined to holdout errors offline for a descriptive breakdown only.

## Reliability metadata

`app/intelligence/forecasting/reliability.py` (version `forecast-reliability-1.0.0`) attaches separate evidence components to forecasts and rankings: final-holdout accuracy for the model used, interval coverage and width, and ranking precision against descriptive references. Each component reports its sample counts. Evidence is attached only when the holdout's last target date (2025-06-29) is on or before `as_of`. Warning identifiers follow fixed, documented rules (`reliability_rules` in `/forecasting/definitions`): fewer than 3 holdout origins, horizon ≥ 30 days, a forecast's own relative band width ≥ 1, or predictive precision@10 below the best descriptive reference. The 14-day horizon is the suggested discovery horizon as product guidance. Independent-seed transfer results are in [forecasting_generalization.md](forecasting_generalization.md).

## Runtime

The service loads the artifact bundle once and verifies every SHA-256 in the manifest, the dataset ID and the metrics checksum. It never trains during a request. A forecast is computed once per dataset, versions, artifact identity, artist, metric and cutoff and kept in a 1,024-entry in-process cache; all horizons and interval levels share that computation.

The preferred model is the frozen selection for the metric and horizon when `as_of ≥ 2025-05-30`, and ETS otherwise. If it fails, the service tries ETS, seasonal naive, 7-day moving average and naive in turn, and reports every attempt. A failed or absent artifact bundle leads to the same chain with `forecasting_artifacts_missing` or `forecasting_artifacts_incompatible`.

For the dataset end, the training script stores every candidate path the service would compute in `serving/snapshot.json`. The snapshot is bound to the checksums of the selection, calibration and pooled models; any mismatch disables it and the service computes live. A test requires the replayed and live responses to be identical. Catalog computations for historical cutoffs are serialized so concurrent catalog requests cannot multiply CPU load.
