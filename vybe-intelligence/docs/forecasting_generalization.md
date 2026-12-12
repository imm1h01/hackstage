# Forecast generalization: independent synthetic evaluation

Protocol `independent-synthetic-transfer-1.0.0` completed on 2026-12-12. The handover audit matched the protocol, dataset and artifact hashes and verified counts and metrics for all six metric and horizon combinations. The recorded run is the source of the [independent evaluation results](forecasting_independent_evaluation.json). The [Task 05 final holdout](forecasting_evaluation.json) is unchanged.

All data is synthetic. This is evidence of transfer to unseen trajectories **from the same generator**, not real-world validation.

## Question

Do the frozen Task 05 forecasting artifacts perform on newly generated artist trajectories as they did on the canonical holdout?

## Protocol (frozen before generation)

| Item | Value |
| --- | --- |
| Generator | `scripts/generate_dataset.py`, unchanged: 120 artists × 180 days |
| Seed | 20261213 (canonical: 20261212) |
| Calendar | 2025-01-01 to 2025-06-29, the canonical span |
| Frozen artifacts | Pooled XGBoost and ridge trained on canonical targets ≤ 2025-05-30; frozen selection, calibration and 0.5/0.5 ensemble weights; feature schema `forecast-features-1.0.0` |
| Local fits | Naive, seasonal naive, moving average, robust trend and ETS (AICc over the frozen ANN/AAdN/ANA/AAdA set), each fitted on the series up to its own origin |
| Origins | The canonical holdout origins: 7 d 2025-05-30, 06-06, 06-13, 06-20; 14 d the first three; 30 d 2025-05-30 |
| Targets | Daily values; end-block growth; up/flat/down within ±5% on log1p; breakout event = growth ≥ 20% with a 7-day baseline ≥ 100/day |
| Metrics | Streams and listeners, every candidate, identical artist-origin cells |

The script writes `protocol.json` to the workspace before generating data and refuses to run if a stored protocol differs. No model, threshold, weight, calibration or rule was changed after the run.

**Why the same calendar.** The generator draws profile assignment, baselines, noise and ratios from the seed, but its eight profile curves and its weekly cycle are fixed functions of the day index. The frozen models also use weekday features. Shifting the calendar would misalign the weekly cycle with those features; using later dates would not create new regime timing. Evaluating at the canonical holdout positions keeps every target after the last day the pooled models were trained on.

## Frozen-artifact adapter

`scripts/evaluate_forecasting_independent.py`:

1. Checks the canonical bundle against the canonical dataset with production `compatibility_issues` and verifies the SHA-256 checksum of each artifact used by the evaluation.
2. Loads the 2025-05-30 pooled models through the checksum-verified loader. It refuses a model whose training cutoff is after the first origin, and `run_global` refuses any model trained after an origin.
3. Computes features for the independent dataset with the production feature code, then applies the frozen parameters.
4. Writes the regenerable dataset to the ignored `.evaluation/` workspace and refuses workspaces inside `data/` or `artifacts/`.

The production service is unchanged and still rejects the bundle for any other dataset (`dataset_id_mismatch`). A test covers this. Independent labels appear only in the offline profile breakdown, never as inputs or API output.

## Is the new dataset different?

| Check | Result |
| --- | --- |
| Identical daily streams values (same artist ID and date) | 0.01% |
| Median correlation of log streams, same artist ID | 0.056 |
| Mean absolute log difference, same artist ID | 0.88 |
| Same profile for the same artist ID | 12.5% (chance level for 8 profiles) |
| Mean normalized shape correlation per profile (offline) | 0.91 to 0.999 |

Individual trajectories are new. Each profile's shape and timing repeat, which is the main limitation of this evidence.

## Samples

| Horizon | Origins | Forecast paths per model and metric | Daily points per model and metric | Excluded |
| --- | --- | --- | --- | --- |
| 7 d | 4 | 480 | 3,360 | 0 |
| 14 d | 3 | 360 | 5,040 | 0 |
| 30 d | 1 | 120 | 3,600 | 0 |

Every candidate produced every forecast. The ranking cohort excluded one listener series below the 100/day activity floor at 2025-06-20. Forecasts from one origin share a period and regime timing, so they are correlated. Origins 7 days apart overlap in their 14-day targets. The 30-day result is one origin.

## Forecast accuracy

Selected model `ensemble_ets_xgboost`, macro MASE (lower is better). Skill = 1 − model MASE / naive MASE on identical cells.

| Metric | Horizon | Canonical holdout MASE | Independent MASE | Independent naive MASE | Skill vs naive: canonical → independent | Independent WAPE | Independent directional accuracy (always-flat) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| streams | 7 d | 1.060 | 1.069 | 1.698 | 36.0% → 37.1% | 0.104 | 0.617 (0.510) |
| streams | 14 d | 1.218 | 1.245 | 1.855 | 33.5% → 32.9% | 0.116 | 0.611 (0.422) |
| streams | 30 d | 1.577 | 1.668 | 1.762 | 10.8% → 5.3% | 0.138 | 0.550 (0.417) |
| listeners | 7 d | 1.037 | 1.059 | 1.690 | 36.2% → 37.4% | 0.106 | 0.640 (0.515) |
| listeners | 14 d | 1.191 | 1.227 | 1.841 | 33.9% → 33.4% | 0.118 | 0.600 (0.397) |
| listeners | 30 d | 1.536 | 1.624 | 1.748 | 11.7% → 7.1% | 0.139 | 0.558 (0.408) |

Streams, independent data, every candidate (MASE):

| Model | 7 d | 14 d | 30 d |
| --- | --- | --- | --- |
| ensemble_ets_xgboost | 1.069 | 1.245 | 1.668 |
| ets | 1.148 | 1.454 | 2.492 |
| xgboost_global | 1.245 | 1.481 | 1.831 |
| moving_average_7 | 1.384 | 1.644 | 1.791 |
| seasonal_naive | 1.539 | 1.740 | 1.923 |
| naive | 1.698 | 1.855 | 1.762 |
| robust_trend | 1.686 | 2.391 | 3.332 |
| ridge_global | 1.758 | 1.871 | 2.288 |

Findings:

- At 7 and 14 days the frozen ensemble transfers with almost unchanged skill against naive, seasonal naive and the 7-day moving average.
- At 30 days skill against naive halves: 5.3% for streams, 7.1% for listeners. **Alone, XGBoost is worse than naive at 30 days** (1.831 vs 1.762 for streams), and so is ETS (2.492). Only their combination stays below naive.
- Aggregate MASE stays above 1 at every horizon. Median MASE is below 1 at 7 days (0.870 for streams).
- Per-origin MASE varies (streams 7 d: 0.97 to 1.14), so single-origin figures are unstable.
- Offline profile breakdown: at 30 days the ensemble is worse than naive for `late_surge` (streams 4.40 vs 2.91) and `cyclic` (2.98 vs 2.57), and for listeners also `steady` (1.15 vs 1.09). The `late_surge` and `cyclic` weaknesses replicate the canonical finding.

## Predictive ranking

Means over origins, streams. Precision@10 = share of the top 10 with a realised breakout event.

| Horizon | Events per origin | Predictive expected growth: Spearman / precision@10 / recall@10 | Best reference (precision@10) |
| --- | --- | --- | --- |
| 7 d | 18, 8, 0, 2 | 0.550 / 0.325 / 0.435 | recent growth (0.025) |
| 14 d | 27, 0, 0 | 0.597 / 0.333 / 0.370 | momentum and recent growth (0.100) |
| 30 d | 12 | 0.559 / 0.200 / 0.167 | momentum (0.500) |

For listeners at 30 days, predictive precision@10 is 0.000 against momentum 0.400 and popularity 0.400. **The weak 30-day predictive breakout ranking replicates on independent data.** At 7 and 14 days the predictive ordering again beats every descriptive reference. Origins with no events still contribute a precision of 0 to the means, so the event counts above matter for interpretation. The ranking definition was not changed.

## Prediction intervals

Frozen calibration, independent data, selected model, streams. Interval score: Winkler, relative to the mean actual value of the same points.

| Horizon | 80% daily coverage | 80% rel. width | 80% rel. interval score | 95% daily coverage | 95% rel. width | 95% rel. interval score |
| --- | --- | --- | --- | --- | --- | --- |
| 7 d | 0.823 | 0.39 | 0.474 | 0.971 | 0.77 | 0.752 |
| 14 d | 0.859 | 0.54 | 0.608 | 0.981 | 1.67 | 1.555 |
| 30 d | 0.887 | 0.79 | 0.849 | 0.992 | 5.39 | 4.817 |

Coverage is near nominal at 7 days and over-covers at 14 and 30 days, as on the canonical holdout. The 30-day 95% band is even wider here (5.4 times the level). Misses fall below the lower bound more often than above the upper bound (7 days, 80%: 11.1% vs 6.7%). Listeners behave alike. At 30 days the XGBoost member has a better interval score than the ensemble (80%: 0.819 vs 0.849), as on the canonical holdout. This is reported, not acted on.

## Runtime

113.0 s on battery with 4 worker processes: generation 0.2 s, feature store 31.6 s, local models 61.1 s, frozen pooled models 1.0 s, metrics 5.2 s, ranking 8.2 s, canonical interval scores 4.9 s.

## Limitations

- Same generator, same regime timing, same calendar. The pooled models saw the same curve shapes up to the equivalent day index during canonical training, though never after it.
- One seed. One 30-day origin.
- A new seed does not remove generator-specific bias. Nothing here measures real-world accuracy.
