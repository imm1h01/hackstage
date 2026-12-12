import json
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
from app.intelligence.forecasting.artifacts import DEFAULT_ARTIFACT_DIR, ForecastingManifest
from app.intelligence.forecasting.config import FIRST_ORIGIN_INDEX, HORIZONS, split_plan
from app.intelligence.forecasting.features import design_matrix
from app.intelligence.forecasting.responses import artist_forecast
from app.intelligence.forecasting.service import ForecastService
from app.intelligence.forecasting.store import STEPS, aligned_values, build_store
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/synthetic"
PREFIX = "/api/v1/intelligence"


def service_for(dataset: Dataset, dataset_dir: Path | None = DATA) -> ForecastService:
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    return ForecastService(
        AnalysisService(dataset, telemetry), telemetry, DEFAULT_ARTIFACT_DIR, dataset_dir
    )


@pytest.fixture(scope="module")
def dataset() -> Dataset:
    return load_dataset(DATA)


@pytest.fixture(scope="module")
def service(dataset: Dataset) -> ForecastService:
    forecasting = service_for(dataset)
    assert forecasting.bundle.status == "available", forecasting.bundle.issues
    return forecasting


def test_training_store_matches_serving_point_in_time_design(
    dataset: Dataset, service: ForecastService
) -> None:
    subset = Dataset(dataset.summary, dataset.artists[9:11], dataset.metrics)
    store = build_store(subset, ("streams", "listeners"))
    start = dataset.summary.start_date
    for history in store.artists:
        rows = service.analysis.rows[(history.artist_id,)]
        for metric in ("streams", "listeners"):
            for cutoff in (date(2025, 2, 15), date(2025, 4, 1), date(2025, 6, 10)):
                index = (cutoff - start).days
                training = design_matrix(
                    history.tables[metric],
                    history.values[metric],
                    start.toordinal(),
                    np.array([index]),
                    STEPS,
                )
                values = aligned_values(rows, metric, start, cutoff)
                serving, _ = service._design(history.artist_id, metric, values, cutoff)
                np.testing.assert_array_equal(training, serving)


def poisoned(dataset: Dataset, cutoff: date) -> Dataset:
    later = pl.col("date") > cutoff
    metrics = dataset.metrics.with_columns(
        *(pl.when(later).then(pl.col(name) * 50).otherwise(pl.col(name)).alias(name)
          for name in ("streams", "listeners", "saves")),
    )  # fmt: skip
    return Dataset(dataset.summary, dataset.artists, metrics)


@pytest.mark.parametrize("cutoff", [date(2025, 4, 1), date(2025, 6, 10)])
def test_future_observations_cannot_change_a_forecast(
    dataset: Dataset, service: ForecastService, cutoff: date
) -> None:
    changed = service_for(poisoned(dataset, cutoff), None)
    assert changed.bundle.status == "available"
    for metric in ("streams", "listeners"):
        for horizon in HORIZONS:
            expected = artist_forecast(service, "vybe-010", metric, horizon, cutoff, 80)
            actual = artist_forecast(changed, "vybe-010", metric, horizon, cutoff, 80)
            assert actual.model_dump() == expected.model_dump()
    assert expected.model_selection.scope == (
        "global_per_metric_and_horizon" if cutoff >= date(2025, 5, 30) else "a_priori_default"
    )


def test_artifacts_and_calibration_respect_the_requested_as_of(service: ForecastService) -> None:
    bundle = service.bundle
    assert bundle.global_models("streams", date(2025, 5, 29)) is None
    assert bundle.global_models("streams", date(2025, 5, 30)).training_cutoff == date(2025, 5, 30)
    assert bundle.global_models("streams", date(2025, 6, 28)).training_cutoff == date(2025, 5, 30)
    assert bundle.global_models("streams", date(2025, 6, 29)).training_cutoff == date(2025, 6, 29)
    early = artist_forecast(service, "vybe-001", "streams", 30, date(2025, 5, 29), 80)
    assert early.model_selection.scope == "a_priori_default"
    assert early.model_id == "ets"
    assert not early.prediction_intervals.available
    assert early.prediction_intervals.unavailable_reason == "calibration_evidence_postdates_as_of"
    for horizon in HORIZONS:
        late = artist_forecast(service, "vybe-001", "streams", horizon, date(2025, 6, 15), 80)
        if late.model_id in {"xgboost_global", "ensemble_ets_xgboost", "ridge_global"}:
            assert late.training_cutoff == date(2025, 5, 30)
        assert all(point.date > date(2025, 6, 15) for point in late.forecast_points)


def test_selection_calibration_and_training_rows_use_only_completed_targets(
    service: ForecastService,
) -> None:
    manifest: ForecastingManifest = service.bundle.manifest
    cutoff = manifest.selection_cutoff
    plan = split_plan(manifest.dataset_start, manifest.dataset_end)
    assert cutoff == plan.holdout_origin == manifest.holdout_origin
    for metric, horizons in service.bundle.selection.items():
        for horizon, item in horizons.items():
            origins = [date.fromisoformat(day) for day in item["development_origins"]]
            assert all(origin + timedelta(days=int(horizon)) <= cutoff for origin in origins)
            assert item["selection_cutoff"] == cutoff.isoformat()
        for model, table in service.bundle.calibration[metric].items():
            for row in table["steps"]:
                eligible = [
                    origin
                    for origin in manifest.development_origins
                    if origin + timedelta(days=row["step"]) <= cutoff
                ]
                assert row["samples"] == 120 * len(eligible), (metric, model, row["step"])
    for record in manifest.global_models:
        last = (record.training_cutoff - manifest.dataset_start).days
        expected = 120 * sum(
            1
            for origin in range(FIRST_ORIGIN_INDEX, last)
            for step in range(1, 31)
            if origin + step <= last
        )
        assert record.training_rows == expected
    for horizon, origins in manifest.holdout_origins.items():
        assert all(origin >= cutoff for origin in origins), horizon


def test_runtime_never_reads_private_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    public = tmp_path / "public"
    public.mkdir()
    for name in ("manifest.json", "artists.json", "metrics.parquet"):
        (public / name).write_bytes((DATA / name).read_bytes())
    original = pl.read_parquet

    def guarded(source: object, *args: object, **kwargs: object) -> pl.DataFrame:
        if Path(str(source)).name == "evaluation.parquet":
            raise AssertionError("Private evaluation labels were read at runtime")
        return original(source, *args, **kwargs)

    monkeypatch.setattr(pl, "read_parquet", guarded)
    routes = [
        f"{PREFIX}/artists/vybe-003/forecast?horizon_days=14",
        f"{PREFIX}/artists/vybe-003/forecast/evaluation?horizon_days=7",
        f"{PREFIX}/rankings/predictive-breakout?limit=3&horizon_days=7&genre=pop",
    ]
    with TestClient(create_app(Settings.model_construct(dataset_dir=public))) as client:
        public_responses = [client.get(route).json() for route in routes]
    with TestClient(create_app(Settings.model_construct(dataset_dir=DATA))) as client:
        canonical = [client.get(route).json() for route in routes]
    assert public_responses == canonical
    assert public_responses[0]["availability"] == "available"
    holdout = original(DEFAULT_ARTIFACT_DIR / "evaluation/holdout_predictions.parquet")
    assert holdout.columns == [
        "metric",
        "model_id",
        "artist_id",
        "origin",
        "step",
        "date",
        "predicted",
        "actual",
    ]


def test_forecasting_code_does_not_reference_behavior_labels() -> None:
    sources = (ROOT / "app").rglob("*.py")
    offenders = [
        path.relative_to(ROOT).as_posix()
        for path in sources
        if "evaluation.parquet" in (text := path.read_text(encoding="utf-8")) or '"profile"' in text
    ]
    assert offenders == ["app/dataset.py"]
    payload = json.loads((DEFAULT_ARTIFACT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert not any("profile" in name for name in payload["feature_names"])

    def keys(value: object) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in keys(item)}
        return set()

    runtime_keys = {
        key
        for path in DEFAULT_ARTIFACT_DIR.rglob("*.json")
        for key in keys(json.loads(path.read_bytes()))
    }
    assert not any("profile" in key for key in runtime_keys)
