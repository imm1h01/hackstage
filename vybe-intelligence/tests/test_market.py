import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.telemetry import Telemetry
from app.dataset import Dataset, load_dataset
from app.intelligence.analysis import AnalysisService
from app.intelligence.lifecycle.service import LifecycleService
from app.intelligence.market import (
    WEIGHTS,
    MarketService,
    concentration,
    discovery_signals,
    distribution,
    opportunity_score,
    stream_grid,
)
from app.main import create_app
from app.schemas.features import AnalysisWindow
from app.schemas.market import Distribution
from scripts.benchmark_forecasting import close
from scripts.generate_integration_kit import INTEGRATION, MARKET_EXAMPLES, PREFIX, ROOT

DATA = ROOT / "data/synthetic"
MARKET = f"{PREFIX}/market"


@pytest.fixture(scope="module")
def dataset() -> Dataset:
    return load_dataset(DATA)


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    with TestClient(
        create_app(Settings.model_construct(dataset_dir=DATA, telemetry_enabled=True))
    ) as client:
        yield client


def build_market(dataset: Dataset, revision: str = "fixture") -> MarketService:
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    analysis = AnalysisService(dataset, telemetry)
    return MarketService(analysis, LifecycleService(analysis, telemetry), revision)


def score_inputs() -> Distribution:
    return distribution(np.array([50.0] * 5))


def test_score_exact_weights_reconciliation_and_bounds() -> None:
    score = opportunity_score(0, 0.6, score_inputs(), 1, 5, 5)
    assert score.final_score == score.base_score == pytest.approx(53)
    assert score.coverage == 1
    assert {item.feature: item.effective_weight for item in score.contributions} == WEIGHTS
    assert sum(item.contribution for item in score.contributions) == pytest.approx(
        score.final_score
    )
    assert 0 <= opportunity_score(-100, 0, score_inputs(), 1, 5, 5).final_score < score.final_score
    assert (
        score.final_score < opportunity_score(10**9, 1, score_inputs(), 1, 5, 5).final_score <= 100
    )


@pytest.mark.parametrize(
    ("coverage", "eligible", "growth_count", "breakout_count", "reason"),
    [
        (1, 4, 4, 4, "insufficient_complete_artists"),
        (0.79, 5, 5, 5, "insufficient_cohort_coverage"),
        (1, 5, 4, 5, "insufficient_positive_baselines"),
        (1, 7, 7, 5, "insufficient_breakout_coverage"),
    ],
)
def test_opportunity_score_requires_evidence(
    coverage: float, eligible: int, growth_count: int, breakout_count: int, reason: str
) -> None:
    score = opportunity_score(
        10, 0.75, distribution(np.full(breakout_count, 20.0)), coverage, eligible, growth_count
    )
    assert score.unavailable_reason == reason
    assert score.final_score is None
    assert all(item.contribution is None for item in score.contributions)


def test_hhi_uses_fractional_shares_and_zero_is_unavailable() -> None:
    result = concentration(np.array([6.0, 2.0, 1.0, 1.0]))
    assert result.hhi == pytest.approx(0.42)
    assert result.top_artist_share == pytest.approx(0.60)
    assert result.top_three_share == pytest.approx(0.90)
    assert concentration(np.zeros(4)).hhi is None
    assert concentration(np.array([])).eligible_streams is None


def test_discovery_carries_numeric_evidence_and_ranked_representatives(dataset: Dataset) -> None:
    artists = list(dataset.artists[:5])
    breakout = np.array([52.0, 60.0, 48.0, 55.0, 63.0])
    deltas = np.array([-10.0, 5.0, 4.0, 6.0, 30.0])
    score = opportunity_score(12, 0.80, distribution(breakout), 1, 5, 5)
    signals = {
        signal.category: signal
        for signal in discovery_signals(artists, deltas, breakout, 12, 0.8, 2 / 3, score, 1)
    }
    assert set(signals) == {
        "broad_catalog_growth",
        "promising_artist_cohort",
        "concentrated_growth",
    }
    assert signals["concentrated_growth"].evidence["top_positive_change_share"] == 2 / 3
    assert signals["concentrated_growth"].representative_artist_ids[0] == artists[4].artist_id
    assert signals["promising_artist_cohort"].evidence["median_breakout"] == 55


def test_balanced_cohort_and_trend_missing_dates(dataset: Dataset) -> None:
    artists = tuple(
        artist.model_copy(update={"genre": genre, "country": country})
        for artist, genre, country in zip(
            dataset.artists[:3],
            ("Test genre", "test genre", "Test genre"),
            ("JP", "US", "JP"),
            strict=True,
        )
    )
    start = date(2025, 3, 1)
    streams = (
        [10, 10, 10, 999, 20, 20, 20],
        [30, 30, 30, 0, 15, 15, 15],
        [None, None, None, None, 1000, 1000, 1000],
    )
    metrics = pl.DataFrame(
        [
            (artist.artist_id, start + timedelta(days=index), value)
            for artist, series in zip(artists, streams, strict=True)
            for index, value in enumerate(series)
            if value is not None
        ],
        schema={"artist_id": pl.String, "date": pl.Date, "streams": pl.Int64},
        orient="row",
    )
    market = build_market(replace(dataset, artists=artists, metrics=metrics))
    scope = market.scope(start + timedelta(days=6), AnalysisWindow.DAYS_7)
    group = market.groups("genre", market.filter("TEST GENRE", None))
    assert group == {"Test genre": (0, 1, 2)}
    assert market.groups("country", (0, 1, 2)) == {"JP": (0, 2), "US": (1,)}
    cohort = market.summary("genre", "Test genre", group["Test genre"], scope)
    assert cohort.artist_count == 3 and cohort.eligible_artist_count == 2
    assert cohort.previous_daily_streams == 40 and cohort.recent_daily_streams == 35
    assert cohort.aggregate_growth_pct == pytest.approx(-12.5)
    assert cohort.artist_growth_pct.median == pytest.approx(25)
    assert cohort.positive_growth_breadth == 0.5
    assert cohort.growing_artists == cohort.declining_artists == 1
    assert cohort.catalog_concentration.eligible_streams == 1224
    assert cohort.observed_streams == 4224 and cohort.observation_coverage == pytest.approx(17 / 21)
    assert cohort.breakout_scores.count == 0 and cohort.median_momentum is None
    trends = market.trends("Test genre", None, (0, 1, 2), scope)
    assert trends.comparable_artist_count == 2
    assert trends.points[0].incomplete and trends.points[0].missing_observations == 1
    assert trends.points[-1].observed_streams == 1035
    assert trends.points[-1].comparable_streams == 35


def test_missing_metric_and_zero_activity(dataset: Dataset) -> None:
    one_artist = replace(dataset, artists=dataset.artists[:1])
    absent = build_market(replace(one_artist, metrics=dataset.metrics.drop("streams")))
    scope = absent.scope(None, AnalysisWindow.DAYS_7)
    missing = absent.summary("genre", "fixture", (0,), scope)
    assert missing.observed_streams is None
    assert missing.aggregate_growth_pct is None and missing.observation_coverage == 0
    zero = build_market(
        replace(
            one_artist,
            metrics=dataset.metrics.with_columns(
                pl.lit(0).alias("streams"),
                pl.lit(0).alias("listeners"),
                pl.lit(0).alias("saves"),
            ),
        )
    )
    result = zero.summary("genre", "fixture", (0,), scope)
    assert result.observed_streams == 0 and result.observation_coverage == 1
    assert result.aggregate_growth_pct is result.positive_growth_breadth is None
    assert result.catalog_concentration.hhi is None
    assert "zero_previous_activity" in result.warnings


def test_stream_grid_excludes_duplicates_unsupported_artists_and_future() -> None:
    cutoff = date(2025, 3, 4)
    rows = pl.DataFrame(
        [
            ("a", cutoff - timedelta(days=1), 7),
            ("a", cutoff, 5),
            ("a", cutoff, 9),
            ("a", cutoff + timedelta(days=1), 1000),
            ("b", cutoff, 2),
        ],
        schema={"artist_id": pl.String, "date": pl.Date, "streams": pl.Int64},
        orient="row",
    )
    grid = stream_grid(rows, {"a": 0}, cutoff, 3)
    np.testing.assert_equal(grid, [[np.nan, 7, np.nan]])


def test_future_observations_and_private_labels_do_not_change_market(dataset: Dataset) -> None:
    cutoff = date(2025, 4, 1)
    pre = dataset.metrics.filter(pl.col("date") <= cutoff)
    poisoned = dataset.metrics.with_columns(
        pl.when(pl.col("date") > cutoff).then(10**9).otherwise(pl.col(metric)).alias(metric)
        for metric in ("streams", "listeners", "saves")
    ).with_columns(pl.lit("private_label").alias("profile"))
    expected = build_market(replace(dataset, metrics=pre), "prefix")
    actual = build_market(replace(dataset, metrics=poisoned), "poisoned")
    scope = expected.scope(cutoff, AnalysisWindow.DAYS_30)
    cohort, members = next(iter(expected.groups("genre", expected.filter(None, None)).items()))
    assert actual.summary("genre", cohort, members, scope) == expected.summary(
        "genre", cohort, members, scope
    )
    assert actual.trends(cohort, None, members, scope) == expected.trends(
        cohort, None, members, scope
    )


def test_market_requires_only_public_dataset_files(tmp_path: Path) -> None:
    for filename in ("artists.json", "metrics.parquet", "manifest.json"):
        (tmp_path / filename).write_bytes((DATA / filename).read_bytes())
    with TestClient(create_app(Settings.model_construct(dataset_dir=tmp_path))) as client:
        response = client.get(f"{MARKET}/opportunities?limit=1").raise_for_status().json()
    assert response["items"][0]["opportunity_score"]["final_score"] is not None


def test_rank_pagination_and_country_roster_metadata(api: TestClient) -> None:
    base = api.get(f"{MARKET}/opportunities").raise_for_status().json()
    items = base["items"]
    expected = sorted(
        items,
        key=lambda item: (
            item["opportunity_score"]["final_score"] is None,
            -(item["opportunity_score"]["final_score"] or 0),
            item["cohort"].casefold(),
        ),
    )
    assert items == expected
    page = api.get(f"{MARKET}/opportunities?limit=2&offset=1").raise_for_status().json()
    assert page["items"] == items[1:3]
    nation = api.get(f"{MARKET}/countries?country=us&genre=indie").raise_for_status().json()
    row = nation["items"][0]
    assert row["dimension"] == "country" and row["cohort"] == "US"
    assert row["genre_artist_counts"] == {"Indie": row["artist_count"]}
    assert sum(row["lifecycle_distribution"].values()) == row["artist_count"]


@pytest.mark.parametrize(
    ("suffix", "status"),
    [
        ("/genres?limit=0", 422),
        ("/opportunities?offset=-1", 422),
        ("/genres/Unknown", 404),
        ("/trends?as_of=2025-02-31", 422),
        ("/trends?window_days=15", 422),
    ],
)
def test_market_api_validation(api: TestClient, suffix: str, status: int) -> None:
    assert api.get(MARKET + suffix).status_code == status


def test_trends_serializes_unavailable_observations(api: TestClient) -> None:
    response = api.get(f"{MARKET}/trends?as_of=2024-12-31&window_days=7").raise_for_status()
    result = response.json()
    assert len(result["points"]) == 7 and result["comparable_artist_count"] == 0
    for day in result["points"]:
        assert day["incomplete"] and day["missing_observations"] == result["artist_count"]
        assert day["comparable_streams"] is day["observed_streams"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(("filename", "route"), MARKET_EXAMPLES.items())
def test_market_example_matches_response(api: TestClient, filename: str, route: str) -> None:
    response = api.get(route).raise_for_status().json()
    assert close(response, json.loads((INTEGRATION / "examples" / filename).read_bytes()))


def test_market_cache_and_fixed_telemetry_names(api: TestClient) -> None:
    for _ in range(2):
        api.get(f"{MARKET}/opportunities?limit=1").raise_for_status()
    summary = api.get(f"{PREFIX}/telemetry/summary").raise_for_status().json()
    assert summary["caches"]["market_cohort"]["hits"] > 0
    assert summary["operations"]["market_opportunities"]["count"] >= 2
    assert all("vybe-" not in label and "?" not in label for label in summary["requests_by_route"])
