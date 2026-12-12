# Breakout Potential

`breakout-1.0.0` is a deterministic opportunity heuristic on synthetic historical music activity. Its 0–100 scale represents evidence under the rules below. Probability, commercial outcomes and individual listener retention require separate evidence and validation.

## Scoring components

| Component | Weight | Scoring input |
| --- | ---: | --- |
| Momentum | 30% | Volume-adjusted Trend DNA momentum |
| Acceleration | 25% | Volume-adjusted Trend DNA acceleration |
| Trend persistence | 20% | Trend DNA persistence |
| Consistency | 15% | Trend DNA consistency |
| Engagement quality | 5% | Trend DNA save rate score |
| Audience loyalty proxy | 5% | Trend DNA stream intensity score |

The original proposal assigned 20% to growth sustainability. Sustainability already combines persistence, consistency, spike dependence and channel spread where available. Keeping it in the fragility adjustment and reallocating its 20 points to momentum (+5), acceleration (+5), persistence (+5), and consistency (+5) reduces double-counting in the base score. Momentum and acceleration still share stream history, and engagement and loyalty share a listener-day denominator. These are complementary views of correlated inputs.

The original momentum rate has a previous-median denominator, and acceleration normalizes a change in slope by the window median plus one. Small stream counts can make either signal sensitive to small absolute changes. The scoring layer uses `50 + (normalized − 50) × m / (m + 100)` for the two inputs, with `m` the previous-half median for momentum and window median for acceleration. The fixed 100-stream prior shrinks low-volume signals toward neutral without adding points for popularity. The feature API keeps its original semantics.

## Exact arithmetic and eligibility

Let `w_i` be the configured weights and `s_i` the usable scoring inputs. Weighted coverage `C = sum(w_i)` across usable inputs. Require `C ≥ 0.80` plus momentum, acceleration, and persistence. Boundary comparisons tolerate floating-point error up to `1e-12`. Compatible inputs have a finite 0–100 score, an available Trend DNA quality status, and direction `higher_is_stronger`. The two adjusted components also require finite nonnegative volume evidence.

- Effective weight is `w_i/C`. Contribution is `s_i × w_i/C`. Base is the sum of contributions. When the base is withheld, effective weights and contributions are null.
- Fragility is `15 × (virality/100) × (1 − sustainability/100) × (1 − persistence/100)` using original Trend DNA scores. Each term must be available. High virality with strong persistence or sustainability produces a small penalty.
- The final score is `clamp(base − penalty, 0, 100)` when both terms exist. A base without a penalty yields `unadjusted` and a null final score and category. An unavailable base yields `unavailable`. The penalty can still be assessed independently when its inputs exist.
- The strongest contributors have the highest awarded score points. The largest weaknesses have the highest shortfall relative to each component's available maximum `100 × effective weight`. Every component can be rendered directly from its points, maximum and shortfall. Scoring and ranking use full floating-point precision from the published Trend DNA values. Round only for display.

Category boundaries are lower-inclusive and upper-exclusive, except that the last band includes 100. `low_potential` covers 0–<40, `moderate_potential` 40–<55, `promising` 55–<70, `high_potential` 70–<85, and `exceptional_signals` 85–100.

Coverage reports the share of configured weight supported by the inputs. Confidence also carries valid day counts, anomaly baseline coverage, essential-feature availability and penalty availability. Its quality is unavailable when the base is withheld. It is limited when underlying data or usable scoring inputs are limited, components are missing or fragility is unavailable. The current sustainability formula marks the one-channel fallback as limited. Cross-platform spread, saturation and market-fit features retain their own unavailable statuses.

## Descriptive risks

Rules use the original normalized feature scores. A missing required score yields `unavailable`. A supported rule outside its trigger yields `not_detected` with null severity. Thresholds for present rules are below.

| Risk | Moderate condition | High condition |
| --- | --- | --- |
| Negative momentum | Momentum below 45 | Below 30 |
| Decelerating growth | Acceleration below 40 | Below 25 |
| Low growth persistence | Persistence below 45 | Below 25 |
| High volatility | Consistency below 20 | Below 8 |
| Unstable growth | Momentum above 55 and consistency below 20 | Present with consistency below 8 |
| Isolated viral spike | Virality at least 50, sustainability below 40 and persistence at most 55 | Present with virality at least 80 and sustainability below 25 |
| Insufficient history | Fewer than 75% of days observed | Fewer than 50% |
| Incomplete feature coverage | Any scoring component missing | Below required coverage or an essential feature missing |

## Rankings, history and sensitivity

Breakout rankings require an available final score. Momentum rankings use the original Trend DNA momentum and allow artists with unavailable composite scores when momentum and the requested weighted coverage are available. The default request threshold is 0.80 for both. Raising it restricts either leaderboard. Lowering it cannot override the model's intrinsic breakout minimum. Filter by genre and artist country before scoring. The market filter is an alias for the catalog country. Ties use ascending artist ID. Positions start at 1 within the eligible filtered cohort, before pagination. Exclusion counts assign each artist to one reason.

Comparison evaluates two to five unique artist IDs at one cutoff, window, dataset and pair of model versions. Differences use left minus right in input order and remain null if either final score is missing. History starts on `start_date` and advances by `interval_days` through `end_date` inclusive when it falls on the sampling grid. Limits are 180 inclusive calendar days and 60 points. Every point uses its own cutoff and can be unavailable.

Sensitivity modifies one normalized value by ±10 points by default, capped at 0–100. The requested perturbation must be greater than zero and at most 25. The perturbation is applied before volume adjustment, then the score and penalty are recalculated. Scenarios cover usable scoring inputs and available penalty drivers. Other measured inputs and their derived values stay fixed, so the resulting combinations can be unlike those found in the data. The output shows numerical sensitivity of the formula.

## Synthetic retrospective evaluation

`scripts/evaluate_breakout.py` freezes scores and baselines at each cutoff before calculating outcomes. The target is percent change from mean daily streams on days −7 through −1 to mean daily streams on days +24 through +30. Each mean requires a complete seven-day block and the target denominator must be positive. Recent growth compares days −13 through −7 with −6 through 0. Current popularity uses mean streams from −6 through 0. The remaining baseline uses original normalized momentum.

Every method uses the same eligible cohort within a cutoff. Spearman is Pearson correlation on average ranks for ties. A constant rank series or fewer than three eligible observations yields null. Top-k lift is top-k mean future growth minus cohort mean. Positive-growth enrichment divides the top-k positive share by the cohort positive share when that denominator is nonzero. Private synthetic labels are joined after scoring for the descriptive group summaries. [Spearman rank reference](https://stat.ethz.ch/education/semesters/ss2010/regression/RegressionEnglish.pdf#page=31)

The reproducible machine-readable report is [breakout_evaluation.json](breakout_evaluation.json). At 30 days and top k = 10, all 120 artists were eligible at each of the four cutoffs. Breakout led the three baseline Spearman correlations on May 15 only. It also selected a top ten with −68.93% mean future growth on March 16, while the full eligible cohort gained 14.50%. The weights and thresholds were fixed before this comparison.

## Benchmarks

`scripts/benchmark_breakout.py` starts a temporary loopback HTTP server, checks response snapshots, then measures wall-clock request time through response body receipt on one persistent HTTP connection. Cold individual scores use distinct cutoffs. Cold rankings sort 120 artists per cutoff and emit a 10-item page. The warm ranking test pages a cached cutoff. History samples five time points with distinct dates, and sensitivity recalculates scenarios using warm input features. It reports sample count, median and linearly interpolated p95 for each run. These figures vary with hardware and process load. [Python quantiles reference](https://docs.python.org/3/library/statistics.html#statistics.quantiles)
