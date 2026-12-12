# Lifecycle and temporal trends

`lifecycle-1.0.0` describes observed synthetic artist activity. Daily streams are the default metric. Daily listeners are independently supported. Each response identifies its metric, unit, window, cutoff, provenance and algorithm version. Private simulation labels are joined only in the offline evaluator.

## Preparation and evidence

The engine filters dates through the inclusive cutoff before validation and sorts the surviving measurements. It aligns observations to calendar days. Null and absent days are missing. Nonfinite, nonnumeric or negative values are invalid, and all values on a duplicated date are excluded. None of these slots is filled with a measurement. Coverage reports each category separately. After 90 trailing days without observations, a distant cutoff extends the unavailable run without allocating unused calendar slots.

- Seven-day trailing means and medians require five valid observations and a valid current day. EWMA uses `m = 0.25 × x + 0.75 × previous_m`, starts with the first observation, and seeds again after a gap. Each smoother is trailing. [NIST EWMA reference](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc324.htm)
- Trend uses the median pairwise slope of `log(1 + median_7 / 25)`, with real elapsed day differences. The short and medium fits use 7 and 14 calendar days and require 5 and 10 usable smoothed values. Long slope uses the selected 7, 14, 30, 60 or 90 days and requires at least 70% coverage and five values. These slopes are log units per day. [Theil–Sen slope reference](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.theilslopes.html)
- Acceleration is `(current short slope − short slope seven days earlier) / 7`, in log units per day squared. Divergence is short minus long slope. Relative growth is `100 × (recent median − prior median) / (prior median + 25)` using consecutive raw seven-day windows with at least five values each.
- Dispersion is `1.4826 × MAD` of medium-window residuals. The separate raw residual uses the 14-day log raw counts after subtracting the medium slope times each observed date offset. Consistency is `100 × exp(−smoothed_dispersion / .15)`. Trend strength is `100 × (1 − exp(−|medium slope| / .025))`. The latter measures slope magnitude on a fixed scale. Neither scale estimates classification probability.
- Persistence uses seven-day differences in smoothed log activity across the trailing 21 days. At least five pairs must exist. Positive and negative persistence are fractions exceeding +.01 or below −.01, respectively. Medium slope above .004 is positive and below −.004 negative. Values between those thresholds are flat.

The requested start/end fields describe the nominal measurement window. State durations, drawdown, events and transitions use all observed history up to the cutoff. Activity, coverage and trend evidence describe each sampled day.

## State rules

The first matching applicable rule wins. Slope thresholds use log units per day. Raw residual dispersion is in log units.

| Priority | Candidate | Rule |
|---:|---|---|
| 1 | `insufficient_data` | Missing/invalid current slot, less than max(7, ceil(75% of window)) valid days, or unavailable short slope, medium slope or current trailing median. |
| 2 | `viral` | A detected positive event is open and less than 14 days old. Later sustained elevation remains in the event record. |
| 3 | `recovery` | Active confirmed recovery as defined below. |
| 4 | `declining` | Medium slope ≤ −.008, short slope ≤ −.003 and negative persistence ≥ .60. |
| 5 | `peak` | A peak was confirmed within 4 calendar days, medium slope ≥ −.003 and short slope ≤ .003. |
| 6 | `dormant` | Current trailing median and the prior 14-day baseline excluding the latest 7 days are ≤10. Both slope magnitudes are ≤.003. The prior baseline requires 11 values. |
| 7 | `accelerating` | Short slope ≥ .017, medium ≥ .008, seven-day short-slope improvement ≥ .004 and positive persistence ≥ .60. |
| 8 | `emerging` / `rising` | Both slopes ≥ .004 and positive persistence ≥ .60. Emerging also requires short minus medium ≥ .002, a recent median at least `.30 × max(25, prior baseline)` above that baseline, and a current state of dormant, stable, emerging, insufficient or uncertain. Otherwise rising. |
| 9 | Directional hysteresis | Declining holds with medium ≤ −.004 and negative short slope. A previous rising, accelerating or emerging state maintains the rising candidate while medium ≥ .002 and short is positive. |
| 10 | `stable` | Medium magnitude ≤ .004, short magnitude ≤ .007 and smoothed residual dispersion ≤ .15. While already stable, the slope exit bounds widen to .006 and .009. |
| 11 | `uncertain` | Sufficient activity exists and the directional rules do not resolve a state. |

The state machine evaluates each calendar date once in chronological order. Changing the candidate resets its confirmation count. Ordinary transitions require three consecutive days, and uncertainty requires five. Insufficient data takes effect immediately and breaks a confirmation run. A viral onset with robust z ≥ 8 can take effect immediately. Peak and recovery evidence already include their own confirmation periods, so those candidates can take effect immediately too. The first resolved state is left-censored with a null entry date and a known confirmation date. The reported duration counts calendar days from the first observed candidate in that run. Before any observed dates the duration is zero. Later confirmed transitions expose both first candidate onset and confirmation date. History never updates earlier points when a candidate is confirmed later.

## Drawdown, recovery and peaks

Drawdown uses the trailing 7-day median and its running peak. At positive peak level the drawdown fraction is `(peak − current) / peak`. Zero peak leaves the fraction unavailable. The engine reports distance in metric units, maximum drawdown with its first date, consecutive observed days below peak, and decline persistence. Missing activity breaks the consecutive count.

Recovery requires a prior peak-to-trough drop of at least 20%, at least three days since the trough, short slope ≥ .008, positive persistence ≥ .60 and restoration of at least 25% of the loss. Fourteen-day raw residual dispersion must be ≤ .18. Three consecutive qualifying days confirm recovery. A confirmed recovery can remain active at short slope ≥ .004 while other evidence holds. The candidate freezes the original peak and trough, so `(current − trough)/(peak − trough)` may exceed 1. A lone raw spike cannot satisfy the trailing and persistence conditions.

A peak candidate exceeds the maximum of the prior seven calendar days (at least five observations) and exceeds their median by at least 25% of `max(25, median)`. A confirmed peak needs at least three post-peak observations within seven days and their median at least 20% below the peak. A higher observation replaces the candidate if it satisfies the same candidate rule. Confirmed peaks have at least seven days of separation. A running maximum and a current unconfirmed candidate are returned separately.

## Viral events and observed decay

For each day the detector compares the raw observation with the previous 28 days, requiring at least seven measured days. It uses signed `z = (observed − median)/max(1.4826 × MAD, 1, .05 × median, IQR/2)`. An onset requires z ≥ 5, activity ≥ 1.6 times max(25, baseline), and at least 25 excess counts. The event stays open until two consecutive observed days fall below 1.25 times that baseline floor. Its end date precedes the closing pair. Missing days interrupt the closing pair. Multiple episodes are represented separately.

An event with one elevated day is isolated, two to six is temporary, and seven or more is sustained elevation. Seven or more elevated dates and a positive sequential break associated with the onset make it structural growth. The associated onset must fall from two days before to seven days after the event begins, and detection must occur by 14 days after onset. Until closure the event is explicitly ongoing.

For post-peak retention and decline, compare the last seven available calendar slots in the bounded 14-day follow-up with baseline and peak, requiring at least three values. The follow-up cannot cross a later event. A separate descriptive log-linear fit uses consecutive positive excess above baseline through this interval, requiring at least five points, at least 20% observed decay, at least 60% downward steps, a negative fitted slope and R² ≥ .70. Half-life is `ln(2) / −slope`. The engine reports nothing for unsupported fits. A half-life summarizes observed decay within the cutoff.

For point-in-time downstream features, request the historical cutoff and use the point state, activity, slopes, drawdown, dated transitions and sequential detections available then. The retrospective segmentation contract has separate mode semantics.

## Verification

`scripts/evaluate_lifecycle.py` reproduces the [machine-readable report](lifecycle_evaluation.json). It reports classifiable days, directional evidence, recovery transitions and transition counts by offline synthetic profile. On independent constructed series, the sequential detector matched 2 of 2 structural events with a median detection delay of five days and onset error of one day. The positive-event detector matched 4 of 4 constructed onsets using a ±2 day tolerance and one-to-one matching. These small fixtures verify behavior for their stipulated scenarios. Catalog precision, recall and daily classification accuracy are null because the catalog has no dated ground truth.

The final evaluation counted 1,419 confirmed transitions over the 120 complete synthetic artist histories. During development, five-day uncertainty confirmation, wider stable exit bounds, and a recovery dispersion check reduced the initial count from 1,964. Short daily switching can still occur in cyclic or noisy tracks. Reported confirmation dates describe threshold changes in the observed series.

`scripts/benchmark_lifecycle.py` samples loopback HTTP through response body receipt and times in-process whole-catalog calculations separately. Cold requests use distinct cache keys. Warm requests repeat a populated key. The 60-point history uses one forward calculation followed by indexed sampling. NumPy batches the independent trailing fits, with each row restricted to its own prefix. The app caches 192 timeline entries and 192 segmentation entries per validated snapshot. New app instances get fresh caches with the applicable algorithm version and dataset.
