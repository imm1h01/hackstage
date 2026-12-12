from app.schemas.features import FeatureDefinition, FeatureName, ScoreDirection

FEATURE_VERSION = "trend-dna-1.0.0"


def definition(
    name: FeatureName,
    unit: str,
    description: str,
    method: str,
    normalization: str,
    inputs: list[str],
    direction: ScoreDirection = "higher_is_stronger",
) -> FeatureDefinition:
    return FeatureDefinition(
        name=name,
        raw_unit=unit,
        description=description,
        methodology=method,
        normalization=normalization,
        required_inputs=inputs,
        score_direction=direction,
    )


DEFINITIONS = {
    item.name: item
    for item in (
        definition(
            "momentum",
            "percent",
            "Stream change between equal calendar halves.",
            "half_median_growth_v1",
            "50 + 50*tanh(log((1+recent)/(1+previous))/ln(2))",
            ["streams"],
        ),
        definition(
            "acceleration",
            "percent_of_window_median_per_day",
            "Change in median pairwise stream slope relative to typical activity.",
            "median_pairwise_slope_delta_v1",
            "50 + 50*tanh(raw/5)",
            ["streams"],
        ),
        definition(
            "consistency",
            "fraction",
            "Stability of daily log changes around their median.",
            "robust_change_stability_v1",
            "100*raw",
            ["streams"],
        ),
        definition(
            "virality",
            "robust_z",
            "Largest flagged positive stream spike against its trailing baseline.",
            "peak_positive_stream_spike_v1",
            "100*(1-exp(-raw/8))",
            ["streams"],
        ),
        definition(
            "engagement_quality",
            "saves_per_listener_day",
            "Exposure-weighted save rate in the available streaming channel.",
            "listener_day_weighted_saves_v1",
            "100*min(raw/0.25, 1)",
            ["saves", "listeners"],
        ),
        definition(
            "cross_platform_spread",
            "fraction",
            "Entropy of positive relative growth across comparable independent channels.",
            "positive_channel_growth_entropy_v1",
            "100*raw",
            ["comparable_channel_activity"],
        ),
        definition(
            "audience_loyalty_proxy",
            "streams_per_listener_day",
            "Repeat-activity proxy from stream intensity per counted listener-day.",
            "listener_day_stream_intensity_proxy_v1",
            "100*clip((raw-1)/2, 0, 1)",
            ["streams", "listeners"],
        ),
        definition(
            "growth_sustainability",
            "fraction",
            "Descriptive persistence adjusted for stability, spikes and available spread.",
            "persistent_growth_quality_v1",
            "100*raw",
            ["streams"],
        ),
        definition(
            "saturation_risk",
            "market_saturation_fraction",
            "Market saturation level and change require compatible market observations.",
            "market_saturation_context_required_v1",
            "Unavailable in this dataset",
            ["market_saturation"],
            "higher_is_riskier",
        ),
        definition(
            "market_fit",
            "artist_vs_genre_market_interest",
            "Artist activity relative to independent interest for the same genre and market.",
            "genre_market_context_required_v1",
            "Unavailable in this dataset",
            ["genre_market_interest", "artist_market_activity"],
        ),
        definition(
            "trend_persistence",
            "signed_fraction",
            "Balance of positive and negative changes across four consecutive blocks.",
            "signed_block_direction_v1",
            "50*(1+raw)",
            ["streams"],
        ),
        definition(
            "anomaly_score",
            "absolute_robust_z",
            "Largest absolute flagged stream deviation against a trailing baseline.",
            "peak_absolute_stream_spike_v1",
            "100*(1-exp(-raw/8))",
            ["streams"],
            "higher_is_more_unusual",
        ),
    )
}
