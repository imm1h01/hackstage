from datetime import date

import polars as pl

from app.intelligence.features.definitions import FEATURE_VERSION
from app.intelligence.features.engine import analyze_features
from app.schemas.artists import Artist, Provenance
from app.schemas.features import AnalysisWindow, AnomalyEvent, Feature, Signal, TrendDNA


def build_trend_dna(
    artist: Artist,
    rows: pl.DataFrame,
    provenance: Provenance,
    as_of: date,
    window_days: AnalysisWindow,
) -> tuple[TrendDNA, list[AnomalyEvent]]:
    """Attach identity and descriptive signals to the calculated features."""
    analysis = analyze_features(rows, artist.artist_id, provenance, as_of, window_days)
    profile = TrendDNA(
        artist_id=artist.artist_id,
        artist_name=artist.name,
        as_of=as_of,
        window_days=window_days,
        analysis_start_date=analysis.start,
        analysis_end_date=as_of,
        feature_version=FEATURE_VERSION,
        data_source=provenance.source,
        dataset_id=provenance.dataset_id,
        data_quality=analysis.quality,
        features=analysis.features,
        warnings=analysis.warnings,
        signals=generate_signals(analysis.features, analysis.anomalies),
    )
    return profile, analysis.anomalies


def generate_signals(features: list[Feature], events: list[AnomalyEvent]) -> list[Signal]:
    """Apply fixed thresholds to numerical evidence in a stable order."""
    values = {feature.name: feature.raw_value for feature in features}
    momentum = values["momentum"]
    acceleration = values["acceleration"]
    consistency = values["consistency"]
    spread = values["cross_platform_spread"]
    signals = []
    if momentum is not None and momentum >= 5:
        signals.append(
            Signal(
                id="positive_momentum",
                severity="info",
                supporting_features=["momentum"],
                values={"growth_percent": momentum},
                explanation="Recent median streams exceeded the previous median by at least 5%.",
            )
        )
        if acceleration is not None and acceleration >= 1:
            signals.append(
                Signal(
                    id="accelerating_growth",
                    severity="info",
                    supporting_features=["momentum", "acceleration"],
                    values={"growth_percent": momentum, "acceleration": acceleration},
                    explanation="Daily stream gains increased relative to the earlier interval.",
                )
            )
        if consistency is not None and consistency >= 0.7:
            signals.append(
                Signal(
                    id="stable_growth",
                    severity="info",
                    supporting_features=["momentum", "consistency"],
                    values={"growth_percent": momentum, "consistency": consistency},
                    explanation="Streams increased with relatively stable daily changes.",
                )
            )
    if consistency is not None and consistency <= 0.45:
        signals.append(
            Signal(
                id="high_volatility",
                severity="warning",
                supporting_features=["consistency"],
                values={"consistency": consistency},
                explanation="Daily stream changes showed high dispersion or frequent reversals.",
            )
        )
    if spread is not None and (spread <= 0.35 or spread >= 0.7):
        concentrated = spread <= 0.35
        signals.append(
            Signal(
                id="concentrated_channel_growth" if concentrated else "cross_platform_growth",
                severity="info",
                supporting_features=["cross_platform_spread"],
                values={"spread": spread},
                explanation=(
                    "Positive growth was concentrated across the eligible channels."
                    if concentrated
                    else "Positive growth was broadly distributed across eligible channels."
                ),
            )
        )
    for direction in ("positive", "negative"):
        strongest = max(
            (event for event in events if event.direction == direction),
            key=lambda event: abs(event.robust_z),
            default=None,
        )
        if strongest:
            signals.append(
                Signal(
                    id=f"unusual_{direction}_spike",
                    severity="high" if abs(strongest.robust_z) >= 8 else "warning",
                    supporting_features=["virality", "anomaly_score"]
                    if direction == "positive"
                    else ["anomaly_score"],
                    values={
                        "robust_z": strongest.robust_z,
                        "observed_streams": strongest.observed_value,
                        "expected_streams": strongest.expected_baseline,
                    },
                    explanation=f"Streams showed a {direction} deviation from their baseline.",
                )
            )
    return signals
