"""Task 05.1: reliability metadata, interval scoring and independent-evaluation isolation."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.telemetry import Telemetry
from app.dataset import load_dataset, sha256
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.artifacts import DEFAULT_ARTIFACT_DIR, ForecastingManifest
from app.intelligence.forecasting.intervals import interval_score
from app.intelligence.forecasting.reliability import (
    MIN_EVALUATION_ORIGINS,
    WARNING_RULES,
    best_reference,
    horizon_role,
    relative_width,
    reliability_warnings,
)
from app.intelligence.forecasting.service import ForecastService
from app.main import create_app
from scripts.evaluate_forecasting_independent import (
    frozen_protocol,
    frozen_record,
    isolated,
)
from scripts.generate_dataset import generate_dataset

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "synthetic"
PREFIX = "/api/v1/intelligence"
REPORT = json.loads((DEFAULT_ARTIFACT_DIR / "evaluation" / "report.json").read_bytes())


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    with TestClient(create_app(Settings.model_construct(dataset_dir=DATA))) as client:
        yield client


def forecast(api: TestClient, query: str) -> dict:
    response = api.get(f"{PREFIX}/artists/vybe-001/forecast?{query}")
    assert response.status_code == 200
    return response.json()


def test_interval_score_cases() -> None:
    lower, upper = np.array([10.0, 10.0, 10.0]), np.array([20.0, 20.0, 20.0])
    actual = np.array([15.0, 6.0, 23.0])
    scores = interval_score(lower, upper, actual, alpha=0.2)
    # Inside: width only. Below: 10 + (2 / 0.2) * 4. Above: 10 + (2 / 0.2) * 3.
    assert scores.tolist() == pytest.approx([10.0, 50.0, 40.0])
    assert interval_score(lower, upper, lower, 0.05).tolist() == pytest.approx([10.0] * 3)
    with pytest.raises(ValueError, match="Upper"):
        interval_score(upper, lower, actual, 0.2)
    with pytest.raises(ValueError, match="finite"):
        interval_score(np.array([np.nan]), np.array([1.0]), np.array([1.0]), 0.2)
    for alpha in (0.0, 1.0, -0.1, 1.5):
        with pytest.raises(ValueError, match="alpha"):
            interval_score(lower, upper, actual, alpha)


def test_relative_width_and_roles() -> None:
    point = np.array([100.0, 0.5])
    assert relative_width(point, np.array([50.0, 0.0]), np.array([150.0, 2.0])) == pytest.approx(
        (100 / 100 + 2 / 1) / 2
    )
    with pytest.raises(ValueError):
        relative_width(point, np.array([2.0, 2.0]), np.array([1.0, 1.0]))
    assert [horizon_role(h) for h in (7, 14, 30)] == [
        "short_term",
        "suggested_discovery_horizon",
        "experimental_long_horizon",
    ]


def test_warning_rules_are_deterministic_and_documented() -> None:
    base = dict(
        horizon=7,
        report_exists=True,
        evidence_visible=True,
        evidence_available=True,
        origin_count=4,
        forecast_relative_width=0.3,
        predictive_precision=0.35,
        reference_precision=0.05,
    )
    assert reliability_warnings(**base) == ["synthetic_validation_only"]
    hidden = base | {"evidence_visible": False, "evidence_available": False}
    assert reliability_warnings(**hidden) == [
        "synthetic_validation_only",
        "evaluation_unavailable",
        "holdout_evaluation_postdates_as_of",
    ]
    long = base | {
        "horizon": 30,
        "origin_count": MIN_EVALUATION_ORIGINS - 1,
        "forecast_relative_width": 1.0,
        "predictive_precision": 0.0,
        "reference_precision": 0.4,
    }
    warnings = reliability_warnings(**long)
    assert warnings == [
        "synthetic_validation_only",
        "limited_evaluation_origins",
        "experimental_long_horizon",
        "wide_prediction_interval",
        "weak_historical_breakout_precision",
    ]
    assert set(warnings) <= set(WARNING_RULES)
    # Hidden evidence never produces evidence-derived warnings.
    assert "weak_historical_breakout_precision" not in reliability_warnings(
        **long | {"evidence_visible": False, "evidence_available": False}
    )
    assert best_reference(
        {
            "momentum_feature": {"precision_at_10": 0.4},
            "absolute_popularity": {"precision_at_10": 0.4},
        }
    ) == ("momentum_feature", 0.4)


@pytest.mark.parametrize(
    ("metric", "horizon", "level"), [("streams", 30, 80), ("listeners", 14, 95)]
)
def test_dataset_end_reliability_matches_frozen_report(
    api: TestClient, metric: str, horizon: int, level: int
) -> None:
    payload = forecast(api, f"metric={metric}&horizon_days={horizon}&interval_level={level}")
    reliability = payload["reliability"]
    assert reliability["evidence_timing"]["timing"] == "available_at_as_of"
    accuracy = reliability["historical_accuracy"]
    scores = REPORT["holdout"][metric][str(horizon)]
    model = payload["model_id"]
    assert accuracy["model_id"] == model
    assert accuracy["evaluation_origin_count"] == len(scores["origins"])
    assert accuracy["evaluation_forecast_count"] == scores["models"][model]["series"]
    assert accuracy["mase"] == pytest.approx(scores["models"][model]["mase"])
    assert accuracy["relative_mase_reduction_vs_naive"] == pytest.approx(
        1 - accuracy["mase"] / accuracy["naive_mase"]
    )
    intervals = reliability["interval_calibration"]
    frozen = REPORT["holdout_intervals"][metric][str(horizon)][model][str(level)]
    assert intervals["empirical_interval_coverage"] == pytest.approx(
        frozen["daily_empirical_coverage"]
    )
    assert intervals["interval_relative_width"] == pytest.approx(frozen["mean_relative_width"])
    points = payload["forecast_points"]
    own = np.mean(
        [(p["upper_bound"] - p["lower_bound"]) / max(p["predicted_value"], 1.0) for p in points]
    )
    assert intervals["forecast_interval_relative_width"] == pytest.approx(own)
    ranking = REPORT["predictive_ranking"][metric][str(horizon)]["mean_over_origins"]
    assert reliability["historical_ranking"]["precision_at_10"] == pytest.approx(
        ranking["predictive_expected_growth"]["precision_at_10"]
    )
    expected = reliability_warnings(
        horizon=horizon,
        report_exists=True,
        evidence_visible=True,
        evidence_available=True,
        origin_count=accuracy["evaluation_origin_count"],
        forecast_relative_width=own,
        predictive_precision=reliability["historical_ranking"]["precision_at_10"],
        reference_precision=reliability["historical_ranking"]["best_reference_precision_at_10"],
    )
    assert reliability["reliability_warnings"] == expected
    assert payload["warnings"][:2] == ["synthetic_data", "experimental_forecast"]


def test_streams_30_day_flags_reflect_weak_evidence(api: TestClient) -> None:
    warnings = forecast(api, "horizon_days=30")["reliability"]["reliability_warnings"]
    for name in ("limited_evaluation_origins", "experimental_long_horizon"):
        assert name in warnings
    assert "weak_historical_breakout_precision" in warnings
    assert (
        "weak_historical_breakout_precision"
        not in (forecast(api, "horizon_days=14")["reliability"]["reliability_warnings"])
    )


@pytest.mark.parametrize(
    ("horizon", "as_of", "training_cutoff", "intervals_available"),
    [(7, "2025-04-01", "2025-04-01", False), (30, "2025-06-28", "2025-05-30", True)],
)
def test_historical_requests_withhold_holdout_evidence(
    api: TestClient, horizon: int, as_of: str, training_cutoff: str, intervals_available: bool
) -> None:
    payload = forecast(api, f"horizon_days={horizon}&as_of={as_of}")
    assert payload["training_cutoff"] == training_cutoff
    assert payload["prediction_intervals"]["available"] is intervals_available
    assert payload["prediction_intervals"]["holdout_daily_empirical_coverage"] is None
    reliability = payload["reliability"]
    assert reliability["evidence_timing"]["timing"] == "postdates_as_of"
    for section in ("historical_accuracy", "interval_calibration", "historical_ranking"):
        item = reliability[section]
        assert item["available"] is False
        assert item["unavailable_reason"] == "holdout_evaluation_postdates_as_of"
    accuracy = reliability["historical_accuracy"]
    assert all(
        accuracy[key] is None
        for key in ("mase", "wape", "macro_wape", "directional_accuracy", "evaluation_origin_count")
    )
    calibration = reliability["interval_calibration"]
    assert calibration["empirical_interval_coverage"] is None
    assert calibration["interval_relative_width"] is None
    assert "holdout_evaluation_postdates_as_of" in reliability["reliability_warnings"]
    assert "weak_historical_breakout_precision" not in reliability["reliability_warnings"]
    assert "limited_evaluation_origins" not in reliability["reliability_warnings"]
    assert reliability["historical_ranking"]["precision_at_10"] is None
    assert payload["evaluation_metrics"] is None


def test_ranking_and_definitions_reliability(api: TestClient) -> None:
    latest = api.get(f"{PREFIX}/rankings/predictive-breakout?horizon_days=14&limit=3").json()
    evidence = latest["reliability"]["historical_ranking"]
    assert evidence["available"] is True
    assert evidence["ordering"] == "predictive_expected_growth"
    conservative = api.get(
        f"{PREFIX}/rankings/predictive-breakout?horizon_days=14&limit=3"
        "&order_by=conservative_growth"
    ).json()["reliability"]["historical_ranking"]
    assert conservative["ordering"] == "predictive_conservative_growth"
    assert conservative["available"] is True
    historical = api.get(
        f"{PREFIX}/rankings/predictive-breakout?horizon_days=14&limit=3&as_of=2025-06-10"
        "&genre=Indie&country=US"
    ).json()["reliability"]
    assert historical["historical_ranking"]["precision_at_10"] is None
    definitions = api.get(f"{PREFIX}/forecasting/definitions").json()
    assert definitions["suggested_discovery_horizon_days"] == 14
    assert definitions["recommended_display_interval_level"] == 80
    assert set(definitions["reliability_rules"]) == set(WARNING_RULES)
    schema = api.get("/openapi.json").json()
    params = schema["paths"][f"{PREFIX}/artists/{{artist_id}}/forecast"]["get"]["parameters"]
    defaults = {p["name"]: p["schema"].get("default") for p in params}
    assert defaults["horizon_days"] == 30
    assert defaults["interval_level"] == 80


def test_95_percent_conservative_ranking_withholds_unmatched_holdout(api: TestClient) -> None:
    response = api.get(
        f"{PREFIX}/rankings/predictive-breakout?horizon_days=30&limit=3"
        "&order_by=conservative_growth&interval_level=95"
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["interval_level"] == 95 and len(payload["items"]) == 3
    reliability = payload["reliability"]
    evidence = reliability["historical_ranking"]
    assert not evidence["available"]
    assert evidence["unavailable_reason"] == "no_holdout_ranking_record_for_interval_level"
    assert evidence["precision_at_10"] is None
    assert "evaluation_unavailable" in reliability["reliability_warnings"]
    assert "weak_historical_breakout_precision" not in reliability["reliability_warnings"]


def test_line_endings_are_protected_for_checksummed_files() -> None:
    rules = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "data/synthetic/** -text" in rules
    assert "artifacts/forecasting/** -text" in rules
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    for name, digest in manifest["sha256"].items():
        assert sha256(DATA / name) == digest
    for name in ("artists.json", "manifest.json"):
        assert b"\r\n" not in (DATA / name).read_bytes()


def test_independent_workspace_and_frozen_artifacts_are_guarded(tmp_path: Path) -> None:
    for protected in (DATA, DATA / "child", ROOT / "artifacts" / "forecasting"):
        with pytest.raises(ValueError, match="outside"):
            isolated(protected)
    assert isolated(tmp_path / "workspace") == (tmp_path / "workspace").resolve()
    manifest = ForecastingManifest.model_validate_json(
        (DEFAULT_ARTIFACT_DIR / "manifest.json").read_bytes()
    )
    record = frozen_record(manifest, "streams", date(2025, 5, 30), date(2025, 5, 30))
    assert record.training_cutoff == date(2025, 5, 30)
    with pytest.raises(ValueError, match="after the first"):
        frozen_record(manifest, "streams", date(2025, 6, 29), date(2025, 5, 30))
    protocol = frozen_protocol(manifest, 20261213)
    assert protocol == frozen_protocol(manifest, 20261213)
    assert protocol["origins_by_horizon"]["30"] == ["2025-05-30"]
    assert protocol["frozen_artifacts"]["selection_sha256"] == manifest.selection.sha256


def test_production_service_rejects_an_independent_dataset(tmp_path: Path) -> None:
    directory = tmp_path / "independent"
    generate_dataset(directory, 20261213, date(2025, 1, 1))
    dataset = load_dataset(directory)
    assert sha256(directory / "metrics.parquet") != sha256(DATA / "metrics.parquet")
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    service = ForecastService(
        AnalysisService(dataset, telemetry), telemetry, DEFAULT_ARTIFACT_DIR, directory
    )
    assert service.bundle.status == "incompatible"
    assert "dataset_id_mismatch" in service.bundle.issues
    assert service.bundle.report is None and service.bundle.snapshot is None
