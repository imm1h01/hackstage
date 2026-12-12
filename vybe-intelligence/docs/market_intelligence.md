# Market Opportunity Radar

`market-radar-1.0.0` describes the observed artist catalog. Current data is synthetic and artist country describes roster metadata. Market region, audience geography, unique listener totals, industry share, consumer demand, cross-platform spread, saturation and market fit require inputs beyond the current catalog. The API exposes those capability gaps in `/market/definitions`.

## Cohorts, denominators and cutoff

The service uses the loaded repository snapshot. Each artist has one primary genre and one country. Exact genre and country filters combine with AND and ignore case. Grouping by either dimension counts each artist once. `as_of` is inclusive and defaults to the last dataset date. Windows are 7, 14, 30, 60 and 90 calendar days, with 30 days by default.

- **Observed streams** sum available finite nonnegative stream observations. Duplicate artist-days and invalid observations are missing. `average_daily_observed_streams` divides by the days with at least one observation. Observed totals may reflect changing coverage.
- **Observation coverage** divides valid artist-days by roster artists times requested calendar days. **Cohort coverage** divides artists with all requested stream days by roster artists. `eligible_artist_count` means a complete-window artist. Zero stream observations are valid.
- **Comparable period growth** uses the same complete-window artists in both halves. Split into the first and last `floor(window_days / 2)` days. The center day of an odd window is omitted from period comparisons and retained in full-window totals. Sum artist daily means within each half. Aggregate growth is `100 * (recent_total / previous_total - 1)` if the previous total is positive.
- **Artist growth** applies the same formula per artist with a positive previous mean. Its distribution reports count and linear quartiles. Positive breadth divides the number of strictly growing artists by the number with a defined growth rate. Declines use strictly negative rates. Zero change contributes to the denominator only.
- **Trend DNA and Breakout** aggregate finite indicator scores for complete-window stream artists. Breakout support needs the requisite artist-level features and the available-score count is reported. Trend DNA medians use the existing 0–100 scores. Lifecycle distributions use causal artist state at the cutoff for the whole matching roster, including `insufficient_data`. They are computed for genre/country detail and paginated lists. Opportunity ranking and trends skip lifecycle computation.

The daily trend endpoint returns observed streams, number of contributors, observed total divided by contributors, artist-day coverage, missing observations and an incomplete flag. `comparable_streams` sums each day's streams over the single complete-window cohort. If that cohort is empty, the comparable series is null. Use the comparable series for charted growth and observed streams for coverage-aware totals.

## Concentration

Each complete artist's activity share is their full-window stream sum divided by the full-window total of the complete cohort. `catalog_concentration` gives the top one and top three shares and `HHI = sum(share_i ** 2)` on a 0–1 scale. Shares and HHI are null when activity is zero or the cohort is empty. `top_positive_change_share` measures a separate quantity, the largest positive change in an artist's mean daily streams divided by the sum of all positive changes. This quantifies whether a few artists drive catalog growth without estimating market saturation.

## Opportunity scoring and signals

| Input | Score transformation | Weight |
|---|---|---:|
| Aggregate stream growth (%) | `50 + 50 * tanh(growth_pct / 25)` | 30% |
| Positive artist growth breadth | `100 * breadth` | 30% |
| Median descriptive Breakout score | Use its existing 0–100 value | 40% |

Use the weighted sum as both base and final score. Median momentum, acceleration and persistence remain descriptive context. They are excluded as separate score inputs because they overlap with growth and Breakout evidence. The score needs at least five complete artists, 80% complete roster coverage, five valid artist growth baselines, and at least five Breakout scores covering 80% of complete artists. Each contribution includes the raw value, transformed score, configured and effective weights, and weighted contribution. Score coverage is the weight of inputs with values. A failed gate returns a null score and a specific reason while preserving available evidence.

Opportunity rows are genre cohorts, optionally narrowed by country and genre. They sort by descending final score, followed by unscored groups and case-insensitive genre tie-breaking. Country pages show the same score per country. Signals use fixed descriptive rules:

- Broad catalog growth requires at least 10% aggregate growth and 70% positive breadth. Breadth of at least 70% elsewhere yields broad positive momentum.
- A promising artist cohort has a median Breakout score of at least 50.
- Concentrated growth requires positive aggregate growth and at least 50% of positive daily change from one artist.
- Declining catalog segments have aggregate growth at or below −10%.
- Ineligible cohorts return an insufficient-evidence record with numeric coverage and artist counts.

Representative artist IDs sort by absolute directional contribution for growth and decline and by score for Breakout, with artist ID resolving ties. Results describe relative evidence within the catalog. Strategic recommendations and forecast-based opportunity context are outside this version.

## Future authorized data

The module consumes roster, public observations, provenance and revision through the existing dataset snapshot and shares the artist-level services. It has no fixed genre list, artist count or generator assumptions. The current loader and typed public provenance still target the canonical synthetic data. Authorized real data requires an agreed adapter contract covering stable artist IDs, primary genre, country semantics, observation dates, stream-event units, coverage and missing-value meaning. Add a distinct provenance and revision for each real snapshot, record source authorization, and verify feature and forecast compatibility before enabling dependent analytics. Keep sources and caches isolated. No acquisition or model training runs in the radar.
