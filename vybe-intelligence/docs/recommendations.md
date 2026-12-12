# Explainable strategic recommendations

`strategic-recommendations-1.0.0` transforms existing catalog analytics into typed hypotheses for review. It draws on Trend DNA, anomaly detection, Breakout, causal Lifecycle, Market Radar, similarity and eligible forecast snapshots. Recommendations describe synthetic evidence. Actions identify review, monitoring or further research decisions suitable for the frontend, AI Studio or simulator.

## Rules

Scores below are on their existing 0–100 scales unless units are given. All comparisons are inclusive except where marked with `<`. Each rule requires all listed conditions and at least **75%** valid stream days, except the missing-streams rule. Missing values skip dependent rules. Thresholds are fixed descriptive policy choices and use no private labels. Exact action codes, criteria and rule versions are available from `/recommendations/definitions`.

| Rule ID | Category | Evidence required | Priority / urgency / days |
|---|---|---|---|
| `observed_discovery` | Artist discovery | Momentum ≥56, persistence ≥58 and Breakout ≥48 | High / next review / 14 |
| `monitor_growth` | Growth monitoring | Momentum ≥54 and acceleration ≥53 | Medium / next review / 7 |
| `validate_momentum` | Momentum validation | Momentum ≥55 and persistence ≤50 | Medium / soon / 7 |
| `engagement_gap` | Audience engagement | Momentum ≥55 and engagement ≤30 | Medium / next review / 14 |
| `engaged_low_growth` | Audience engagement | Engagement ≥65 and momentum ≤50 | Low / routine / 14 |
| `repeat_activity_gap` | Audience engagement | Momentum ≥55 and loyalty proxy ≤15 | Low / routine / 14 |
| `recent_viral_followup` | Viral follow-up | Recent viral event that is ongoing, isolated, or at least 25% below its observed peak | High / soon / 7 |
| `viral_persistence_gap` | Growth sustainability | Virality ≥55, persistence ≤50 and sustainability ≤40 | High / soon / 14 |
| `breakout_fragility` | Growth sustainability | Breakout fragility penalty ≥5 points | High / soon / 14 |
| `confirmed_decline` | Risk management | Current causal decline with a confirmation date through cutoff | High / soon / 7 |
| `drawdown_monitor` | Risk management | Current drawdown ≥25% and momentum ≤45 | Medium / soon / 7 |
| `downward_shift` | Risk management | Most recently detected sequential change ≤−20% | Medium / soon / 7 |
| `confirmed_recovery` | Recovery monitoring | Current recovery state, confirmed recovery and ≥30% of lost activity recovered | Medium / next review / 14 |
| `collect_missing_streams` | Data collection | Stream coverage <75%; includes zero coverage | High / soon / 7 |
| `collect_core_evidence` | Data collection | At least 75% stream coverage and momentum, persistence or Breakout missing | Medium / next review / 14 |
| `experimental_forecast_followup` | Growth monitoring | Eligible forecast, predicted end-block growth ≥10% and 80% lower growth bound ≥1% | Medium / next review / 14 |
| `forecast_observed_divergence` | Risk management | Forecast-follow-up criteria and observed momentum <50 | Medium / soon / 14 |
| `genre_growth_context` | Genre opportunity | Genre opportunity score ≥55, comparable growth ≥5%, positive growth breadth ≥60% and artist momentum ≥50 | Medium / next review / 14 |
| `observed_comparable_research` | Comparable artists | Artist meets observed discovery criteria and has a same-genre hybrid match ≥80 | Low / routine / 14 |

Recent viral events, sequential changes and positive anomalies use the last `min(14, window_days)` calendar days, including the cutoff. Viral and change recency use detection dates. Recovery, lifecycle and drawdown come from the causal timeline. The loyalty proxy measures streams per listener-day. Individual retention requires user-level data.

## Evidence, priority and conflicts

The response carries catalog provenance, artist and primary genre, cutoff, coverage and structured evidence. `observed_evidence` contains observations and the descriptive calculations based on them, with typed sources, units and optional reference dates. `forecast_evidence` describes model projections separately. Each action includes its supporting metrics, thresholds, required validation and machine-readable action code.

Items sort by priority high/medium/low, then urgency soon/next review/routine, then risk/evidence/opportunity/monitoring, then rule ID. Priorities order review work. A recommendation's ID is scoped to its artist, rule, rule version, cutoff and window. Filters and limits do not change IDs. All risks remain in the top-level `risks` even if an item filter hides risk cards. Opportunities with risks include the relevant risk IDs and require reviewing those risks before considering exposure. The divergence rule preserves the experimental projection and opposing observed momentum in the same response.

## Optional context

- **Forecast.** Use only the validated latest-day streams snapshot at 14 days and an 80% interval. The rule requires a sufficient input window, a complete interval, an available holdout accuracy and calibration record at the cutoff, no fallback and no warning except `synthetic_validation_only`. Weaker projections may appear as context with `reliable_for_rule=false`; historical cutoffs and absent snapshots return a reason and null context. No historical forecast fitting occurs. Interval endpoints are growth bounds for the forecast end block.
- **Market.** Retrieve one primary genre cohort through the existing radar at the artist's cutoff and window. A relative opportunity rank or score without positive comparable growth never qualifies by itself. Artist-country and fan demand are outside this rule.
- **Similarity.** Search the artist's own genre only after observed discovery qualifies. Include up to two hybrid matches at or above 80, with shared indicators and important differences. The evidence describes activity; audio and verified fan overlap are unavailable.

## Service integration and data boundary

Frontend cards can display titles, rationale, numerical evidence and linked risks. AI Studio can use action codes and evidence to draft candidate strategies, retaining source and limitations. The simulator can use action codes as possible decisions; simulated outcomes need explicit assumptions independent of the recommendations. [Integration contracts](../integration/README.md#strategic-recommendations)

A bounded per-app cache keys results by dataset revision, methodology version, artist, cutoff and window. The engine consumes the existing structured analytical services and has no hardcoded catalog identifiers. Future authorized real data must use the agreed ingestion contract, keep provenance and dataset revisions separate, and establish separate forecast applicability. Real ingestion and catalog-wide recommendation summaries are outside the current scope.
