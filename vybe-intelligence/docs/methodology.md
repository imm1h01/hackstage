# Trend DNA methodology

[Unified Intelligence](architecture.md) composes the existing engines at one cutoff. Its catalog overview reuses the Market Radar complete-cohort comparison. [Cross-service semantics](../integration/CROSS_SERVICE_HANDOFF.md)

The selected forecasting ensemble's canonical streams WAPE is 10.0%, 11.3% and 13.8% at 7, 14 and 30 days. An independent seed of the same generator gives 10.4%, 11.6% and 13.8%. Its 7-day streams MASE was 1.069 against 1.698 for naive, approximately 37% lower. All figures describe synthetic data. The 30-day holdout uses one origin, and the 30-day breakout ranking and long-horizon interval width remain limitations. [Canonical evaluation](forecasting_evaluation.json) · [Independent evaluation](forecasting_generalization.md)

The [Strategic Recommendations methodology](recommendations.md) describes the versioned criteria that turn observed Trend DNA and other analytical evidence into actions and risks for review.

The [Market Intelligence methodology](market_intelligence.md) defines balanced-catalog stream growth, concentration and the weighted opportunity score.

The [Artist Similarity methodology](similarity.md) defines fixed weighted distances on selected Trend DNA scores, aligned stream trajectory comparisons and the catalog PCA projection.

The [Breakout scoring methodology](breakout_scoring.md) describes the separate composite, volume regularization, and treatment of shared feature inputs.

The [Forecasting methodology](forecasting_methodology.md) describes the experimental predictive engine, with [model selection](model_selection.md), [forecast uncertainty](forecast_uncertainty.md) and measured results in [Forecasting](forecasting.md). Trend DNA and lifecycle values enter forecasting only as causal features computed at each forecast origin.

The [Lifecycle methodology](lifecycle.md) describes causal smoothing, state confirmations and temporal feature availability. [Change points](change_point_detection.md) and [Regimes](regime_detection.md) document the distinction between historical detection and retrospective boundaries.

`trend-dna-1.0.0` uses fixed normalizations. Scores are finite and bounded between 0 and 100. A score of 50 is neutral for signed growth, signed acceleration and direction persistence. Score directions describe the named indicator. For example, increased anomaly scores indicate larger statistical deviations. Public feature measurements, scores and numerical evidence are rounded to ten decimal places.

## Formulas

Let `x` be calendar-aligned daily streams and `L = log(1 + x)`. `P` and `R` are the medians in the first and last floor(window / 2) calendar days. An odd window omits its central day for half-to-half comparisons. Unless specified otherwise, a segment requires at least ceiling(75% of its calendar slots) valid values. `clip(v, a, b)` limits `v` to the interval from `a` to `b`.

| Indicator | Raw calculation and evidence | Score |
| --- | --- | --- |
| Momentum | `100 × (R − P) / P` percent. Each half needs at least two valid days and coverage. Zero previous median gives an unavailable growth rate. | `50 + 50 × tanh((log(1 + R) − log(1 + P)) / log(2))` |
| Acceleration | Fit each half with the median of all distinct pairwise stream slopes `(x[j] − x[i]) / (j − i)`. Each half needs at least three valid days and coverage. Raw is `100 × (recent slope − previous slope) / (1 + window median)`. Elapsed days retain their calendar spacing across gaps. | `50 + 50 × tanh(raw / 5)` |
| Consistency | Use adjacent valid daily changes in `L`. Require coverage of possible pairs and at least three pairs. Let `d = 1.4826 × MAD` of those changes. Let `r` be the share of changes opposite the median direction by more than 0.01 log units. When the median is within ±0.01, use the share outside that band. Raw is `exp(−d / 0.1) × (1 − 0.5r)`. | `100 × raw` |
| Virality | Peak positive robust z among flagged stream events in the window. Evidence includes observed streams, baseline, event count and peak date. | `100 × (1 − exp(−raw / 8))` |
| Engagement quality | Sum saves divided by sum listeners on paired days. Require coverage, at least three paired days and positive total listener exposure. Each listener count represents a daily exposure count. The single streaming rate carries 100% weight. | `100 × min(raw / 0.25, 1)` |
| Cross-platform spread | For each eligible independent channel, calculate `g = max(0, log(1 + R) − log(1 + P))`. With at least two eligible channels and positive total growth, let `p = g / sum(g)`. Raw is `−sum(p × log(p)) / log(number of eligible channels)`, with zero terms omitted from the numerator. The denominator includes eligible channels with zero growth. The current dataset has one channel and returns null. | `100 × raw` |
| Audience loyalty proxy | Sum streams divided by sum listeners on paired days. Apply the same coverage and denominator rules as engagement. This measures stream intensity per counted listener-day. Individual retention requires user-level data. | `100 × clip((raw − 1) / 2, 0, 1)` |
| Growth sustainability | Let `p` be the fraction of block transitions classified as positive. Let `s` be consistency raw, and `e` be positive flagged excess streams divided by total window streams (zero when total streams is zero). Raw is `p × mean(s, 1 − min(e, 1), spread)`. When spread is unavailable, average the first two terms and mark quality limited. At least 75% of days need eligible anomaly baselines. | `100 × raw` |
| Saturation risk | The dataset lacks market saturation levels and temporal change measurements. | Null, higher scores would indicate greater risk |
| Market fit | The dataset lacks independent genre-market interest and associated artist-market activity. | Null |
| Trend persistence | Split the window into four near-equal consecutive calendar blocks, assigning extra days to earlier blocks. Each block needs coverage. Compare consecutive block medians on the log scale. Mark changes above 0.02 as positive, below −0.02 as negative, and the rest as flat. Raw is `(positive − negative) / 3`. Evidence reports all three counts, distinguishing flat activity from offsetting reversals. | `50 × (1 + raw)` |
| Anomaly score | Peak absolute robust z among flagged events. | `100 × (1 − exp(−raw / 8))` |

MAD is median absolute deviation from the median. Estimating each slope as the median over pairs follows the Theil–Sen slope method. [SciPy method reference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.theilslopes.html), [NumPy median reference](https://numpy.org/doc/stable/reference/generated/numpy.median.html)

## Anomalies

For each target date, collect valid stream counts from the preceding 28 calendar days. Require seven prior valid counts. The baseline `b` is their median. Compute signed deviation `x − b` and `z = (x − b) / max(1.4826 × MAD, 1, 0.05 × b)`. The floors avoid division by zero and temper small deviations at high activity levels. Flag `abs(z) ≥ 4`. Events are ordered oldest first and come from streams only, avoiding parallel flags across nested measurements. The detector threshold is configurable in code and fixed at 4 for this API feature version.

Severity uses the anomaly score transformation on `abs(z)`. Virality and the anomaly score return zero when eligible days exist but no matching events were flagged. Both return null when no day has a usable baseline. These are pointwise deviations from a local baseline. Seasonality, lasting changes in level and variance can affect flag counts.

## Signals

Positive momentum requires raw growth of at least 5%. Among those windows, acceleration of at least 1 triggers accelerating growth and consistency of at least 0.70 triggers stable growth. Consistency at or below 0.45 triggers high volatility. When spread is available, values at or below 0.35 indicate concentrated growth and values at or above 0.70 indicate broad channel growth. For each anomaly sign, the strongest event produces a signal. Magnitude 8 or greater gives high severity, and other flags give warning severity. Saturation signals require saturation measurements. Signal statements summarize observations and carry their numerical evidence.
