# Predictive forecasting

`forecasting-1.0.0` forecasts daily `streams` and daily `listeners` 7, 14 and 30 days ahead for every synthetic artist. It returns experimental prediction intervals and ranks artists by forecast growth. All results describe the committed synthetic dataset (`vybe-synthetic-v1-20261212-2025-01-01`). They are model predictions, not observations, and they provide no estimate of real-world forecasting performance.

- [Methodology](forecasting_methodology.md): split, features, models, backtesting and leakage controls
- [Model selection](model_selection.md): the selection rule, development scores and XGBoost configuration
- [Forecast uncertainty](forecast_uncertainty.md): conformal intervals and measured coverage
- [Evaluation report](forecasting_evaluation.json) and [benchmarks](forecasting_benchmarks.json): machine-readable results

## Results on the final holdout

Selection, calibration and model configuration were frozen on development data before the holdout was scored once. Macro MASE is lower-is-better and scaled by each artist's mean one-day change; WAPE is pooled absolute error over pooled actuals. Skill is `1 − MASE / naive MASE`.

| Metric | Horizon | Origins × artists | Selected | MASE | Naive MASE | Skill vs naive | Seasonal naive MASE | WAPE | Directional accuracy (always flat) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| streams | 7 d | 4 × 120 | ensemble_ets_xgboost | 1.060 | 1.655 | 36.0% | 1.581 | 0.100 | 0.585 (0.481) |
| streams | 14 d | 3 × 120 | ensemble_ets_xgboost | 1.218 | 1.832 | 33.5% | 1.788 | 0.113 | 0.606 (0.361) |
| streams | 30 d | 1 × 120 | ensemble_ets_xgboost | 1.577 | 1.767 | 10.8% | 1.912 | 0.138 | 0.600 (0.433) |
| listeners | 7 d | 4 × 120 | ensemble_ets_xgboost | 1.037 | 1.626 | 36.2% | 1.561 | 0.101 | 0.571 (0.496) |
| listeners | 14 d | 3 × 120 | ensemble_ets_xgboost | 1.191 | 1.803 | 33.9% | 1.764 | 0.113 | 0.619 (0.372) |
| listeners | 30 d | 1 × 120 | ensemble_ets_xgboost | 1.536 | 1.740 | 11.7% | 1.885 | 0.138 | 0.583 (0.442) |

Percentage bias of the selected model is between +0.2% and +3.9%. The leaderboard endpoint and the evaluation report list every candidate.

### Weak results

- **30-day forecasts are only modestly better than naive** (about 11% lower MASE) and rest on one origin per artist, so their sampling variance is high. For 30-day listeners the pooled XGBoost alone beat the selected ensemble (1.501 versus 1.536).
- **Some behavior profiles are worse than naive at 30 days.** In the offline profile breakdown for streams, the ensemble's MASE on `late_surge` artists was 4.11 against 2.69 for naive, and 2.95 against 2.71 on `cyclic` artists. ETS extrapolated trends poorly there (8.29 and 5.48). Profiles are joined only after forecasting and are never model inputs.
- **Aggregate MASE stays above 1** at every horizon: multi-step errors exceed the average one-day change of the history. The median MASE of the selected model is 0.87–1.05.
- **The pooled ridge model was worse than the 7-day moving average** at every horizon on the holdout.
- **Intervals over-cover at 14 and 30 days**, and the 30-day 95% interval is very wide. See [Forecast uncertainty](forecast_uncertainty.md).

## Predictive ranking evaluation

`/rankings/predictive-breakout` orders artists by forecast end-block growth (`expected_growth`) or by its 80% lower bound (`conservative_growth`). The offline evaluation compares these orderings at each holdout origin with the realized end-block growth over the eligible cohort (7-day baseline of at least 100 per day). A breakout event is realized growth of at least 20%, fixed before evaluation. Reference orderings are the heuristic Breakout score, the Trend DNA momentum value, the last 7 days' growth and absolute popularity, all computed at the same cutoff.

Mean over holdout origins, streams (listeners are similar; see the report):

| Horizon | Ordering | Spearman | Precision@10 | Recall@10 | Top-10 mean realized growth |
| --- | --- | --- | --- | --- | --- |
| 7 d | predictive expected growth | 0.53 | 0.35 | 0.62 | +24.8% |
| 7 d | predictive conservative growth | 0.38 | 0.25 | 0.21 | +18.3% |
| 7 d | heuristic Breakout score | 0.04 | 0.00 | 0.00 | −6.1% |
| 7 d | momentum | −0.09 | 0.00 | 0.00 | −9.9% |
| 14 d | predictive expected growth | 0.62 | 0.37 | 0.69 | +23.7% |
| 14 d | heuristic Breakout score | −0.01 | 0.03 | 0.02 | −9.3% |
| 30 d | predictive expected growth | 0.51 | 0.00 | 0.00 | +5.4% |
| 30 d | heuristic Breakout score | 0.45 | 0.30 | 0.38 | +17.5% |
| 30 d | momentum | 0.57 | 0.40 | 0.50 | +18.5% |

At 7 and 14 days the predictive ordering is far better than the descriptive references on this synthetic data. At 30 days, with a single origin, momentum and the heuristic Breakout score identified more of the realized breakouts than the forecast did; the predictive top 10 contained none of them. The conservative ordering placed fewer realized breakouts in its top 10 than expected growth at 7 and 14 days. Use the predictive ranking for short horizons and treat its 30-day ordering as unvalidated.

The predictive ranking does not replace the descriptive Breakout score. Each ranking entry carries the descriptive score separately.

## Measured performance

Measured on 2026-12-12 with `scripts/benchmark_forecasting.py` on a 16-thread Windows laptop that was running on battery power; same-session measurements on mains power were roughly four times faster. HTTP timings use a temporary loopback server. Full results, sample counts and the environment are in [forecasting_benchmarks.json](forecasting_benchmarks.json).

| Workload | n | Median | p95 |
| --- | --- | --- | --- |
| Forecast at the dataset end, uncached (snapshot replay), HTTP | 6 | 10.0 ms | 10.7 ms |
| Forecast at a historical cutoff, uncached (live ETS + XGBoost), HTTP | 6 | 712 ms | 857 ms |
| Cached forecast, HTTP | 6 | 7.1 ms | 10.0 ms |
| Predictive ranking at the dataset end, fresh service (120 replays), in process | 6 | 619 ms | 657 ms |
| Predictive ranking at a historical cutoff, uncached (120 live forecasts), HTTP | 2 | 40.2 s | 43.7 s |
| Predictive ranking page, warm, HTTP | 6 | 155 ms | 370 ms |
| Artifact bundle load with checksum verification | 6 | 184 ms | 256 ms |
| Live forecast computation per artist, in process | 120 | 623 ms | 889 ms |

A full live catalog pass took 79.2 s for 120 artists, against 175 ms when replayed from the snapshot. The offline pipeline, measured during the canonical build with four workers before the machine switched to battery, took 564.6 s for training (feature store 78.5 s, local development forecasts 126.9 s, pooled development models 302.8 s, serving fits 48.7 s) and 41.4 s for the holdout evaluation (41.8 s when re-run from the frozen artifacts). Building the serving snapshot took 142.6 s on battery. Historical catalog requests are the expensive path: they are serialized so only one runs at a time, and each cutoff is cached afterwards.

## Artifacts and reproduction

The committed bundle in `artifacts/forecasting` contains the manifest with SHA-256 checksums, `selection.json`, `calibration.json`, pooled XGBoost models (`.ubj`) and ridge coefficients (`.json`) at cutoffs 2025-05-30 and 2025-06-29, the evaluation report, the frozen holdout predictions and the dataset-end serving snapshot. Pickle is not used. Commands, options and timings are in the [development guide](development.md#forecasting-artifacts).

The 2025-05-30 models serve every `as_of` from 2025-05-30 to 2025-06-28 and were used for the holdout. The 2025-06-29 models are refits on all data for the latest cutoff; their forecasts have no holdout evaluation.

## Independent-seed evaluation (Task 05.1)

The frozen artifacts were applied once, unchanged, to a dataset generated with seed 20261213 (same generator and calendar). Selected-model MASE for streams moved from 1.060 / 1.218 / 1.577 to 1.069 / 1.245 / 1.668 at 7 / 14 / 30 days. Skill against naive held at 7 and 14 days but fell from 10.8% to 5.3% at 30 days. The 30-day predictive ranking again found fewer breakouts than momentum. Details and caveats are in [forecasting_generalization.md](forecasting_generalization.md). Responses expose separate reliability evidence (`reliability`); see [forecasting_methodology.md](forecasting_methodology.md#reliability-metadata).

## Limitations

- Synthetic data only. Eight generated behavior profiles do not represent real streaming dynamics, promotions, releases or platform effects.
- The holdout covers the last 30 days of one dataset. The 30-day horizon has one origin.
- Tasks 03 and 04 analysed the same dataset, so the holdout is untouched by Task 05 choices but not pristine with respect to all project work.
- Selection is global per metric and horizon. Before 2025-05-30 the service uses ETS without intervals.
- Back-transformed paths approximate conditional medians; totals are not bias-corrected.
- ARIMA/SARIMA, an independently generated evaluation dataset and a calibrated breakout classifier were not implemented.
