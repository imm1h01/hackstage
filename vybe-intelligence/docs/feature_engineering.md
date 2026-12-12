# Trend DNA feature engineering

The API computes nine indicators from daily streams, listeners, and saves. The feature registry includes twelve entries so clients can handle data availability consistently. For this dataset the engine returns null for cross-platform spread, saturation risk and market fit. Country and genre describe the artist catalog. Independent platform activity and market measurements would be necessary to calculate the missing values.

## Windows and data quality

- The window ends on the requested inclusive `as_of` date, or the latest dataset date by default. It contains 7, 14, 30, 60 or 90 calendar slots. Missing days stay missing, including gaps after the latest observation. A valid date before the dataset returns an unavailable profile. The reported bounds describe the requested calendar window, with the start floored at the earliest supported date (year 1).
- The engine aligns measurements by date, treats duplicate days as ambiguous and excludes those days. For each metric, `valid + missing + invalid` equals the requested day count. Missing includes absent days, absent columns and nulls. Invalid includes nonnumeric, nonfinite and negative values. A listener count above the stream count invalidates the listener count. A save count above the available listener count invalidates the save count.
- A feature is `unavailable` when its inputs, baseline, sample or denominator cannot support it. Its raw value and score are null and it returns a machine-readable reason. A computed feature is `limited` if it has partial coverage, missing or invalid required values, a constant input series, excluded channels or a documented fallback. Other computed features are `sufficient`.
- Profile quality is `unavailable` when every metric has zero valid days. It is `limited` when the window has missing days, missing or invalid values, a constant series, or incomplete anomaly baseline coverage. Otherwise it is `sufficient`. Profile quality describes calendar and measurement coverage. Feature quality also describes suitability for the specific formula.
- `valid_observations` counts usable source days for the trend features, the two halves for momentum, paired days for engagement and the loyalty proxy, and eligible target days for anomaly-based metrics. Spread reports the minimum usable day count across included channels.

## Runtime and evaluation

The application loads the validated public snapshot at startup and partitions its metrics by artist once. A 512-entry LRU cache is scoped to the app's dataset snapshot and keyed by dataset ID, feature version, artist, window, and cutoff. Starting a new application reloads the snapshot and starts an empty cache. Formula inputs come from measurements at or before the cutoff. The anomaly detector further limits each baseline to earlier days.

The offline evaluator computes the indicators before joining evaluation labels. Its CSV output includes median normalized scores for each synthetic profile and the count of artists with a flagged positive anomaly. It times each uncached Trend DNA calculation on the local machine. Use historical cutoffs to examine short-lived effects within a window. These group differences describe the fictional dataset and date range.

```powershell
uv run --locked python -m scripts.evaluate_features --window-days 90
uv run --locked python -m scripts.evaluate_features --window-days 30 --as-of 2025-03-26
```

In the final 90-day window, declining, steady, rising and late-surge artists had median momentum scores of 24.35, 50.11, 66.94 and 96.27 respectively. The volatile group's median consistency was 0.64, compared with 17.90 for the steady group. All 15 step-change artists had a positive anomaly in that window. The 30-day window ending March 26 captured positive anomalies for all 15 flash-spike artists, with median virality 91.45 and median sustainability 23.19. In the later 90-day window, only 2 of those 15 artists had positive anomaly flags. Date selection matters when evaluating a transient event.

See [formulas and normalization](methodology.md), the [data dictionary](data_dictionary.md), and the [frontend integration kit](../integration/README.md).

Breakout Intelligence shares the same feature cache. Its separate scoring layer adjusts the way momentum and acceleration enter the composite when volume is low. It also accounts for sustainability as part of the fragility penalty, alongside virality and persistence. See [Breakout scoring](breakout_scoring.md) for formulas and interpretation.
