import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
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
from app.intelligence.similarity import (
    WEIGHTS,
    Representation,
    SimilarityService,
    behavioral,
    compare,
    project,
    trajectory,
)
from app.main import create_app
from app.schemas.features import AnalysisWindow
from scripts.benchmark_forecasting import close
from scripts.generate_integration_kit import INTEGRATION, PREFIX, ROOT, SIMILARITY_EXAMPLES

DATA = ROOT / "data/synthetic"
PAIR = f"{PREFIX}/artists/vybe-001/similarity/vybe-002"
RANK = f"{PREFIX}/artists/vybe-001/similar"


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    with TestClient(
        create_app(Settings.model_construct(dataset_dir=DATA, telemetry_enabled=True))
    ) as client:
        yield client


def build_service(dataset: Dataset, revision: str = "fixture") -> SimilarityService:
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    analysis = AnalysisService(dataset, telemetry)
    return SimilarityService(analysis, LifecycleService(analysis, telemetry), revision)


def test_behavioral_identity_zero_and_opposite_vectors() -> None:
    zeros = np.zeros(len(WEIGHTS))
    spread = np.linspace(0, 100, len(WEIGHTS))
    assert behavioral(spread, spread) == (100, len(WEIGHTS), 1)
    assert behavioral(zeros, zeros) == (100, len(WEIGHTS), 1)
    assert behavioral(zeros, zeros + 100) == (0, len(WEIGHTS), 1)
    assert behavioral(zeros, spread) == behavioral(spread, zeros)
    assert 0 < behavioral(zeros, spread)[0] < 100


def test_behavioral_coverage_requires_count_and_weight() -> None:
    valid = np.zeros(len(WEIGHTS))
    partly_missing = np.array([np.nan, np.inf, np.nan, 0, 0, 0, 0])
    assert behavioral(valid, partly_missing) == (100, 4, 0.70)
    insufficient_weight = np.array([0, 0, 0, 0, np.nan, np.nan, np.nan])
    assert behavioral(valid, insufficient_weight) == (None, 4, 0.50)


def test_trajectory_shape_level_and_opposite_direction() -> None:
    x = np.linspace(5, 6, 14)
    left = np.expm1(x)
    bigger = np.expm1(x + 4)
    inverse = np.expm1(x[::-1])
    score, evidence, reason = trajectory(left, bigger, 14)
    assert reason is None and score == pytest.approx(100)
    assert evidence.pearson_correlation == pytest.approx(1)
    assert evidence.right_median_streams > 40 * evidence.left_median_streams
    score, evidence, _ = trajectory(left, inverse, 14)
    assert score < 15 and evidence.pearson_correlation == pytest.approx(-1)


def test_constant_and_missing_trajectories() -> None:
    outcome, evidence, reason = trajectory(np.ones(7), np.full(7, 100), 7)
    assert outcome is None and reason == "constant_trajectory"
    assert evidence.pearson_correlation is None
    left = np.arange(7, dtype=float)
    right = left.copy()
    right[:2] = [np.nan, np.inf]
    score, evidence, reason = trajectory(left, right, 7)
    assert score is None and evidence.paired_days == 5
    assert reason == "insufficient_paired_stream_days"
    assert trajectory(left, np.arange(7, dtype=float), 7)[0] == pytest.approx(100)


def test_hybrid_requires_both_components() -> None:
    constant = Representation(np.zeros(len(WEIGHTS)), np.ones(7), ())
    score = compare(constant, constant, "hybrid", 7)
    assert score.overall is None and score.behavior == 100
    assert score.reason == "hybrid_component_unavailable"
    assert compare(constant, constant, "behavioral", 7).overall == 100


def test_pair_is_symmetric_and_hybrid_uses_fixed_weights(api: TestClient) -> None:
    first = api.get(PAIR).raise_for_status().json()
    reverse = api.get(f"{PREFIX}/artists/vybe-002/similarity/vybe-001").raise_for_status().json()
    for mode in ("behavioral", "trajectory"):
        result = api.get(PAIR, params={"mode": mode}).raise_for_status().json()["similarity"]
        assert result["overall_similarity"] == result[f"{mode}_similarity"]
    a, b = first["similarity"], reverse["similarity"]
    assert a["overall_similarity"] == b["overall_similarity"]
    assert a["overall_similarity"] == pytest.approx(
        0.6 * a["behavioral_similarity"] + 0.4 * a["trajectory_similarity"]
    )
    assert a["trajectory"]["left_median_streams"] == b["trajectory"]["right_median_streams"]
    for left, right in zip(
        first["comparable_features"], reverse["comparable_features"], strict=True
    ):
        assert left["score_difference"] == -right["score_difference"]
        assert left["left_raw_value"] == right["right_raw_value"]


def test_matching_excludes_self_and_paginates_filtered_ranking(api: TestClient) -> None:
    params = {"genre": "indie", "country": "us", "limit": 1}
    first = api.get(RANK, params=params).raise_for_status().json()
    second = api.get(RANK, params=params | {"offset": 1}).raise_for_status().json()
    for index, result in enumerate((first, second), 1):
        item = result["items"][0]
        assert item["rank"] == index
        assert item["artist"]["artist"]["artist_id"] != "vybe-001"
        assert item["artist"]["artist"]["genre"] == "Indie"
        assert item["artist"]["artist"]["country"] == "US"
        assert result["matching_count"] == result["eligible_count"] + result["excluded_count"]
    assert (
        first["items"][0]["similarity"]["overall_similarity"]
        >= (second["items"][0]["similarity"]["overall_similarity"])
    )


def test_matching_ties_use_artist_id(monkeypatch: pytest.MonkeyPatch) -> None:
    dataset = load_dataset(DATA)
    service = build_service(dataset)
    scope = service.scope(None, AnalysisWindow.DAYS_30)
    same = service.representation("vybe-001", scope)
    monkeypatch.setattr(service, "representation", lambda *_: same)
    candidates = [dataset.artists[2], dataset.artists[1]]
    result = service.similar("vybe-001", candidates, "hybrid", scope, 2, 0)
    assert [item.artist.artist.artist_id for item in result.items] == ["vybe-002", "vybe-003"]


def test_historical_pair_ignores_future_values_and_labels() -> None:
    dataset = load_dataset(DATA)
    cutoff = date(2025, 4, 1)
    expected = build_service(
        replace(dataset, metrics=dataset.metrics.filter(pl.col("date") <= cutoff))
    )
    poisoned = dataset.metrics.with_columns(
        pl.when(pl.col("date") > cutoff).then(10**9).otherwise(pl.col(metric)).alias(metric)
        for metric in ("streams", "listeners", "saves")
    ).with_columns(pl.lit("private_label").alias("profile"))
    altered = build_service(replace(dataset, metrics=poisoned), revision="different")
    window = AnalysisWindow.DAYS_30
    expected_pair = expected.pair("vybe-001", "vybe-002", "hybrid", expected.scope(cutoff, window))
    actual_pair = altered.pair("vybe-001", "vybe-002", "hybrid", altered.scope(cutoff, window))
    assert actual_pair == expected_pair
    assert "private_label" not in actual_pair.model_dump_json()
    assert altered.representation("vybe-001", altered.scope(cutoff, window)).streams[-1] < 10**9


def test_private_file_not_required_for_similarity(tmp_path: Path) -> None:
    for name in ("artists.json", "metrics.parquet", "manifest.json"):
        (tmp_path / name).write_bytes((DATA / name).read_bytes())
    with TestClient(create_app(Settings.model_construct(dataset_dir=tmp_path))) as client:
        result = client.get(PAIR).raise_for_status().json()
    assert result["similarity"]["overall_similarity"] is not None
    assert all(feature["name"] in WEIGHTS for feature in result["comparable_features"])


@pytest.mark.parametrize(
    ("route", "status"),
    [
        (PAIR + "?mode=audio", 422),
        (RANK + "?limit=0", 422),
        (RANK + "?offset=-1", 422),
        (PAIR + "?window_days=15", 422),
        (RANK + "?as_of=2025-02-31", 422),
        (PAIR.replace("vybe-002", "vybe-999"), 404),
    ],
)
def test_similarity_validation(api: TestClient, route: str, status: int) -> None:
    assert api.get(route).status_code == status


def test_unavailable_evidence_serializes_as_null(api: TestClient) -> None:
    result = api.get(PAIR, params={"as_of": "2024-12-31"}).raise_for_status().json()
    assert result["as_of"] == "2024-12-31"
    evidence = result["similarity"]
    assert evidence["overall_similarity"] is None
    assert evidence["unavailable_reason"] == "hybrid_component_unavailable"
    assert evidence["comparable_feature_count"] == evidence["trajectory"]["paired_days"] == 0
    assert "insufficient_feature_overlap" in evidence["warnings"]
    assert "NaN" not in json.dumps(result, allow_nan=False)


def test_missing_historical_evidence_excludes_matches_and_map_rows(api: TestClient) -> None:
    params = {"as_of": "2024-12-31"}
    matches = api.get(RANK, params=params | {"genre": "indie", "country": "us"})
    result = matches.raise_for_status().json()
    assert result["matching_count"] > 0 and result["items"] == []
    assert result["eligible_count"] == 0
    assert result["exclusion_counts"] == {"hybrid_component_unavailable": result["matching_count"]}
    mapping = api.get(f"{PREFIX}/similarity/map", params=params).raise_for_status().json()
    assert mapping["items"] == mapping["explained_variance_ratio"] == []
    assert mapping["excluded_count"] == mapping["catalog_count"]
    assert mapping["unavailable_reason"] == "insufficient_pca_evidence"


def test_pca_is_deterministic_with_constant_features_and_rejects_rank_one() -> None:
    varying = np.array([[0, 0], [1, 0], [0, 1], [1, 1], [2, 2]], dtype=float)
    matrix = np.column_stack((varying, np.ones((5, len(WEIGHTS) - 2))))
    coordinates, variances = project(matrix)
    np.testing.assert_array_equal(coordinates, project(matrix)[0])
    assert coordinates.shape == (5, 2)
    assert sum(variances) == pytest.approx(1)
    assert project(np.tile(np.arange(5)[:, None], (1, len(WEIGHTS)))) is None


@pytest.mark.parametrize(("filename", "route"), SIMILARITY_EXAMPLES.items())
def test_example_matches_live_response(api: TestClient, filename: str, route: str) -> None:
    payload = api.get(route).raise_for_status().json()
    expected = json.loads((INTEGRATION / "examples" / filename).read_bytes())
    assert close(payload, expected)


def test_similarity_telemetry_records_fixed_names_and_cache_hits(api: TestClient) -> None:
    for _ in range(2):
        api.get(PAIR).raise_for_status()
    summary = api.get(f"{PREFIX}/telemetry/summary").raise_for_status().json()
    assert summary["operations"]["similarity_pair"]["count"] >= 2
    assert summary["caches"]["similarity_features"]["hits"] >= 2
    assert all("vybe-" not in label for label in summary["requests_by_route"])
