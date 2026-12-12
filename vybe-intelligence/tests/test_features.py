from datetime import date, timedelta
from math import isfinite

import polars as pl
import pytest

from app.intelligence.features.engine import FeatureAnalysis, analyze_features
from app.schemas.artists import Provenance
from app.schemas.features import AnalysisWindow, Feature

START = date(2025, 1, 1)
AS_OF = START + timedelta(days=59)
SOURCE = Provenance(dataset_id="independent-test", generator_version="0", description="Test data")


def activity(streams: list[int], **columns: list[int]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "date": [START + timedelta(days=index) for index in range(len(streams))],
            "streams": streams,
            "listeners": [stream // 2 for stream in streams],
            "saves": [stream // 20 for stream in streams],
            **columns,
        }
    )


def calculate(rows: pl.DataFrame, channels: tuple[str, ...] = ()) -> FeatureAnalysis:
    return analyze_features(
        rows,
        "vybe-001",
        SOURCE,
        AS_OF,
        AnalysisWindow.DAYS_30,
        channel_columns=channels,
    )


def feature(analysis: FeatureAnalysis, name: str) -> Feature:
    return next(value for value in analysis.features if value.name == name)


def test_growth_direction_and_acceleration() -> None:
    linear = calculate(activity([100 + 5 * index for index in range(60)]))
    curved = calculate(activity([100 + index * index // 5 for index in range(60)]))
    decline = calculate(activity([600 - 5 * index for index in range(60)]))
    flat = calculate(activity([100] * 60))
    assert feature(linear, "momentum").raw_value == pytest.approx(100 * 75 / 285)
    assert feature(decline, "momentum").raw_value < 0
    assert feature(linear, "acceleration").raw_value == 0
    assert feature(curved, "acceleration").raw_value > feature(linear, "acceleration").raw_value
    assert feature(linear, "trend_persistence").score == 100
    assert feature(decline, "trend_persistence").score == 0
    assert feature(flat, "trend_persistence").score == 50
    assert feature(flat, "anomaly_score").score == 0
    assert feature(flat, "consistency").score == 100
    assert feature(flat, "consistency").data_quality == "limited"


def test_stability_and_isolated_virality() -> None:
    stable = [1000 + 5 * index for index in range(60)]
    volatile = [count + (-1) ** index * 400 for index, count in enumerate(stable)]
    spike = [1000] * 60
    spike[50] = 10000
    assert (
        feature(calculate(activity(stable)), "consistency").score
        > feature(calculate(activity(volatile)), "consistency").score
    )
    result = calculate(activity(spike))
    assert feature(result, "virality").raw_value == 180
    assert feature(result, "virality").evidence_dates == [START + timedelta(days=50)]
    assert feature(result, "growth_sustainability").raw_value == 0


def test_entropy_uses_comparable_relative_growth() -> None:
    first = [100] * 45 + [200] * 15
    diverse = activity(first, channel_one=first, channel_two=first)
    concentrated = activity(first, channel_one=first, channel_two=[500] * 60)
    names = ("channel_one", "channel_two")
    assert feature(calculate(diverse, names), "cross_platform_spread").score == 100
    assert feature(calculate(concentrated, names), "cross_platform_spread").score == 0
    assert feature(calculate(diverse, ("channel_one",)), "cross_platform_spread").score is None
    with pytest.raises(ValueError, match="independent channels"):
        calculate(diverse, ("streams", "listeners"))


def test_engagement_intensity_and_zero_exposure() -> None:
    positive = calculate(activity([100] * 60))
    zero = calculate(activity([0] * 60))
    assert feature(positive, "engagement_quality").raw_value == pytest.approx(0.1)
    assert feature(positive, "engagement_quality").score == pytest.approx(40)
    assert feature(positive, "audience_loyalty_proxy").raw_value == 2
    assert feature(zero, "engagement_quality").unavailable_reason == "zero_listener_exposure"
    assert feature(zero, "momentum").score is None
    assert feature(zero, "momentum").unavailable_reason == "zero_previous_median"


def test_short_incomplete_and_invalid_history() -> None:
    short = calculate(activity([100] * 60).tail(6))
    assert short.quality.missing_days == 24
    assert feature(short, "momentum").score is None
    assert feature(short, "anomaly_score").unavailable_reason == "insufficient_baseline_history"
    assert feature(short, "anomaly_score").valid_observations == 0
    partial = calculate(activity([100] * 60, saves=[5] * 59 + [-1]).drop("listeners").slice(1))
    assert partial.quality.metrics["saves"].invalid == 1
    assert partial.quality.metrics["listeners"].missing == 30
    assert feature(partial, "engagement_quality").raw_value is None
    assert "missing_listeners" in feature(partial, "engagement_quality").warnings
    assert partial.quality.status == "limited"


@pytest.mark.parametrize("days", list(AnalysisWindow))
def test_all_windows_have_finite_bounded_scores(days: AnalysisWindow) -> None:
    result = analyze_features(
        activity([10 + index**2 for index in range(60)]), "vybe-001", SOURCE, AS_OF, days
    )
    assert len(result.features) == 12
    assert result.quality.expected_days == days
    for indicator in result.features:
        if indicator.score is None:
            assert indicator.raw_value is None and indicator.unavailable_reason
        else:
            assert isfinite(indicator.raw_value)
            assert isfinite(indicator.score) and 0 <= indicator.score <= 100
