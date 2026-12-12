# Data dictionary

| Input | Unit | Interpretation |
| --- | --- | --- |
| `artist_id` | Stable catalog identifier | Joins records and identifies the response. Feature formulas use the activity series. |
| `date` | ISO calendar date | One public daily observation per artist. |
| `streams` | Daily count | Synthetic stream activity. Used for trends and stream anomaly detection. |
| `listeners` | Daily count | Synthetic listener count. Summing over dates gives listener-days. |
| `saves` | Daily count | Synthetic saves counted within listener exposure. |
| `genre`, `country` | Artist catalog text | Filters for comparison. Country populates the API's market filter. |
| `provenance` | Dataset metadata | Synthetic source, dataset ID, generator version and description. |
| `evaluation.parquet` | Offline labels | Synthetic behavior group by artist ID. Read by offline validation and evaluation. |

`streams ≥ listeners ≥ saves ≥ 0` in the validated snapshot. The available fields describe one streaming channel. The dataset provides neither individual listener history nor independent market measurements.

| Feature response field | Type or unit | Interpretation |
| --- | --- | --- |
| `raw_value`, `raw_unit` | Nullable number, unit string | Value before normalization and its documented unit. |
| `score`, `score_direction` | Nullable 0–100 number, enum | Normalized value and what increasing values indicate. |
| `methodology`, `feature_version` | Versioned strings | Formula identifier and version of the full feature contract. |
| `valid_observations` | Days | Usable observations for the formula. See feature engineering for special counts. |
| `data_quality`, `unavailable_reason`, `warnings` | Status, nullable code, array | Coverage and input limitations for rendering or diagnostics. |
| `evidence`, `evidence_dates` | Numerical key-value pairs, ISO dates | Components, denominators or dated observations supporting the result. |
| `deviation`, `robust_z`, `severity` | Streams, standardized deviation, 0–100 | Signed anomaly deviation, its scaled form and magnitude score. |
