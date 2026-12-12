from dataclasses import FrozenInstanceError, replace
from datetime import date
from math import nan

import pytest

from app.intelligence.breakout.config import DEFAULT_SCORING, ScoringConfig
from app.intelligence.breakout.engine import fragility_penalty, score_trend, sensitivity_points
from app.intelligence.breakout.ranking import rank_artists
from app.intelligence.features.definitions import DEFINITIONS, FEATURE_VERSION
from app.schemas.artists import Artist, Provenance
from app.schemas.features import AnalysisWindow, DataQuality, Feature, FeatureName, TrendDNA

DAY = date(2025, 6, 1)
SOURCE = Provenance(dataset_id="independent", generator_version="0", description="Test data")


def trend(artist_id: str = "vybe-001", **updates: float | None) -> TrendDNA:
    inputs: dict[FeatureName, float | None] = {
        "momentum": 90,
        "acceleration": 70,
        "trend_persistence": 80,
        "consistency": 60,
        "engagement_quality": 50,
        "audience_loyalty_proxy": 40,
        "virality": 80,
        "growth_sustainability": 25,
    }
    inputs.update(updates)
    return TrendDNA(
        artist_id=artist_id,
        artist_name="Fixture",
        as_of=DAY,
        window_days=AnalysisWindow.DAYS_30,
        analysis_start_date=date(2025, 5, 3),
        analysis_end_date=DAY,
        feature_version=FEATURE_VERSION,
        data_source="synthetic",
        dataset_id=SOURCE.dataset_id,
        warnings=[],
        signals=[],
        data_quality=DataQuality(
            status="sufficient",
            expected_days=30,
            observed_days=30,
            missing_days=0,
            anomaly_baselines=30,
            metrics={},
        ),
        features=[
            Feature(
                **DEFINITIONS[name].model_dump(),
                score=value,
                raw_value=value,
                window_days=AnalysisWindow.DAYS_30,
                valid_observations=30 if value is not None else 0,
                data_quality="sufficient" if value is not None else "unavailable",
                unavailable_reason="fixture_missing" if value is None else None,
                warnings=[],
                evidence_dates=[],
                evidence={"previous_median": 100, "window_median": 100},
            )
            for name, value in inputs.items()
        ],
    )


def test_scoring_config_weights_and_immutability() -> None:
    assert sum(dict(DEFAULT_SCORING.weights).values()) == pytest.approx(1)
    assert "growth_sustainability" not in dict(DEFAULT_SCORING.weights)
    config = ScoringConfig(weights=[["momentum", 1]], essential=["momentum"])
    assert config.weights == (("momentum", 1),)
    with pytest.raises(FrozenInstanceError):
        config.version = "other"


@pytest.mark.parametrize(
    "changes",
    [
        {"weights": (("momentum", 0.8),)},
        {"weights": (("momentum", -0.1), ("consistency", 1.1))},
        {"weights": (("momentum", nan),)},
        {"weights": (("momentum", 0.4), ("momentum", 0.6))},
        {"weights": (("anomaly_score", 1),)},
        {"essential": ("cross_platform_spread",)},
        {"minimum_coverage": 0},
        {"volume_prior": nan},
        {"categories": ((1, "low_potential"),)},
    ],
)
def test_reject_invalid_configuration(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(DEFAULT_SCORING, **changes)


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0, "low_potential"),
        (39.9999, "low_potential"),
        (40, "moderate_potential"),
        (54.9999, "moderate_potential"),
        (55, "promising"),
        (70, "high_potential"),
        (84.9999, "high_potential"),
        (85, "exceptional_signals"),
        (100, "exceptional_signals"),
    ],
)
def test_category_boundaries(score: float, expected: str) -> None:
    assert DEFAULT_SCORING.category_for(score) == expected


def test_attribution_reconciles_base_fragility_and_final() -> None:
    report = score_trend(trend(), SOURCE)
    by_name = {item.feature: item for item in report.contributions}
    assert by_name["momentum"].scoring_input == 70
    assert by_name["acceleration"].scoring_input == 60
    assert report.base_score == pytest.approx(65.5)
    assert report.fragility.penalty == pytest.approx(1.8)
    assert report.final_score == pytest.approx(63.7)
    assert sum(part.weighted_contribution for part in report.contributions) == pytest.approx(65.5)
    assert sum(part.effective_weight for part in report.contributions) == pytest.approx(1)
    assert report.strongest_contributors[0] == "momentum"


def test_coverage_threshold_renormalization_and_required_features() -> None:
    full = score_trend(trend(), SOURCE)
    missing = score_trend(
        trend(consistency=None, engagement_quality=None, audience_loyalty_proxy=None), SOURCE
    )
    assert missing.data_confidence.weighted_feature_coverage == 0.75
    assert missing.base_score is None
    assert "insufficient_weighted_coverage" in missing.warnings
    endpoint = score_trend(trend(consistency=None, engagement_quality=None), SOURCE)
    assert endpoint.data_confidence.weighted_feature_coverage == 0.80
    assert endpoint.base_score == pytest.approx((full.base_score - 9 - 2.5) / 0.8)
    assert all(
        part.effective_weight is None
        for part in endpoint.contributions
        if part.availability == "unavailable"
    )
    essential = score_trend(trend(trend_persistence=None), SOURCE)
    assert essential.data_confidence.weighted_feature_coverage == 0.8
    assert essential.data_confidence.missing_essential_features == ["trend_persistence"]
    assert essential.final_score is essential.category is None


def test_fragility_requires_all_inputs_and_preserves_strong_viral_artists() -> None:
    assert fragility_penalty(100, 0, 0, 15) == 15
    assert fragility_penalty(100, 100, 100, 15) == 0
    assert fragility_penalty(100, 20, 20, 15) == pytest.approx(9.6)
    strong = score_trend(
        trend(virality=100, growth_sustainability=95, trend_persistence=95), SOURCE
    )
    assert strong.fragility.penalty == pytest.approx(0.0375)
    absent = score_trend(trend(growth_sustainability=None), SOURCE)
    assert absent.availability == "unadjusted"
    assert absent.base_score == pytest.approx(65.5)
    assert absent.final_score is absent.fragility.penalty is absent.category is None


def test_volume_regularization_and_score_extremes() -> None:
    fixture = trend(momentum=100, acceleration=100)
    low, high = [
        score_trend(
            fixture.model_copy(
                update={
                    "features": [
                        item.model_copy(
                            update={
                                "evidence": {"previous_median": volume, "window_median": volume}
                            }
                        )
                        for item in fixture.features
                    ]
                }
            ),
            SOURCE,
        )
        for volume in (1, 100_000)
    ]
    assert low.contributions[0].scoring_input == pytest.approx(50 + 50 / 101)
    assert low.base_score < high.base_score
    zero = score_trend(trend(**dict.fromkeys(dict(DEFAULT_SCORING.weights), 0)), SOURCE)
    assert zero.base_score == pytest.approx(13.75)
    assert zero.final_score == pytest.approx(4.75)
    extremes = dict.fromkeys(dict(DEFAULT_SCORING.weights), 0)
    floor = score_trend(trend(**extremes, virality=100, growth_sustainability=0), SOURCE)
    assert floor.fragility.penalty == 15
    assert floor.final_score == 0
    upper = score_trend(trend(**dict.fromkeys(dict(DEFAULT_SCORING.weights), 100)), SOURCE)
    assert 0 <= upper.final_score <= 100


def test_invalid_or_incompatible_scores_are_excluded() -> None:
    fixture = trend()
    values = [
        item.model_copy(update={"score": nan})
        if item.name == "momentum"
        else item.model_copy(update={"score_direction": "higher_is_riskier"})
        if item.name == "consistency"
        else item
        for item in fixture.features
    ]
    report = score_trend(fixture.model_copy(update={"features": values}), SOURCE)
    assert report.final_score is None
    assert report.data_confidence.missing_features == ["momentum", "consistency"]
    assert report.contributions[0].original_value is None
    assert "NaN" not in report.model_dump_json()


def test_descriptive_risks_distinguish_direction_stability_and_missing_data() -> None:
    declining = score_trend(trend(momentum=20, trend_persistence=0, consistency=5), SOURCE)
    risks = {item.id: item for item in declining.risk_factors}
    assert risks["negative_momentum"].severity == "high"
    assert risks["low_growth_persistence"].availability == "present"
    assert risks["high_volatility"].severity == "high"
    assert risks["unstable_growth"].availability == "not_detected"
    steady = score_trend(trend(momentum=80, consistency=90, virality=None), SOURCE)
    risks = {item.id: item for item in steady.risk_factors}
    assert risks["high_volatility"].availability == "not_detected"
    assert risks["isolated_viral_spike"].availability == "unavailable"


def test_sensitivity_clamps_endpoints_and_recalculates_penalty() -> None:
    fixture = trend(momentum=95)
    changes = {(case.feature, case.direction): case for case in sensitivity_points(fixture, 10)}
    momentum = changes["momentum", "increase"]
    assert momentum.modified_feature_value == 100
    assert momentum.actual_perturbation == 5
    assert momentum.score_delta == pytest.approx(0.75)
    assert momentum.penalty_delta == 0
    persistence = changes["trend_persistence", "increase"]
    assert persistence.penalty_delta == pytest.approx(-0.9)
    assert persistence.score_delta == pytest.approx(2.9)
    sustainability = changes["growth_sustainability", "increase"]
    assert sustainability.score_delta == pytest.approx(0.24)
    assert score_trend(fixture, SOURCE).fragility.penalty == pytest.approx(1.8)


def test_ranking_ties_and_unadjusted_exclusion() -> None:
    candidates = []
    for artist_id, changes in (
        ("vybe-005", {}),
        ("vybe-002", {"virality": None}),
        ("vybe-003", {}),
    ):
        artist = Artist(artist_id=artist_id, name=artist_id, genre="Test", country="RO")
        candidates.append((artist, score_trend(trend(artist_id, **changes), SOURCE), 90.0))
    entries, reasons = rank_artists(candidates, "breakout", 0.8)
    assert [(entry.rank, entry.artist.artist_id) for entry in entries] == [
        (1, "vybe-003"),
        (2, "vybe-005"),
    ]
    assert reasons == {"fragility_unavailable": 1}
    entries, _ = rank_artists(candidates, "momentum", 0.8)
    assert entries[0].artist.artist_id == "vybe-002"
