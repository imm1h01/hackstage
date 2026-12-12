# Model selection

Rule `dev-macro-mase-1pct-simplest-1.0.0`, applied separately to each metric and horizon:

1. Score every candidate by development macro MASE on the common cells of the eligible development origins.
2. Drop candidates that produced fewer than 95% of the eligible cells.
3. Among candidates within 1% of the lowest score, choose the one with the lowest complexity rank (naive 0 … ensemble 7), then the lowest model ID.

Selection is global per metric and horizon. Per-artist selection was not attempted, because each artist has at most 11 development origins and choosing among 8 models on so few errors would mostly fit noise. The decision is frozen in `artifacts/forecasting/selection.json` together with every candidate score and coverage.

## XGBoost configuration

Two configurations were fixed before training and compared on mean development macro MASE across horizons, retraining the pooled model at every development origin.

| Configuration | Streams 7 / 14 / 30 d | Listeners 7 / 14 / 30 d |
| --- | --- | --- |
| depth 3, min child weight 50, 300 rounds | 1.598 / 2.001 / 3.030 | 1.606 / 1.995 / 2.989 |
| depth 5, min child weight 50, 300 rounds | **1.468 / 1.845 / 2.843** | **1.438 / 1.797 / 2.791** |

Depth 5 was chosen for both metrics. The experiment budget was limited to these two configurations. Because the configuration and the model were both chosen on the same development errors, the development scores of `xgboost_global` and the ensemble are slightly optimistic; the final holdout is not affected by this choice.

## Development scores and selections

Development macro MASE (lower is better). Bold marks the selection.

| Model | Streams 7 d | 14 d | 30 d | Listeners 7 d | 14 d | 30 d |
| --- | --- | --- | --- | --- | --- | --- |
| naive | 1.787 | 2.263 | 2.988 | 1.764 | 2.227 | 2.927 |
| seasonal_naive | 2.043 | 2.455 | 3.038 | 2.016 | 2.417 | 2.976 |
| moving_average_7 | 1.917 | 2.294 | 2.887 | 1.885 | 2.251 | 2.821 |
| robust_trend | 2.327 | 3.142 | 4.863 | 2.291 | 3.089 | 4.765 |
| ets | 1.362 | 1.942 | 2.877 | 1.338 | 1.890 | 2.770 |
| ridge_global | 1.988 | 2.365 | 3.214 | 1.888 | 2.188 | 2.901 |
| xgboost_global | 1.468 | 1.845 | 2.843 | 1.438 | 1.797 | 2.791 |
| ensemble_ets_xgboost | **1.265** | **1.745** | **2.673** | **1.240** | **1.698** | **2.606** |

The pre-declared equal-weight ensemble had the lowest development score for every metric and horizon and no other candidate was within 1%, so it was selected with reason `lowest_validation_score`. Its weights were fixed at 0.5 / 0.5 and never fitted. All candidates covered 100% of eligible development cells. ETS used AAdA or ANA for most fits; damped trend without seasonality was rarely chosen by AICc (`docs/forecasting_evaluation.json`, `ets_configurations`).

## Holdout check

On the final holdout the selected ensemble had the lowest macro MASE for five of six metric-horizon pairs. For 30-day listeners, `xgboost_global` was lower (1.501 versus 1.536). The holdout winner is reported as `best_holdout_model_in_hindsight` for transparency and was not used to change the selection. On the holdout, the ridge model was worse than the 7-day moving average at every horizon and the damped Theil–Sen trend was the weakest candidate at 14 and 30 days; both remain in the leaderboard.

See [Forecasting](forecasting.md) for holdout results and [Forecast uncertainty](forecast_uncertainty.md) for interval calibration.
