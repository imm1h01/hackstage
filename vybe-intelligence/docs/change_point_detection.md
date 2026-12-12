# Sequential and retrospective change points

The sequential detector compares 14 immediately preceding calendar days with seven subsequent calendar days ending at the detection date. The left window requires 11 observations and the right six, including a measurement at detection. The estimated onset is the first date of the seven-day window. Let `d` be the difference of the two raw medians. A candidate needs `|d| / max(25, previous median) ≥ .35` and `|d| / max(25, .05 × previous median, 1.4826 × previous MAD) ≥ 3`.

At least 80% of valid right-side observations must show displacement in the correct direction of at least 65% of `|d|`. The directional jump across the adjacent three-day medians must reach 50% of `|d|`, and the left edge may differ from the median of the first seven left-side days by at most 65% of `|d|`. Three-day medians need two observations, and the earlier seven-day baseline needs five. This localized jump check attenuates gradual drift. A 21-day cooldown follows a detection.

The live output distinguishes estimated onset and detection date. Its statistics measure effect and agreement with fixed thresholds. They do not supply test p-values. The independent evaluator matches detections one-to-one to known fixture events in detection order using the closest unused expected onset within ±3 days. It reports delay from the actual onset and absolute localization error.

The alternative retrospective detector uses the segment optimization in [Regime detection](regime_detection.md). Its reported detection date is the analysis cutoff, and its right baseline can include observations after the historical estimated onset. Keep the two modes separate in historical models and frontend timelines.
