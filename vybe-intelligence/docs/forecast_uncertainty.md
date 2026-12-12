# Forecast uncertainty

Calibration `split-conformal-normalized-log-1.0.0` produces experimental prediction intervals for individual future daily values at nominal 80% and 95%. They are not confidence intervals for a mean, and nominal coverage is not guaranteed.

## Method

1. For every model, metric, development origin and step `h`, compute the absolute residual on the `log1p` scale: `|log1p(actual) − log1p(forecast)|`.
2. Divide it by the artist's scale at the origin: `s = max(volatility_28, 0.02)`, the standard deviation of the last 28 daily log changes. This lets volatile series receive wider intervals than steady ones.
3. For each step, take the finite-sample conformal quantile `q_h` at rank `ceil((n + 1) × level)` of the `n` normalized residuals, then make the quantiles non-decreasing across steps.
4. At serving time the bounds are `expm1(log1p(point) ± q_h × s)`, with the lower bound floored at zero.

The end-block interval for the growth range uses its own quantile of the normalized absolute error of the 7-day end-block mean, per horizon. `growth_lower_pct` and `growth_upper_pct` apply the growth formula to that range. The conservative predictive ranking orders by `growth_lower_pct`.

Calibration uses only development residuals with targets on or before 2025-05-30 (1,320 streams residuals per step at 7 days, 120 artists × 11 origins) and is frozen in `artifacts/forecasting/calibration.json` before the holdout. Intervals are unavailable before the selection cutoff, because the calibration evidence postdates those dates, and whenever the artist scale or enough calibration samples are missing. The response then states `unavailable_reason`.

## Measured holdout coverage

Selected model (`ensemble_ets_xgboost`), final holdout, synthetic data. Daily coverage is the share of daily actuals inside the interval; end-block coverage applies to the 7-day end-block mean. Relative width is the mean interval width divided by the mean actual value.

| Metric | Horizon | 80% daily | 80% end block | 80% rel. width | 95% daily | 95% end block | 95% rel. width |
| --- | --- | --- | --- | --- | --- | --- | --- |
| streams | 7 d | 0.820 | 0.831 | 0.38 | 0.969 | 0.981 | 0.74 |
| streams | 14 d | 0.859 | 0.917 | 0.52 | 0.979 | 0.994 | 1.48 |
| streams | 30 d | 0.897 | 0.817 | 0.76 | 0.995 | 1.000 | 4.30 |
| listeners | 7 d | 0.816 | 0.810 | 0.38 | 0.969 | 0.985 | 0.74 |
| listeners | 14 d | 0.857 | 0.919 | 0.51 | 0.979 | 0.994 | 1.46 |
| listeners | 30 d | 0.895 | 0.833 | 0.75 | 0.995 | 1.000 | 3.97 |

At 7 days, coverage is close to nominal. At 14 and 30 days the intervals over-cover: they are wider than necessary on this holdout, and the 95% interval at 30 days is very wide (about four times the mean level). This reflects the larger, regime-dependent errors of the development period, when several profiles changed level. The 30-day figures come from a single origin of 120 forecasts.

## Limitations

- Split-conformal guarantees assume exchangeable residuals. Daily series are autocorrelated and regimes shift, so the guarantee does not hold here.
- One quantile per step and metric is pooled across artists; the volatility scale is the only artist-specific adjustment.
- Daily intervals are marginal per day. They do not describe the uncertainty of a whole path or of a horizon total.
- Calibration was performed on synthetic behavior profiles and says nothing about real streaming data.

## Methodology audit (Task 05.1)

The audit reviews the frozen method; it changes no calibration.

| Component | Finding | Consequence |
| --- | --- | --- |
| Residual scaling | Residuals are divided by `max(volatility_28, 0.02)`, the spread of *daily* log changes. | The scale measures day-to-day noise, not the level drift that dominates long-horizon errors. The pooled step quantile has to absorb drift, so it grows with the step. |
| Quantile | Order statistic at rank `ceil((n + 1) × level)` per step. | It is exact for the stored sample. The finite-sample coverage guarantee needs exchangeable residuals, which these are not (next rows). |
| Sample dependence | 1,320 residuals per step at 7 days come from 11 origins × 120 artists. Residuals from one origin share a period and the generator's regime timing, and steps of one path are autocorrelated. | The effective sample is much smaller than `n`. The upper quantiles are driven by the few origins whose windows contain regime changes. |
| Development regimes | Development targets include the generator's flash-spike period (around day 75) and late-surge transition (around day 138). The holdout follows them. | This likely explains the over-coverage at 14 and 30 days: errors were larger during calibration than afterwards. It is a hypothesis consistent with the profile breakdown, not a proven cause. |
| Monotone adjustment | Running maximum over steps. | Bands never narrow at later steps and can be wider than a single step's residuals require. |
| Back-transform | Symmetric in log1p, `expm1(log1p(point) ± q·s)`. | Relative width is about `2·sinh(q·s)`, so it grows exponentially in `q·s`. The measured 30-day, 95% relative width of 4.3 corresponds to a constant `q·s` of about 1.5, so modest growth in `q·s` produces bands several times the level. Bands are asymmetric on the original scale. |
| Reuse of development errors | Selection and calibration use the same development residuals. Each model is calibrated separately, but the selected model is the one with the lowest development errors. | Selecting the winner can make its calibration slightly optimistic. The observed over-coverage suggests this effect is small here. |
| Fallback | Every candidate has its own frozen calibration table, and the service uses the table of the model actually used. | Fallback forecasts receive bands calibrated for that fallback model. |
| Guarantees | None for dependent, regime-shifting daily series. | Coverage is reported as an empirical, marginal, catalog-level rate. It is not a per-artist confidence and not simultaneous trajectory coverage. |

## Interval scores (Task 05.1)

Winkler interval score for a central `1 − α` interval: `(upper − lower) + (2/α)·(lower − actual)` if the actual is below the band, `+ (2/α)·(actual − upper)` if above. Lower is better. It rewards narrow bands and penalises misses, so a wide band with high coverage does not score well automatically. It is reported as the mean per daily point, and relative to the mean actual value of the same points for comparability across artists. It is recomputed from the frozen holdout predictions, frozen calibration and each origin's volatility scale. The recomputed coverage matches the frozen report in every case.

Canonical final holdout, streams, relative interval score:

| Model | 7 d 80% | 7 d 95% | 14 d 80% | 14 d 95% | 30 d 80% | 30 d 95% |
| --- | --- | --- | --- | --- | --- | --- |
| ensemble_ets_xgboost (selected) | 0.459 | 0.715 | 0.581 | 1.308 | 0.808 | 3.397 |
| xgboost_global | 0.495 | 0.806 | 0.579 | 1.285 | 0.721 | 2.943 |
| ets | 0.549 | 1.009 | 0.748 | 2.113 | 1.252 | 5.348 |
| moving_average_7 | 0.737 | 1.547 | 0.901 | 2.363 | 0.956 | 3.845 |
| naive | 0.789 | 1.343 | 0.939 | 2.322 | 1.181 | 5.190 |

The selected ensemble scores best at 7 days. At 14 days it roughly ties with XGBoost. At 30 days XGBoost alone scores better at both levels. Independent-seed scores follow the same pattern ([forecasting_generalization.md](forecasting_generalization.md)). Recalibration and model changes were out of scope and were not attempted.

## Display guidance

Show the 80% band by default; the API default is also 80%. Keep 95% as an explicit option. Show the forecast's own `reliability.interval_calibration.forecast_interval_relative_width` and the `wide_prediction_interval` warning beside any band.
