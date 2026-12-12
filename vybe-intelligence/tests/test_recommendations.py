import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.telemetry import Telemetry
from app.dataset import Dataset, load_dataset
from app.intelligence.analysis import AnalysisService
from app.intelligence.lifecycle.service import LifecycleService
from app.intelligence.recommendation_rules import DISCOVERY_RULE, matches, recommendations
from app.intelligence.recommendations import RecommendationService, forecast_evidence
from app.main import create_app
from app.schemas.artists import Artist
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ArtistForecast
from app.schemas.recommendations import EvidenceDatum, EvidenceValue
from scripts.benchmark_forecasting import close
from scripts.generate_integration_kit import INTEGRATION, PREFIX, RECOMMENDATION_EXAMPLES, ROOT

DATA = ROOT / "data/synthetic"
ROUTE = f"{PREFIX}/artists/vybe-012/recommendations"
ARTIST = Artist(artist_id="vybe-999", name="Fixture", genre="Demo", country="US")
CUTOFF = date(2025, 4, 1)
WINDOW = AnalysisWindow.DAYS_30


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    with TestClient(
        create_app(Settings.model_construct(dataset_dir=DATA, telemetry_enabled=True))
    ) as client:
        yield client


def fixture_evidence(**values: EvidenceValue) -> dict[str, EvidenceDatum]:
    return {
        metric: EvidenceDatum(metric=metric, value=value, unit="fixture", source="trend_dna")
        for metric, value in ({"stream_coverage": 1.0} | values).items()
    }


def make_service(dataset: Dataset, revision: str) -> RecommendationService:
    analysis = AnalysisService(dataset, Telemetry(enabled=False, dataset_load_ms=None))
    return RecommendationService(
        analysis, LifecycleService(analysis, analysis.telemetry), revision, None, None, None
    )


@pytest.mark.parametrize(
    ("inputs", "rule_id"),
    [
        ({"momentum": 56, "trend_persistence": 58, "breakout_score": 48}, "observed_discovery"),
        ({"momentum": 54, "acceleration": 53}, "monitor_growth"),
        ({"viral_followup_evidence": True}, "recent_viral_followup"),
        (
            {"virality": 55, "trend_persistence": 50, "growth_sustainability": 40},
            "viral_persistence_gap",
        ),
        ({"lifecycle_state": "declining", "lifecycle_confirmed": True}, "confirmed_decline"),
        (
            {
                "lifecycle_state": "recovery",
                "recovery_status": "confirmed",
                "recovered_fraction": 0.3,
            },
            "confirmed_recovery",
        ),
        ({"momentum": 55, "engagement_quality": 30}, "engagement_gap"),
        ({"change_magnitude_pct": -20}, "downward_shift"),
        ({"stream_coverage": 0.749, "momentum": 100}, "collect_missing_streams"),
        ({"core_evidence_available": False}, "collect_core_evidence"),
    ],
)
def test_rules_at_documented_thresholds(inputs: dict[str, EvidenceValue], rule_id: str) -> None:
    items, _ = recommendations(
        ARTIST, CUTOFF, WINDOW, "sufficient", fixture_evidence(**inputs), [], []
    )
    assert rule_id in {item.rule_id for item in items}


def test_missing_values_are_not_zero_and_discovery_boundary_is_inclusive() -> None:
    assert not matches(DISCOVERY_RULE, fixture_evidence(momentum=56, breakout_score=48))
    args = {"trend_persistence": 58, "breakout_score": 48, "stream_coverage": 0.75}
    assert matches(DISCOVERY_RULE, fixture_evidence(momentum=56, **args))
    assert not matches(DISCOVERY_RULE, fixture_evidence(momentum=55.999, **args))
    items, _ = recommendations(ARTIST, CUTOFF, WINDOW, "limited", fixture_evidence(), [], [])
    assert items == []


def test_risk_first_stable_ids_and_conditional_actions() -> None:
    evidence = fixture_evidence(
        momentum=60,
        trend_persistence=60,
        breakout_score=50,
        fragility_penalty=5,
        viral_followup_evidence=True,
        genre_opportunity_score=60,
        genre_aggregate_growth_pct=8,
        genre_positive_growth_breadth=0.7,
    )
    one, risks = recommendations(ARTIST, CUTOFF, WINDOW, "sufficient", evidence, [], [])
    two, _ = recommendations(
        ARTIST, CUTOFF, WINDOW, "sufficient", dict(reversed(list(evidence.items()))), [], []
    )
    assert one == two
    assert [item.rule_id for item in one[:3]] == [
        "breakout_fragility",
        "recent_viral_followup",
        "observed_discovery",
    ]
    assert one[2].related_risks == [risk.recommendation_id for risk in risks]
    assert "Review the linked risks" in one[2].suggested_action.instruction
    assert len({item.recommendation_id for item in one}) == len(one)
    assert not one[0].related_risks


def test_genre_rank_alone_does_not_trigger_a_growth_action() -> None:
    evidence = fixture_evidence(
        genre_opportunity_score=95,
        genre_aggregate_growth_pct=-1,
        genre_positive_growth_breadth=0.75,
        momentum=60,
    )
    items, _ = recommendations(ARTIST, CUTOFF, WINDOW, "sufficient", evidence, [], [])
    assert not any(item.category == "genre_opportunity" for item in items)


def test_forecast_sign_conflict_preserves_both_findings() -> None:
    evidence = fixture_evidence(
        forecast_eligible=True,
        predicted_growth_pct=15,
        forecast_growth_lower_pct=2,
        forecast_growth_upper_pct=25,
        momentum=40,
    )
    items, risks = recommendations(ARTIST, CUTOFF, WINDOW, "sufficient", evidence, [], [])
    assert [item.rule_id for item in items] == [
        "forecast_observed_divergence",
        "experimental_forecast_followup",
    ]
    assert items[1].related_risks == [risks[0].recommendation_id]
    evidence["forecast_eligible"] = evidence["forecast_eligible"].model_copy(
        update={"value": False}
    )
    assert recommendations(ARTIST, CUTOFF, WINDOW, "sufficient", evidence, [], [])[0] == []


def test_forecast_requires_available_point_in_time_evidence_and_no_fallback() -> None:
    forecast = ArtistForecast.model_validate_json(
        (INTEGRATION / "examples/forecast_14d.json").read_bytes()
    )
    assert forecast_evidence(forecast).reliable_for_rule
    fallback = forecast.model_copy(
        update={
            "model_selection": forecast.model_selection.model_copy(
                update={"fallback_used": True, "fallback_reason": "fixture_reason"}
            )
        }
    )
    assert not forecast_evidence(fallback).reliable_for_rule
    assert forecast_evidence(fallback).fallback_reason == "fixture_reason"
    unavailable = forecast.reliability.model_copy(
        update={"reliability_warnings": ["wide_prediction_interval"]}
    )
    assert not forecast_evidence(
        forecast.model_copy(update={"reliability": unavailable})
    ).reliable_for_rule
    assert not forecast_evidence(
        forecast.model_copy(update={"as_of": date(2025, 6, 28)})
    ).reliable_for_rule
    assert not forecast_evidence(forecast.model_copy(update={"horizon_days": 30})).reliable_for_rule


def test_future_observations_and_private_labels_do_not_change_evidence() -> None:
    dataset = load_dataset(DATA)
    prefix = dataset.metrics.filter(pl.col("date") <= CUTOFF)
    poisoned = dataset.metrics.with_columns(
        pl.when(pl.col("date") > CUTOFF).then(10**9).otherwise(pl.col(metric)).alias(metric)
        for metric in ("streams", "listeners", "saves")
    ).with_columns(pl.lit("private_fixture_label").alias("profile"))
    baseline = make_service(replace(dataset, metrics=prefix), "prefix")
    altered = make_service(replace(dataset, metrics=poisoned), "poisoned")
    args = (dataset.artists[0].artist_id, CUTOFF, WINDOW, None, None, 10)
    assert baseline.response(*args) == altered.response(*args)


def test_recommendations_use_only_public_dataset_files(tmp_path: Path) -> None:
    for filename in ("artists.json", "metrics.parquet", "manifest.json"):
        (tmp_path / filename).write_bytes((DATA / filename).read_bytes())
    with TestClient(create_app(Settings.model_construct(dataset_dir=tmp_path))) as client:
        assert client.get(ROUTE).raise_for_status().json()["observed_evidence"]


def test_api_limits_and_filters_keep_stable_ids_and_risks(api: TestClient) -> None:
    full = api.get(ROUTE).raise_for_status().json()
    limited = api.get(ROUTE, params={"limit": 1}).raise_for_status().json()
    assert limited["items"] == full["items"][:1]
    assert limited["matched_count"] == full["matched_count"] and full["risks"]
    subset = (
        api.get(ROUTE, params={"category": "viral_event_followup", "priority": "high"})
        .raise_for_status()
        .json()
    )
    assert subset["items"] == [
        item
        for item in full["items"]
        if item["category"] == "viral_event_followup" and item["priority"] == "high"
    ]
    assert subset["items"] and subset["risks"] == full["risks"]


def test_api_historical_evidence_withholds_forecasting(api: TestClient) -> None:
    payload = (
        api.get(ROUTE, params={"as_of": CUTOFF.isoformat(), "window_days": 14})
        .raise_for_status()
        .json()
    )
    assert payload["as_of"] == CUTOFF.isoformat() and payload["window_days"] == 14
    assert payload["forecast_evidence"] is None
    assert payload["forecast_unavailable_reason"] == "forecast_context_requires_latest_cutoff"
    assert all(
        item["reference_date"] is None or item["reference_date"] <= payload["as_of"]
        for item in payload["observed_evidence"]
    )
    assert not any(item["source"] == "forecast" for item in payload["observed_evidence"])
    json.dumps(payload, allow_nan=False)


@pytest.mark.parametrize(
    ("route", "status"),
    [
        (ROUTE + "?limit=0", 422),
        (ROUTE + "?priority=critical", 422),
        (ROUTE + "?category=unknown", 422),
        (ROUTE + "?as_of=not-a-date", 422),
        (ROUTE.replace("vybe-012", "vybe-999"), 404),
    ],
)
def test_api_validation(api: TestClient, route: str, status: int) -> None:
    assert api.get(route).status_code == status


@pytest.mark.parametrize(("filename", "route"), RECOMMENDATION_EXAMPLES.items())
def test_actual_examples_match_api(api: TestClient, filename: str, route: str) -> None:
    actual = api.get(route).raise_for_status().json()
    assert close(actual, json.loads((INTEGRATION / "examples" / filename).read_bytes()))


def test_cache_is_shared_across_filters_and_telemetry_is_bounded(api: TestClient) -> None:
    before = api.get(f"{PREFIX}/telemetry/summary").raise_for_status().json()
    for limit in (1, 2):
        api.get(ROUTE, params={"limit": limit}).raise_for_status()
    after = api.get(f"{PREFIX}/telemetry/summary").raise_for_status().json()
    assert after["caches"]["recommendations"]["hits"] > before["caches"]["recommendations"]["hits"]
    assert after["operations"]["recommendations_uncached"]["count"] >= 1
    assert all("vybe-" not in label and "?" not in label for label in after["requests_by_route"])
