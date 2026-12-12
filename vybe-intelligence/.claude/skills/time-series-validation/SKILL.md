---
name: time-series-validation
description: Rules for point-in-time features, chronological training, purged splits, holdout evaluation and interval calibration in VYBE forecasting. Use when changing forecasting features, models, backtests, selection or prediction intervals.
---

# Time-series validation

1. **Point-in-time features.** A row for origin `T` may read observations dated `<= T` only. Use trailing windows, never centered ones. Trend DNA filters by `as_of`; lifecycle points come from one forward pass, so `points[T]` equals a timeline computed at cutoff `T`. Retrospective regimes are never features.
2. **Completed targets.** A model trained at cutoff `C` uses rows with `origin + step <= C`. Validation targets start at `origin + 1`.
3. **Chronological splits.** Development origins come first, then the frozen final holdout. Never use random splits. Derive split dates from the dataset summary (`app/intelligence/forecasting/config.py`).
4. **Frozen decisions.** Hyperparameters, model selection, ensemble weights and conformal quantiles use development outcomes only. Holdout evaluation reads them and never writes them.
5. **Held-out evaluation.** Compare every candidate on the same artist-origin-step cells. Report coverage separately, along with macro (artist-level) and volume-weighted results.
6. **Metrics.** MAE, RMSE, WAPE (`sum|e| / sum|y|`), MASE scaled by the in-sample lag-1 naive MAE of each training series, bias, and three-class directional accuracy against a stated flat band. Never present `100 - WAPE` as accuracy.
7. **Intervals.** Use split-conformal absolute log residuals from development predictions, per step, made monotone across steps. Report nominal and empirical holdout coverage. Coverage is not guaranteed for dependent or shifting series.
8. **Reproducibility.** Fix seeds and thread counts. Record dataset checksum, feature schema, configuration and dependency versions in the artifact manifest.
9. **Leakage tests.** Poisoning observations after `T` must not change a forecast issued at `T`. Runtime code must never read `evaluation.parquet`.
