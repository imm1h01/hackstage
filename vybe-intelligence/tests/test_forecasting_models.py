from datetime import date
from pathlib import Path

import numpy as np
import pytest

from app.intelligence.forecasting.artifacts import (
    ForecastingManifest,
    compatibility_issues,
    load_global,
    save_global,
)
from app.intelligence.forecasting.baselines import ModelFailure
from app.intelligence.forecasting.candidates import GlobalModels, candidate_paths
from app.intelligence.forecasting.config import MAX_HORIZON
from app.intelligence.forecasting.features import FEATURE_NAMES, design_matrix, empty_table
from app.intelligence.forecasting.machine_learning import (
    RidgeModel,
    fit_ridge,
    fit_xgboost,
    predict_xgboost,
)
from app.intelligence.forecasting.statistical import fit_ets
from app.intelligence.forecasting.store import STEPS

WEEK = np.array([0.10, 0.05, -0.02, -0.08, -0.10, 0.0, 0.05])
SMALL_SEARCH = {"max_depth": 2, "min_child_weight": 5, "num_boost_round": 20}


def seasonal_series(days: int = 112, level: float = 2000.0) -> np.ndarray:
    rng = np.random.default_rng(7)
    noise = rng.normal(0, 0.01, days)
    return np.exp(np.log(level) + WEEK[np.arange(days) % 7] + noise)


def test_ets_recovers_weekly_pattern_on_a_clean_fixture() -> None:
    values = seasonal_series()
    fit = fit_ets(values, MAX_HORIZON)
    assert fit.configuration in {"ANA", "AAdA"}
    assert fit.path.shape == (30,) and np.all(np.isfinite(fit.path)) and np.all(fit.path >= 0)
    expected = np.log(2000) + WEEK[np.arange(112, 142) % 7]
    assert np.corrcoef(np.log(fit.path), expected)[0, 1] > 0.9
    assert fit.observations == 112


def test_ets_failures_are_explicit() -> None:
    with pytest.raises(ModelFailure, match="constant_series"):
        fit_ets(np.full(60, 300.0), 30)
    with pytest.raises(ModelFailure, match="insufficient_history"):
        fit_ets(seasonal_series(20), 30)
    gappy = seasonal_series()
    gappy[::5] = np.nan
    with pytest.raises(ModelFailure, match="too_many_missing_observations"):
        fit_ets(gappy, 30)
    sparse = seasonal_series()
    sparse[[40, 80]] = np.nan
    assert np.all(np.isfinite(fit_ets(sparse, 30).path))


def test_trending_series_and_zero_activity_fallback() -> None:
    growth = 300 * np.exp(0.015 * np.arange(90)) * (1 + 0.01 * np.sin(np.arange(90)))
    assert np.mean(fit_ets(growth, 30).path) > np.mean(growth[-7:])
    zeros = np.zeros(60)
    table = empty_table(60, zeros)
    design = design_matrix(table, zeros, date(2025, 1, 1).toordinal(), np.array([59]), STEPS)
    paths, _ = candidate_paths(zeros, design, float(table["log_level"][-1]), None, ["ets", "naive"])
    assert isinstance(paths["ets"], ModelFailure) and paths["ets"].reason == "constant_series"
    assert np.array_equal(paths["naive"], np.zeros(30))


def panel(artists: int = 6, days: int = 100) -> tuple[np.ndarray, np.ndarray]:
    """Independent fixture panel: rows for origins 27..days-31 and steps 1..30."""
    rng = np.random.default_rng(11)
    features, targets = [], []
    ordinal = date(2025, 1, 1).toordinal()
    for artist in range(artists):
        values = 500 * (1 + artist) * np.exp(0.005 * artist * np.arange(days))
        values = values * rng.lognormal(0, 0.05, days)
        table = empty_table(days, values)
        origins = np.arange(27, days - 30)
        features.append(design_matrix(table, values, ordinal, origins, STEPS))
        origin = np.repeat(origins, 30)
        step = np.tile(STEPS, len(origins))
        targets.append(np.log1p(values[origin + step]) - table["log_level"][origin])
    return np.vstack(features), np.concatenate(targets)


def test_global_models_are_deterministic_and_clip_to_training_targets() -> None:
    features, target = panel()
    first = fit_xgboost(features, target, SMALL_SEARCH, threads=2)
    second = fit_xgboost(features, target, SMALL_SEARCH, threads=2)
    prediction = predict_xgboost(first, features[:60])
    assert np.array_equal(prediction, predict_xgboost(second, features[:60]))
    extreme = features[:2].copy()
    extreme[:, FEATURE_NAMES.index("lag_1")] = 50.0
    assert np.all(predict_xgboost(first, extreme) <= target.max())
    ridge = fit_ridge(features, target)
    extreme_ridge = ridge.predict(np.full((1, len(FEATURE_NAMES)), 1e6, dtype=np.float32))
    assert target.min() <= extreme_ridge[0] <= target.max()
    restored = RidgeModel.from_json(ridge.to_json())
    assert np.array_equal(restored.predict(features[:30]), ridge.predict(features[:30]))
    with_missing = features[:3].copy()
    with_missing[:, :5] = np.nan
    assert np.all(np.isfinite(ridge.predict(with_missing)))


def test_artifacts_round_trip_and_reject_tampering(tmp_path: Path) -> None:
    features, target = panel(3, 80)
    models = GlobalModels(
        date(2025, 3, 1),
        fit_xgboost(features, target, SMALL_SEARCH, 1),
        fit_ridge(features, target),
    )
    booster, ridge = save_global(tmp_path, "streams", models)
    payload = {
        "metric": "streams",
        "training_start": "2025-01-01",
        "training_cutoff": "2025-03-01",
        "training_rows": len(target),
        "xgboost_configuration": {"max_depth": 2},
        "xgboost": booster.model_dump(),
        "ridge": ridge.model_dump(),
    }
    from app.intelligence.forecasting.artifacts import GlobalArtifact

    record = GlobalArtifact.model_validate(payload)
    loaded = load_global(tmp_path, record)
    assert loaded.training_cutoff == date(2025, 3, 1)
    assert np.array_equal(
        predict_xgboost(loaded.xgboost, features[:30]),
        predict_xgboost(models.xgboost, features[:30]),
    )
    (tmp_path / ridge.path).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        load_global(tmp_path, record)


def test_compatibility_detects_dataset_and_version_changes() -> None:
    manifest = ForecastingManifest.model_validate_json(
        (Path(__file__).resolve().parents[1] / "artifacts/forecasting/manifest.json").read_bytes()
    )
    assert (
        compatibility_issues(manifest, manifest.dataset_id, manifest.dataset_metrics_sha256) == []
    )
    changed = manifest.model_copy(update={"feature_schema_version": "other"})
    issues = compatibility_issues(changed, "another-dataset", "0" * 64)
    assert {
        "feature_schema_version_mismatch",
        "dataset_id_mismatch",
        "dataset_revision_mismatch",
    } <= set(issues)
