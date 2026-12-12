# Regime segmentation

Regimes describe behavior within a date interval. The lifecycle state machine independently labels an artist's point-in-time activity.

In `retrospective` mode, exact dynamic programming minimizes the sum of within-segment squared deviations from segment means in `log(1 + median_7 / 25)`, plus a **0.60** penalty per additional boundary. Prefix sums provide each candidate cost. Candidate segments need at least 14 calendar days, 75% raw coverage and 10 usable smoothed observations. Earliest start wins an exact objective tie. If no eligible full partition exists, the retrospective segment and boundary lists are empty. No boundary beyond the last valid measurement is estimated. This segmentation uses observations up to the requested cutoff, and its boundaries can change with later data.

In `point_in_time` mode, the boundaries are the sequential detection dates available at the cutoff. Thin segments under 14 days or below 75% observed coverage are omitted. The remaining intervals stay disjoint. The change-point records retain their separately estimated onset dates. Interval statistics describe the returned slice as seen at the queried cutoff.

In either mode the report includes raw mean, median, count, log slope, log dispersion, and difference of half-interval raw medians divided by max(25, first median). The slope is the median pairwise slope of available log smoothed values, requiring ten. Segment labels use this priority order:

1. Positive growth if slope ≥ .004.
2. Negative growth if slope < −.004.
3. High volatility if scaled raw log MAD > .25.
4. Elevated or reduced level if the raw median differs from the preceding reported median by at least 35%, relative to max(25, preceding median).
5. Otherwise stable.

One stable series may produce a single regime. No gaps are filled with observations, and returned segments cover only intervals that met the requirements.
