"""Forecasting artifact bundle: native XGBoost UBJSON, JSON ridge coefficients, no pickle."""

import json
from datetime import date
from importlib.metadata import version
from pathlib import Path

import xgboost as xgb
from pydantic import BaseModel, ConfigDict

from app.dataset import sha256
from app.intelligence.forecasting.candidates import GlobalModels
from app.intelligence.forecasting.config import (
    CALIBRATION_VERSION,
    FEATURE_SCHEMA_VERSION,
    FORECASTING_VERSION,
    SELECTION_RULE_VERSION,
)
from app.intelligence.forecasting.features import FEATURE_NAMES
from app.intelligence.forecasting.machine_learning import RidgeModel

DEFAULT_ARTIFACT_DIR = Path(__file__).resolve().parents[3] / "artifacts" / "forecasting"
DEPENDENCIES = ("numpy", "polars", "scipy", "statsmodels", "xgboost", "pandas")


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ArtifactFile(Record):
    path: str
    sha256: str


class GlobalArtifact(Record):
    metric: str
    training_start: date
    training_cutoff: date
    training_rows: int
    xgboost_configuration: dict[str, float | int | str]
    xgboost: ArtifactFile
    ridge: ArtifactFile


class ForecastingManifest(Record):
    forecasting_version: str
    feature_schema_version: str
    calibration_version: str
    selection_rule_version: str
    dataset_id: str
    dataset_metrics_sha256: str
    dataset_start: date
    dataset_end: date
    metrics: list[str]
    horizons: list[int]
    interval_levels: list[int]
    development_origins: list[date]
    holdout_origin: date
    holdout_origins: dict[str, list[date]]
    selection_cutoff: date
    feature_names: list[str]
    seed: int
    threads: int
    xgboost_search: list[dict[str, float | int]]
    global_models: list[GlobalArtifact]
    selection: ArtifactFile
    calibration: ArtifactFile
    evaluation: ArtifactFile | None
    holdout_predictions: ArtifactFile | None
    serving_snapshot: ArtifactFile | None = None
    dependencies: dict[str, str]
    generated_by: str
    committed: bool
    artist_limit: int | None = None


def dependency_versions() -> dict[str, str]:
    return {name: version(name) for name in DEPENDENCIES}


def artifact_file(root: Path, path: Path) -> ArtifactFile:
    return ArtifactFile(path=path.relative_to(root).as_posix(), sha256=sha256(path))


def save_global(root: Path, metric: str, models: GlobalModels) -> tuple[ArtifactFile, ArtifactFile]:
    folder = root / "models"
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{metric}-{models.training_cutoff.isoformat()}"
    booster_path = folder / f"xgboost_global-{stem}.ubj"
    ridge_path = folder / f"ridge_global-{stem}.json"
    models.xgboost.save_model(booster_path)
    ridge_path.write_text(models.ridge.to_json() + "\n", encoding="utf-8", newline="\n")
    return artifact_file(root, booster_path), artifact_file(root, ridge_path)


def verified(root: Path, record: ArtifactFile) -> Path:
    path = (root / record.path).resolve()
    if root.resolve() not in path.parents:
        raise ValueError("Artifact path escapes the artifact directory")
    if sha256(path) != record.sha256:
        raise ValueError(f"Checksum mismatch: {record.path}")
    return path


def load_global(root: Path, record: GlobalArtifact) -> GlobalModels:
    booster = xgb.Booster()
    booster.load_model(verified(root, record.xgboost))
    booster.set_param({"nthread": 1})
    if booster.feature_names != list(FEATURE_NAMES):
        raise ValueError("XGBoost feature schema does not match this service")
    ridge = RidgeModel.from_json(verified(root, record.ridge).read_text(encoding="utf-8"))
    return GlobalModels(record.training_cutoff, booster, ridge)


def load_json(root: Path, record: ArtifactFile) -> dict:
    return json.loads(verified(root, record).read_text(encoding="utf-8"))


def compatibility_issues(
    manifest: ForecastingManifest, dataset_id: str, metrics_sha256: str | None
) -> list[str]:
    """Reasons the bundle cannot serve this code and dataset. Empty means compatible."""
    issues = []
    if manifest.forecasting_version != FORECASTING_VERSION:
        issues.append("forecasting_version_mismatch")
    if manifest.feature_schema_version != FEATURE_SCHEMA_VERSION:
        issues.append("feature_schema_version_mismatch")
    if manifest.calibration_version != CALIBRATION_VERSION:
        issues.append("calibration_version_mismatch")
    if manifest.selection_rule_version != SELECTION_RULE_VERSION:
        issues.append("selection_rule_version_mismatch")
    if manifest.feature_names != list(FEATURE_NAMES):
        issues.append("feature_names_mismatch")
    if manifest.dataset_id != dataset_id:
        issues.append("dataset_id_mismatch")
    if metrics_sha256 is not None and manifest.dataset_metrics_sha256 != metrics_sha256:
        issues.append("dataset_revision_mismatch")
    return issues


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=1, default=str)
    path.write_text(encoded + "\n", encoding="utf-8", newline="\n")
