from collections.abc import Iterator

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.intelligence.forecasting.ranking import (
    average_ranks,
    kendall_tau_b,
    ordered,
    ranking_metrics,
    spearman,
)
from app.main import create_app
from scripts.generate_integration_kit import PREFIX, ROOT

RANKING = f"{PREFIX}/rankings/predictive-breakout"


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    settings = Settings.model_construct(dataset_dir=ROOT / "data/synthetic")
    with TestClient(create_app(settings)) as client:
        yield client


def test_sorting_pagination_and_counts(api: TestClient) -> None:
    full = api.get(RANKING, params={"horizon_days": 14, "limit": 50}).json()
    items = full["items"]
    keys = [(-item["ranking_value"], item["artist"]["artist_id"]) for item in items]
    assert keys == sorted(keys)
    assert [item["rank"] for item in items] == list(range(1, 51))
    assert all(item["ranking_value"] == item["expected_growth_pct"] for item in items)
    assert full["matching_count"] == 120
    assert full["eligible_count"] + full["excluded_count"] == full["matching_count"]
    assert sum(full["exclusion_counts"].values()) == full["excluded_count"]
    page = api.get(RANKING, params={"horizon_days": 14, "limit": 3, "offset": 4}).json()
    assert page["items"] == items[4:7]
    assert [item["rank"] for item in page["items"]] == [5, 6, 7]
    assert page["limit"] == 3 and page["offset"] == 4


def test_entries_agree_with_individual_forecasts_and_breakout(api: TestClient) -> None:
    body = api.get(RANKING, params={"horizon_days": 7, "limit": 4, "metric": "listeners"}).json()
    assert body["metric_unit"] == "listeners_per_day"
    for item in body["items"]:
        artist_id = item["artist"]["artist_id"]
        forecast = api.get(
            f"{PREFIX}/artists/{artist_id}/forecast",
            params={"horizon_days": 7, "metric": "listeners"},
        ).json()
        summary = forecast["forecast_summary"]
        assert item["expected_growth_pct"] == summary["expected_growth_pct"]
        assert item["conservative_growth_pct"] == summary["growth_lower_pct"]
        assert item["predicted_end_block_mean"] == summary["end_block_mean"]
        assert item["predicted_total"] is None
        assert item["model_id"] == forecast["model_id"]
        breakout = api.get(f"{PREFIX}/artists/{artist_id}/breakout").json()
        assert item["descriptive_breakout_score"] == breakout["final_score"]
        assert item["descriptive_breakout_category"] == breakout["category"]


def test_conservative_order_uses_lower_bound(api: TestClient) -> None:
    body = api.get(
        RANKING,
        params={"horizon_days": 30, "order_by": "conservative_growth", "limit": 20},
    ).json()
    assert body["order_by"] == "conservative_growth"
    values = [item["ranking_value"] for item in body["items"]]
    assert values == sorted(values, reverse=True)
    for item in body["items"]:
        assert item["ranking_value"] == item["conservative_growth_pct"]
        assert item["conservative_growth_pct"] <= item["expected_growth_pct"]
        assert item["end_block_lower"] <= item["predicted_end_block_mean"]
    wider = api.get(
        RANKING,
        params={
            "horizon_days": 30,
            "order_by": "conservative_growth",
            "interval_level": 95,
            "limit": 1,
        },
    ).json()
    assert wider["interval_level"] == 95


def test_filters_activity_floor_and_historical_cutoff(api: TestClient) -> None:
    filtered = api.get(RANKING, params={"genre": "POP", "country": "us", "limit": 50}).json()
    assert filtered["matching_count"] >= 1
    for item in filtered["items"]:
        assert item["artist"]["genre"].casefold() == "pop"
        assert item["artist"]["country"].casefold() == "us"
    none = api.get(RANKING, params={"minimum_activity": 1_000_000}).json()
    assert none["items"] == [] and none["eligible_count"] == 0
    assert none["exclusion_counts"] == {"below_minimum_activity": 120}
    missing = api.get(RANKING, params={"genre": "no-such-genre"}).json()
    assert missing["matching_count"] == 0 and missing["items"] == []
    historical = api.get(
        RANKING, params={"genre": "Electronic", "as_of": "2025-06-10", "horizon_days": 7}
    ).json()
    assert historical["as_of"] == "2025-06-10"
    assert historical["eligible_count"] >= 1
    for item in historical["items"]:
        assert item["model_id"] == "ensemble_ets_xgboost"
        assert "2025-06-10" in item["explanation"]
    early = api.get(RANKING, params={"genre": "Electronic", "as_of": "2025-04-01"}).json()
    assert early["items"][0]["model_id"] == "ets"
    assert early["items"][0]["conservative_growth_pct"] is None
    conservative = api.get(
        RANKING,
        params={"genre": "Electronic", "as_of": "2025-04-01", "order_by": "conservative_growth"},
    ).json()
    assert conservative["items"] == []
    assert conservative["exclusion_counts"] == {
        "conservative_bound_unavailable": conservative["matching_count"]
    }


def test_rank_statistics() -> None:
    array = np.array
    assert average_ranks(array([3.0, 1.0, 3.0, 2.0])).tolist() == [3.5, 1.0, 3.5, 2.0]
    assert spearman(array([1.0, 2.0, 3.0]), array([10.0, 20.0, 30.0])) == pytest.approx(1.0)
    assert spearman(array([1.0, 2.0, 3.0]), array([3.0, 2.0, 1.0])) == pytest.approx(-1.0)
    assert spearman(array([1.0, 1.0, 1.0]), array([1.0, 2.0, 3.0])) is None
    tau = kendall_tau_b(array([1.0, 2.0, 3.0, 4.0]), array([1.0, 3.0, 2.0, 4.0]))
    assert tau == pytest.approx(4 / 6)
    assert ordered({"b": 1.0, "a": 1.0, "c": 2.0}) == ["c", "a", "b"]


def test_ranking_metrics_precision_enrichment_and_recall() -> None:
    cohort = [f"a{index:02d}" for index in range(20)]
    realized = {artist: 0.01 * index for index, artist in enumerate(cohort)}
    events = {"a19", "a18"}
    perfect = ranking_metrics(realized, realized, events, cohort)
    assert perfect["spearman"] == pytest.approx(1.0)
    assert perfect["precision_at_5"] == pytest.approx(2 / 5)
    assert perfect["enrichment_at_5"] == pytest.approx((2 / 5) / (2 / 20))
    assert perfect["recall_at_10"] == 1.0
    reversed_scores = {artist: -value for artist, value in realized.items()}
    worst = ranking_metrics(reversed_scores, realized, events, cohort)
    assert worst["spearman"] == pytest.approx(-1.0)
    assert worst["precision_at_10"] == 0.0 and worst["recall_at_10"] == 0.0
    partial = ranking_metrics({"a19": 1.0}, realized, events, cohort)
    assert partial["coverage"] == pytest.approx(1 / 20)
    assert partial["precision_at_5"] == 1.0
