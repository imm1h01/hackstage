import json
import math
import shutil
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.telemetry import Telemetry
from app.dataset import load_dataset, sha256
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.artifacts import DEFAULT_ARTIFACT_DIR
from app.intelligence.forecasting.responses import artist_forecast
from app.intelligence.forecasting.service import ForecastService
from app.main import create_app
from app.schemas.telemetry import TelemetrySummary
from scripts.benchmark_forecasting import forecast_tolerances
from scripts.generate_integration_kit import FORECAST_EXAMPLES, INTEGRATION, PREFIX, ROOT

DATA = ROOT / "data/synthetic"
END = date(2025, 6, 29)


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    with TestClient(create_app(Settings.model_construct(dataset_dir=DATA))) as client:
        yield client


def assert_close(actual: object, expected: object, where: str = "$", *, live: bool = False) -> None:
    """Check exact structure and metadata, allowing small drift in optimizer outputs."""
    if isinstance(expected, float) or isinstance(actual, float):
        assert isinstance(actual, int | float) and isinstance(expected, int | float), where
        rel_tol, abs_tol = forecast_tolerances(where, live=live)
        assert math.isclose(actual, expected, rel_tol=rel_tol, abs_tol=abs_tol), where
    elif isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), where
        for key in expected:
            assert_close(actual[key], expected[key], f"{where}.{key}", live=live)
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), where
        for index, (left, right) in enumerate(zip(actual, expected, strict=True)):
            assert_close(left, right, f"{where}[{index}]", live=live)
    else:
        assert actual == expected, where


@pytest.mark.parametrize(("filename", "route"), FORECAST_EXAMPLES.items())
def test_examples_match_live_contract(api: TestClient, filename: str, route: str) -> None:
    response = api.get(route)
    assert response.status_code == 200
    expected = json.loads((INTEGRATION / "examples" / filename).read_bytes())
    assert_close(response.json(), expected, live=filename == "forecast_point_in_time.json")


def test_live_forecast_tolerance_is_limited_to_model_outputs() -> None:
    assert_close(
        {"forecast_points": [{"predicted_value": 3663.8413140976063}]},
        {"forecast_points": [{"predicted_value": 3663.841397291797}]},
        live=True,
    )
    assert_close(
        {"forecast_summary": {"expected_growth_pct": 0.00002}},
        {"forecast_summary": {"expected_growth_pct": -0.00001}},
        live=True,
    )
    with pytest.raises(AssertionError, match="wape"):
        assert_close(
            {"evaluation_metrics": {"wape": 0.1}},
            {"evaluation_metrics": {"wape": 0.100001}},
            live=True,
        )
    with pytest.raises(AssertionError, match="predicted_value"):
        assert_close(
            {"forecast_points": [{"predicted_value": 3664.0}]},
            {"forecast_points": [{"predicted_value": 3663.84}]},
            live=True,
        )


def observed(artist_id: str, metric: str, start: date, end: date) -> list[float]:
    frame = pl.read_parquet(DATA / "metrics.parquet").filter(
        (pl.col("artist_id") == artist_id) & pl.col("date").is_between(start, end)
    )
    return frame.sort("date")[metric].cast(pl.Float64).to_list()


@pytest.mark.parametrize("horizon", [7, 14, 30])
@pytest.mark.parametrize(
    ("metric", "as_of"), [("streams", None), ("listeners", None), ("streams", "2025-06-10")]
)
def test_forecast_dates_bounds_totals_and_growth(
    api: TestClient, horizon: int, metric: str, as_of: str | None
) -> None:
    params: dict[str, object] = {"horizon_days": horizon, "metric": metric}
    if as_of is not None:
        params["as_of"] = as_of
    body = api.get(f"{PREFIX}/artists/vybe-007/forecast", params=params).json()
    cutoff = date.fromisoformat(as_of) if as_of else END
    assert body["availability"] == "available"
    assert body["as_of"] == cutoff.isoformat() and body["horizon_days"] == horizon
    points = body["forecast_points"]
    expected_dates = [(cutoff + timedelta(days=step)).isoformat() for step in range(1, horizon + 1)]
    assert [point["date"] for point in points] == expected_dates
    assert [point["days_ahead"] for point in points] == list(range(1, horizon + 1))
    assert body["forecast_start_date"] == expected_dates[0]
    assert body["forecast_end_date"] == expected_dates[-1]
    values = [point["predicted_value"] for point in points]
    for point in points:
        assert point["lower_bound"] <= point["predicted_value"] <= point["upper_bound"]
    summary = body["forecast_summary"]
    if metric == "streams":
        assert summary["total_predicted_value"] == pytest.approx(sum(values), rel=1e-12)
        assert summary["total_unavailable_reason"] is None
    else:
        assert summary["total_predicted_value"] is None
        assert summary["total_unavailable_reason"] == "daily_listeners_are_not_additive_across_days"
    assert summary["end_of_horizon_value"] == values[-1]
    assert summary["end_block_mean"] == pytest.approx(np.mean(values[-7:]), rel=1e-12)
    assert summary["end_block_start_date"] == expected_dates[-7]
    baseline = body["historical_baseline"]
    window = observed("vybe-007", metric, cutoff - timedelta(days=6), cutoff)
    assert baseline["start_date"] == (cutoff - timedelta(days=6)).isoformat()
    assert baseline["mean_daily_value"] == pytest.approx(np.mean(window), rel=1e-12)
    assert baseline["latest_value"] == window[-1]
    growth = 100 * (summary["end_block_mean"] / baseline["mean_daily_value"] - 1)
    assert summary["expected_growth_pct"] == pytest.approx(growth, rel=1e-12)
    assert summary["growth_lower_pct"] <= summary["expected_growth_pct"]
    assert summary["expected_growth_pct"] <= summary["growth_upper_pct"]
    assert body["model_selection"]["scope"] == "global_per_metric_and_horizon"
    assert body["model_id"] == body["model_selection"]["used_model"]
    assert body["prediction_intervals"]["available"] is True
    assert body["data_source"] == "synthetic" and body["experimental"] is True
    assert "synthetic_data" in body["warnings"]


def test_point_in_time_defaults_and_unavailable_cutoffs(api: TestClient) -> None:
    route = f"{PREFIX}/artists/vybe-007/forecast"
    early = api.get(route, params={"as_of": "2025-04-01", "horizon_days": 7}).json()
    assert early["model_selection"]["scope"] == "a_priori_default"
    assert early["model_id"] == "ets"
    assert early["prediction_intervals"]["available"] is False
    assert early["prediction_intervals"]["unavailable_reason"] == (
        "calibration_evidence_postdates_as_of"
    )
    assert early["evaluation_metrics"] is None
    assert "holdout_evaluation_postdates_as_of" in early["warnings"]
    recent = api.get(route, params={"as_of": "2025-06-10", "horizon_days": 7}).json()
    assert recent["prediction_intervals"]["available"] is True
    assert recent["prediction_intervals"]["holdout_daily_empirical_coverage"] is None
    assert recent["evaluation_metrics"] is None
    latest = api.get(route, params={"horizon_days": 7}).json()
    assert latest["evaluation_metrics"]["period"] == "final_holdout"
    assert latest["prediction_intervals"]["holdout_daily_empirical_coverage"] is not None
    assert "holdout_evaluation_postdates_as_of" not in latest["warnings"]
    tiny = api.get(route, params={"as_of": "2025-01-10", "horizon_days": 7}).json()
    assert tiny["availability"] == "available"
    assert tiny["model_selection"]["fallback_used"] is True
    assert tiny["model_id"] != "ets"
    for as_of, reason in [
        ("2024-12-01", "as_of_before_first_observation"),
        ("2025-07-15", "as_of_after_latest_observation"),
    ]:
        body = api.get(route, params={"as_of": as_of}).json()
        assert body["availability"] == "unavailable"
        assert body["unavailable_reason"] == reason
        assert body["forecast_points"] == [] and body["forecast_summary"] is None


def test_validation_errors_and_static_routes(api: TestClient) -> None:
    forecast = f"{PREFIX}/artists/vybe-001/forecast"
    for params in [
        {"horizon_days": 10},
        {"metric": "saves"},
        {"interval_level": 90},
        {"as_of": "2025-02-31"},
    ]:
        assert api.get(forecast, params=params).status_code == 422
    assert api.get(f"{PREFIX}/artists/vybe-999/forecast").status_code == 404
    assert api.get(f"{PREFIX}/artists/vybe-999/forecast/evaluation").status_code == 404
    ranking = f"{PREFIX}/rankings/predictive-breakout"
    for params in [
        {"limit": 0},
        {"limit": 51},
        {"offset": -1},
        {"order_by": "popularity"},
        {"minimum_activity": -1},
    ]:
        assert api.get(ranking, params=params).status_code == 422
    leaderboard = f"{PREFIX}/forecasting/leaderboard"
    assert api.get(leaderboard, params={"period": "test"}).status_code == 422
    assert "ranking_version" in api.get(ranking, params={"limit": 1}).json()
    assert api.get(f"{PREFIX}/rankings/breakout?limit=1").json()["items"]
    compare = f"{PREFIX}/artists/compare?artist_ids=vybe-001&artist_ids=vybe-002"
    assert api.get(compare).status_code == 200


def test_leaderboard_matches_frozen_report(api: TestClient) -> None:
    report = json.loads((DEFAULT_ARTIFACT_DIR / "evaluation/report.json").read_bytes())
    for period, section in [("final_holdout", "holdout"), ("development", "development")]:
        body = api.get(
            f"{PREFIX}/forecasting/leaderboard",
            params={"metric": "listeners", "horizon_days": 14, "period": period},
        ).json()
        expected = report[section]["listeners"]["14"]["models"]
        entries = body["entries"]
        assert [entry["rank"] for entry in entries] == list(range(1, len(expected) + 1))
        assert [entry["mase"] for entry in entries] == sorted(entry["mase"] for entry in entries)
        for entry in entries:
            assert entry["mase"] == expected[entry["model_id"]]["mase"]
            assert entry["wape"] == expected[entry["model_id"]]["wape"]
        selected = [entry["model_id"] for entry in entries if entry["selected"]]
        assert selected == [report["selection"]["listeners"]["14"]["selected_model"]]


def test_models_endpoint_reports_verified_artifacts(api: TestClient) -> None:
    body = api.get(f"{PREFIX}/forecasting/models").json()
    manifest = json.loads((DEFAULT_ARTIFACT_DIR / "manifest.json").read_bytes())
    assert body["artifact_status"] == "available" and body["artifact_issues"] == []
    assert len(body["artifacts"]) == 2 * len(manifest["global_models"])
    for record in body["artifacts"]:
        assert sha256(DEFAULT_ARTIFACT_DIR / record["path"]) == record["sha256"]
        assert record["training_cutoff"] <= manifest["dataset_end"]
    snapshot = body["serving_snapshot"]
    assert snapshot["available"] is True and snapshot["as_of"] == manifest["dataset_end"]
    assert snapshot["entries"] == 240
    assert body["fallback_chain"][-1] == "naive"


def test_snapshot_replay_equals_live_computation() -> None:
    dataset = load_dataset(DATA)
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    analysis = AnalysisService(dataset, telemetry)
    replay = ForecastService(analysis, telemetry, DEFAULT_ARTIFACT_DIR, DATA)
    live = ForecastService(analysis, telemetry, DEFAULT_ARTIFACT_DIR, DATA, use_snapshot=False)
    for artist_id in ("vybe-002", "vybe-061", "vybe-118"):
        for metric in ("streams", "listeners"):
            for horizon, level in ((7, 80), (30, 95)):
                left = artist_forecast(replay, artist_id, metric, horizon, None, level)
                right = artist_forecast(live, artist_id, metric, horizon, None, level)
                assert_close(left.model_dump(), right.model_dump(), live=True)
    assert replay.cache_summary()["forecast_snapshot"].misses == 0
    assert live.cache_summary()["forecast_snapshot"].hits == 0


def copy_artifacts(tmp_path: Path) -> Path:
    target = tmp_path / "artifacts"
    shutil.copytree(DEFAULT_ARTIFACT_DIR, target)
    return target


def forecast_with(artifacts: Path) -> tuple[dict, dict]:
    settings = Settings.model_construct(dataset_dir=DATA, forecast_artifact_dir=artifacts)
    with TestClient(create_app(settings)) as client:
        forecast = client.get(f"{PREFIX}/artists/vybe-005/forecast?horizon_days=7").json()
        models = client.get(f"{PREFIX}/forecasting/models").json()
    return forecast, models


def test_missing_and_tampered_artifacts_fall_back_explicitly(tmp_path: Path) -> None:
    forecast, models = forecast_with(tmp_path / "missing")
    assert models["artifact_status"] == "missing"
    assert models["artifact_issues"] == ["manifest_not_found"]
    assert forecast["availability"] == "available" and forecast["model_id"] == "ets"
    assert forecast["model_selection"]["scope"] == "a_priori_default"
    assert "forecasting_artifacts_missing" in forecast["warnings"]
    assert forecast["prediction_intervals"]["available"] is False

    tampered = copy_artifacts(tmp_path)
    selection = tampered / "selection.json"
    selection.write_text(selection.read_text(encoding="utf-8") + " ", encoding="utf-8")
    forecast, models = forecast_with(tampered)
    assert models["artifact_status"] == "incompatible"
    assert models["artifact_issues"] == ["artifact_load_error:ValueError"]
    assert forecast["model_selection"]["scope"] == "a_priori_default"


def test_stale_snapshot_is_ignored_and_computed_live(tmp_path: Path) -> None:
    artifacts = copy_artifacts(tmp_path)
    snapshot_path = artifacts / "serving/snapshot.json"
    snapshot = json.loads(snapshot_path.read_bytes())
    first = next(iter(snapshot["bound_artifacts"]))
    snapshot["bound_artifacts"][first] = "0" * 64
    snapshot["artists"]["streams"]["vybe-005"]["paths"]["ensemble_ets_xgboost"][0] = 1e9
    snapshot_path.write_text(json.dumps(snapshot), encoding="utf-8")
    manifest_path = artifacts / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["serving_snapshot"]["sha256"] = sha256(snapshot_path)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    forecast, models = forecast_with(artifacts)
    assert models["artifact_status"] == "available"
    assert models["serving_snapshot"]["available"] is False
    assert models["serving_snapshot"]["issues"] == ["snapshot_artifacts_mismatch"]
    assert forecast["forecast_points"][0]["predicted_value"] < 1e6
    canonical = json.loads((INTEGRATION / "examples/forecast_7d.json").read_bytes())
    assert canonical["model_id"] == forecast["model_id"]


def test_telemetry_counts_forecasts_with_bounded_labels() -> None:
    settings = Settings.model_construct(dataset_dir=DATA, telemetry_enabled=True)
    with TestClient(create_app(settings)) as client:
        for _ in range(2):
            assert client.get(f"{PREFIX}/artists/vybe-004/forecast").status_code == 200
        assert client.get(f"{PREFIX}/artists/vybe-004/forecast?as_of=2025-04-01").status_code == 200
        assert client.get(f"{PREFIX}/artists/vybe-004/forecast?as_of=2024-01-01").status_code == 200
        summary = TelemetrySummary.model_validate(client.get(f"{PREFIX}/telemetry/summary").json())
    assert summary.forecasting_version == "forecasting-1.0.0"
    assert summary.forecast_artifact_status == "available"
    assert summary.forecast_artifact_load_ms is not None
    assert summary.active_forecast_models == ["ensemble-equal-ets-xgboost-1.0.0"]
    assert summary.forecast_outcomes == {
        "selected_model": 1,
        "a_priori_default": 1,
        "fallback": 0,
        "unavailable": 1,
        "error": 0,
    }
    assert summary.caches["forecast"].hits == 1 and summary.caches["forecast"].misses == 3
    assert summary.caches["forecast_snapshot"].hits == 1
    assert summary.caches["forecast_snapshot"].misses == 1
    assert summary.operations["forecast_inference"].count == 1
    assert list(summary.requests_by_route) == ["/artists/{artist_id}/forecast"]
    assert summary.requests_by_route["/artists/{artist_id}/forecast"] == 4
