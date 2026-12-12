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
from app.dataset import load_dataset
from app.intelligence.analysis import AnalysisService
from app.main import create_app
from app.schemas.breakout import (
    ArtistComparison,
    BreakoutHistory,
    BreakoutProfile,
    Ranking,
    Sensitivity,
)
from app.schemas.features import AnalysisWindow
from scripts.generate_integration_kit import PREFIX, ROOT


@pytest.fixture(scope="module")
def breakout_client() -> Iterator[TestClient]:
    with TestClient(
        create_app(Settings.model_construct(dataset_dir=ROOT / "data/synthetic"))
    ) as client:
        yield client


def test_rankings_paginate_after_sorting_and_filter_by_catalog(breakout_client: TestClient) -> None:
    client = breakout_client
    for kind in ("breakout", "momentum"):
        first = Ranking.model_validate(client.get(f"{PREFIX}/rankings/{kind}?limit=2").json())
        second = Ranking.model_validate(
            client.get(f"{PREFIX}/rankings/{kind}?offset=2&limit=1").json()
        )
        assert [row.rank for row in first.items + second.items] == [1, 2, 3]
        assert [row.score for row in first.items + second.items] == sorted(
            (row.score for row in first.items + second.items), reverse=True
        )
        assert first.eligible_count + first.excluded_count == first.matching_count == 120
    filtered = Ranking.model_validate(
        client.get(f"{PREFIX}/rankings/breakout?genre=indie&country=us&market=US&limit=50").json()
    )
    assert filtered.matching_count > 0
    assert all(row.artist.genre == "Indie" and row.artist.country == "US" for row in filtered.items)
    early = Ranking.model_validate(
        client.get(f"{PREFIX}/rankings/breakout?as_of=2025-01-03").json()
    )
    assert early.items == [] and early.excluded_count == early.matching_count == 120
    assert sum(early.exclusion_counts.values()) == 120
    assert client.get(f"{PREFIX}/rankings/breakout?min_feature_coverage=1.01").status_code == 422


def test_comparison_route_is_static_and_scores_are_consistent(breakout_client: TestClient) -> None:
    client = breakout_client
    route = f"{PREFIX}/artists/compare"
    ids = ["vybe-001", "vybe-002", "vybe-003"]
    query = [("artist_ids", artist_id) for artist_id in ids]
    query += [("window_days", "60"), ("as_of", "2025-04-15")]
    response = client.get(route, params=query)
    assert response.status_code == 200
    comparison = ArtistComparison.model_validate(response.json())
    assert [item.artist.artist_id for item in comparison.artists] == ids
    assert len(comparison.differences) == 3
    lhs, rhs = [item.breakout.final_score for item in comparison.artists[:2]]
    assert comparison.differences[0].final_score_delta == lhs - rhs
    for artist in comparison.artists:
        single = client.get(
            f"{PREFIX}/artists/{artist.artist.artist_id}/breakout?as_of=2025-04-15&window_days=60"
        )
        assert single.json() == artist.breakout.model_dump(mode="json")
    assert client.get(route, params={"artist_ids": [ids[0], ids[0]]}).status_code == 422
    assert client.get(route, params={"artist_ids": [ids[0]]}).status_code == 422
    assert client.get(route, params={"artist_ids": [ids[0], "vybe-999"]}).status_code == 404


def test_history_uses_each_point_as_its_own_cutoff(breakout_client: TestClient) -> None:
    client = breakout_client
    path = f"{PREFIX}/artists/vybe-001/breakout"
    response = client.get(
        f"{path}/history?start_date=2025-01-03&end_date=2025-02-14&interval_days=14"
    )
    assert response.status_code == 200
    history = BreakoutHistory.model_validate(response.json())
    assert len(history.points) == 4 and history.points[0].availability == "unavailable"
    for point in history.points:
        profile = BreakoutProfile.model_validate(client.get(f"{path}?as_of={point.date}").json())
        assert (point.base_score, point.final_score, point.penalty) == (
            profile.base_score,
            profile.final_score,
            profile.fragility.penalty,
        )
    for params in (
        "start_date=2025-07-01&end_date=2025-01-01",
        "start_date=2025-01-01&end_date=2025-07-30",
        "start_date=2025-01-01&end_date=2025-03-02&interval_days=1",
    ):
        assert client.get(f"{path}/history?{params}").status_code == 400
    assert client.get(f"{path}/history?start_date=20250101&end_date=2025-02-01").status_code == 422


def test_sensitivity_and_json_contract(breakout_client: TestClient) -> None:
    client = breakout_client
    path = f"{PREFIX}/artists/vybe-001/breakout"
    original = client.get(path).json()
    sensitivity = Sensitivity.model_validate(
        client.get(f"{path}/sensitivity?perturbation=10").json()
    )
    assert sensitivity.availability == "available"
    assert all(case.original_score == original["final_score"] for case in sensitivity.scenarios)
    assert all(0 <= case.modified_feature_value <= 100 for case in sensitivity.scenarios)
    assert client.get(f"{path}/sensitivity?perturbation=26").status_code == 422
    assert client.get(path).json() == original
    json.dumps(original, allow_nan=False)


def test_future_observations_and_offline_labels_do_not_enter_scoring(tmp_path: Path) -> None:
    for filename in ("manifest.json", "artists.json", "metrics.parquet"):
        (tmp_path / filename).write_bytes((ROOT / "data/synthetic" / filename).read_bytes())
    dataset = load_dataset(tmp_path)
    cutoff = date(2025, 4, 15)
    changed = dataset.metrics.with_columns(
        pl.when(pl.col("date") > cutoff)
        .then(pl.col("streams") * 1000)
        .otherwise(pl.col("streams"))
        .alias("streams"),
        pl.lit("private-poison").alias("profile"),
    )
    metrics = Telemetry(enabled=False, dataset_load_ms=None)
    original = AnalysisService(dataset, metrics).breakout(
        "vybe-001", AnalysisWindow.DAYS_30, cutoff
    )
    modified = AnalysisService(replace(dataset, metrics=changed), metrics).breakout(
        "vybe-001", AnalysisWindow.DAYS_30, cutoff
    )
    assert original == modified
    assert "private-poison" not in original.model_dump_json()
