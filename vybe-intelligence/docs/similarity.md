# Artist similarity

`artist-similarity-1.0.0` compares synthetic observations at an inclusive `as_of` date in a 7-, 14-, 30-, 60- or 90-day trailing calendar window. The default is the last dataset date and 30 days. Scores express measured behavioral or trajectory closeness on a 0–100 scale. The catalog contains no audio or audience-overlap measurements, so these scores cannot establish musical similarity, shared listeners or likely commercial outcomes.

## Behavioral similarity

The service reuses causal Trend DNA scores on their existing 0–100 scales. Each score is a coordinate, so similarity compares closeness even for virality, where high values indicate stronger spikes. Three growth coordinates share a 30% budget. Growth sustainability is excluded because it combines persistence, stability and spikes, and anomaly score is excluded because positive spikes also drive virality. The result uses these fixed weights.

| Indicator | Weight |
|---|---:|
| Momentum | 10% |
| Acceleration | 10% |
| Trend persistence | 10% |
| Consistency | 20% |
| Virality | 15% |
| Engagement quality | 18% |
| Audience loyalty proxy | 17% |

Let `C` be the set of features with finite scores for both artists. Require at least four features and at least 60% of the total configured weight. The score is `100 - sqrt(sum_C(w_i * (a_i - b_i)^2) / sum_C(w_i))`. The denominator uses only shared weights, and feature coverage reports their sum relative to the original weights. This Euclidean comparison remains defined for valid zero vectors or equal constant coordinates. The matching score uses the fixed Trend DNA scales and the intersection of usable features.

An explanation shows the original scores, raw values and units, signed left-minus-right score delta and absolute gap. Up to three features with a gap of at most 10 points appear as shared characteristics, ordered by smallest gap. Up to three gaps above 10 appear as differences, ordered by largest gap. Equal gaps sort by feature name.

## Trajectory and hybrid similarity

Keep dates with finite, nonnegative streams for both artists. Duplicate dates count as missing. Require at least `max(5, ceil(0.75 * window_days))` paired days. Apply `log1p` and subtract each artist's mean log value across the paired days. Let `r` be the Pearson correlation of the centered vectors and `d` their root-mean-square difference. The score is `100 * (0.70 * (r + 1)/2 + 0.30 * exp(-d/0.25))`. If either paired log series has standard deviation at most `1e-8`, the shape is unavailable and the response carries `constant_trajectory`. The paired median stream counts report absolute activity separately.

Hybrid mode computes `0.60 * behavioral + 0.40 * trajectory` and requires both components. Pair scores are symmetric. Signed gaps and side-specific levels follow the request order. The match list excludes the target and unavailable scores, sorts by descending score and breaks ties by ascending artist ID before pagination. Genre and country filter the candidate roster with case-insensitive exact matching. Lifecycle state and Breakout score use the same cutoff and are context only. Windows with insufficient evidence return null component scores and stable reason codes.

## Catalog PCA

The map uses the same seven behavioral coordinates and keeps only artists with all seven usable values. For each column, subtract its complete-case catalog mean, divide by its population standard deviation and multiply by the square root of its feature weight. Constant columns contribute zero. A singular value decomposition extracts the first two axes. The largest absolute loading fixes each axis sign to be positive, using the configured feature order for ties. Explained variance for an axis is its squared singular value divided by the sum of all squared singular values. Fewer than three complete rows or rank below two yields `insufficient_pca_evidence`.

The coordinates describe a two-dimensional behavioral projection. The fit is specific to its cutoff and window, so coordinates can move when the cohort changes. Pairwise score distances remain defined by the formulas above.

## Runtime

The service reuses the loaded metrics and Trend DNA cache. A bounded 768-entry per-app cache keys feature representations by the dataset manifest hash, methodology and feature versions, artist, cutoff and window. Private generator labels are never loaded. Optional telemetry exposes pair, match and map durations under fixed operation names and aggregates the feature cache. No clusters or time-warping alignment are computed.
