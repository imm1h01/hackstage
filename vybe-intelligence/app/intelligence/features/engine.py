from dataclasses import dataclass
from datetime import date
from math import exp, log, log1p

import numpy as np
import polars as pl

from app.intelligence.features.anomalies import anomaly_severity, detect_anomalies
from app.intelligence.features.definitions import DEFINITIONS
from app.intelligence.features.statistics import (
    acceleration_parts,
    consistency_parts,
    entropy_fraction,
    interval_directions,
    period_medians,
    signed_score,
)
from app.intelligence.features.windows import METRICS, minimum_valid, prepare_window
from app.schemas.artists import Provenance
from app.schemas.features import (
    AnalysisWindow,
    AnomalyEvent,
    DataQuality,
    Feature,
    FeatureName,
)


@dataclass(frozen=True)
class FeatureAnalysis:
    start: date
    quality: DataQuality
    features: list[Feature]
    anomalies: list[AnomalyEvent]
    warnings: list[str]


def analyze_features(
    rows: pl.DataFrame,
    artist_id: str,
    provenance: Provenance,
    as_of: date,
    days: AnalysisWindow,
    *,
    channel_columns: tuple[str, ...] = (),
) -> FeatureAnalysis:
    """Calculate indicators from a single artist's public daily activity."""
    days = AnalysisWindow(days)
    if set(channel_columns) & set(METRICS):
        raise ValueError("Nested streaming metrics cannot be treated as independent channels")
    channel_columns = tuple(dict.fromkeys(channel_columns))
    window = prepare_window(rows, as_of, days, channel_columns)
    streams = window.recent("streams", days)
    listeners = window.recent("listeners", days)
    saves = window.recent("saves", days)
    stream_count = window.metrics["streams"].valid
    events, eligible = detect_anomalies(
        window.values["streams"], as_of, days, artist_id, provenance
    )
    expected_halves = 2 * (days // 2)
    features: dict[FeatureName, Feature] = {}

    def add(
        name: FeatureName,
        count: int,
        raw: float | None = None,
        score: float | None = None,
        *,
        metrics: tuple[str, ...] = (),
        expected: int | None = None,
        reason: str = "insufficient_valid_observations",
        notes: tuple[str, ...] = (),
        evidence: dict[str, float] | None = None,
        dates: list[date] | None = None,
    ) -> None:
        warnings = list(notes)
        if count < (days if expected is None else expected):
            warnings.append("partial_observation_coverage")
        for metric in metrics:
            quality = window.metrics[metric]
            if quality.missing:
                warnings.append(f"missing_{metric}")
            if quality.invalid:
                warnings.append(f"invalid_{metric}")
            if quality.constant:
                warnings.append(f"constant_{metric}")
        features[name] = Feature(
            **DEFINITIONS[name].model_dump(),
            raw_value=None if raw is None else round(raw, 10),
            score=None if score is None else round(score, 10),
            window_days=days,
            valid_observations=count,
            data_quality="unavailable" if raw is None else "limited" if warnings else "sufficient",
            unavailable_reason=reason if raw is None else None,
            warnings=warnings,
            evidence={}
            if evidence is None
            else {key: round(value, 10) for key, value in evidence.items()},
            evidence_dates=[] if dates is None else dates,
        )

    halves = period_medians(streams)
    if halves is None:
        left, right = streams[: days // 2], streams[-(days // 2) :]
        count = int(np.isfinite(left).sum() + np.isfinite(right).sum())
        add("momentum", count, metrics=("streams",), expected=expected_halves)
    else:
        previous, recent, count = halves
        add(
            "momentum",
            count,
            (100 * (recent - previous) / previous) if previous > 0 else None,
            signed_score(log1p(recent) - log1p(previous), log(2)) if previous > 0 else None,
            metrics=("streams",),
            expected=expected_halves,
            reason="zero_previous_median",
            evidence={"previous_median": previous, "recent_median": recent},
        )

    acceleration = acceleration_parts(streams)
    if acceleration is None:
        add("acceleration", stream_count, metrics=("streams",))
    else:
        early_gain, late_gain, level = acceleration
        raw = 100 * (late_gain - early_gain) / (1 + level)
        add(
            "acceleration",
            stream_count,
            raw,
            signed_score(raw, 5),
            metrics=("streams",),
            evidence={
                "early_gain_per_day": early_gain,
                "late_gain_per_day": late_gain,
                "window_median": level,
            },
        )

    consistency = consistency_parts(streams)
    if consistency is None:
        add("consistency", stream_count, metrics=("streams",))
    else:
        dispersion, reversals = consistency
        raw = exp(-dispersion / 0.1) * (1 - 0.5 * reversals)
        add(
            "consistency",
            stream_count,
            raw,
            100 * raw,
            metrics=("streams",),
            evidence={"robust_log_change_dispersion": dispersion, "reversal_fraction": reversals},
        )

    for name in ("virality", "anomaly_score"):
        candidates = [event for event in events if name == "anomaly_score" or event.robust_z > 0]
        peak = max(candidates, key=lambda event: abs(event.robust_z), default=None)
        raw = abs(peak.robust_z) if peak else 0.0
        add(
            name,
            eligible,
            raw if eligible else None,
            anomaly_severity(raw) if eligible else None,
            metrics=("streams",),
            reason="insufficient_baseline_history",
            notes=("partial_anomaly_baseline_coverage",) if eligible < stream_count else (),
            evidence={
                "flagged_count": len(candidates),
                **(
                    {
                        "observed_streams": peak.observed_value,
                        "expected_streams": peak.expected_baseline,
                    }
                    if peak
                    else {}
                ),
            },
            dates=[peak.date] if peak else [],
        )

    for name, numerator, metric in (
        ("engagement_quality", saves, "saves"),
        ("audience_loyalty_proxy", streams, "streams"),
    ):
        paired = np.isfinite(numerator) & np.isfinite(listeners)
        count = int(paired.sum())
        exposure = float(listeners[paired].sum())
        total = float(numerator[paired].sum())
        raw = total / exposure if count >= minimum_valid(days, 3) and exposure > 0 else None
        score = None
        if raw is not None:
            score = (
                100 * min(raw / 0.25, 1)
                if name == "engagement_quality"
                else 100 * max(0.0, min((raw - 1) / 2, 1))
            )
        totals = {"listener_days": exposure, f"total_{metric}": total}
        if name == "engagement_quality" and raw is not None:
            totals["streaming_saves_per_listener_day"] = raw
        add(
            name,
            count,
            raw,
            score,
            metrics=(metric, "listeners"),
            reason=(
                "insufficient_valid_observations"
                if count < minimum_valid(days, 3)
                else "zero_listener_exposure"
            ),
            evidence=totals,
        )

    eligible_channels = {
        channel: medians
        for channel in channel_columns
        if (medians := period_medians(window.recent(channel, days))) is not None
    }
    gains = {
        channel: max(0.0, log1p(recent) - log1p(previous))
        for channel, (previous, recent, _) in eligible_channels.items()
    }
    spread = entropy_fraction(list(gains.values()))
    add(
        "cross_platform_spread",
        min((medians[2] for medians in eligible_channels.values()), default=0),
        spread,
        100 * spread if spread is not None else None,
        metrics=tuple(eligible_channels),
        expected=expected_halves,
        reason=(
            "missing_comparable_channels"
            if not channel_columns
            else "insufficient_comparable_channel_history"
            if len(gains) < 2
            else "no_positive_channel_growth"
        ),
        notes=("some_channels_excluded",) if len(gains) < len(channel_columns) else (),
        evidence=gains,
    )

    directions = interval_directions(streams)
    if directions is None:
        add("trend_persistence", stream_count, metrics=("streams",))
    else:
        positive, negative, flat = directions
        raw = (positive - negative) / 3
        add(
            "trend_persistence",
            stream_count,
            raw,
            50 * (1 + raw),
            metrics=("streams",),
            evidence={
                "positive_intervals": positive,
                "negative_intervals": negative,
                "flat_intervals": flat,
            },
        )

    stability = features["consistency"].raw_value
    if directions is None or stability is None or eligible < minimum_valid(days):
        add(
            "growth_sustainability",
            min(stream_count, eligible),
            metrics=("streams",),
            reason=(
                "insufficient_baseline_history"
                if eligible < minimum_valid(days)
                else "insufficient_trend_evidence"
            ),
        )
    else:
        total_streams = float(np.nansum(streams))
        spike_fraction = (
            sum(event.deviation for event in events if event.direction == "positive")
            / total_streams
            if total_streams > 0
            else 0.0
        )
        persistence = directions[0] / 3
        factors = [stability, 1 - min(spike_fraction, 1)]
        if spread is not None:
            factors.append(spread)
        raw = persistence * sum(factors) / len(factors)
        add(
            "growth_sustainability",
            eligible,
            raw,
            100 * raw,
            metrics=("streams",),
            notes=("cross_platform_spread_unavailable",) if spread is None else (),
            evidence={
                "positive_interval_fraction": persistence,
                "consistency": stability,
                "spike_excess_fraction": spike_fraction,
                **({"cross_platform_spread": spread} if spread is not None else {}),
            },
        )

    add("saturation_risk", 0, reason="missing_market_saturation_data", expected=0)
    add("market_fit", 0, reason="missing_genre_market_interest_context", expected=0)

    warnings = []
    if window.observed_days < days:
        warnings.append("missing_calendar_days")
    if any(metric.missing or metric.invalid for metric in window.metrics.values()):
        warnings.append("missing_or_invalid_metric_values")
    if any(metric.constant for metric in window.metrics.values()):
        warnings.append("constant_metric_series")
    if eligible < days:
        warnings.append("incomplete_anomaly_baselines")
    return FeatureAnalysis(
        start=window.start,
        quality=DataQuality(
            status="unavailable"
            if not any(metric.valid for metric in window.metrics.values())
            else "limited"
            if warnings
            else "sufficient",
            expected_days=days,
            observed_days=window.observed_days,
            missing_days=days - window.observed_days,
            anomaly_baselines=eligible,
            metrics=window.metrics,
        ),
        features=[features[name] for name in DEFINITIONS],
        anomalies=events,
        warnings=warnings,
    )
