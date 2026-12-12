"""Precomputed serving paths at the dataset end, written offline by the runtime code path.

The snapshot only stores what ``ForecastService`` would compute live for the latest cutoff. It is
bound to the manifest's selection, calibration and pooled model checksums, so any retraining makes
it unusable instead of stale. Requests for any other cutoff are always computed live.
"""

from datetime import date

import numpy as np
from pydantic import BaseModel, ConfigDict

from app.intelligence.forecasting.artifacts import ForecastingManifest
from app.intelligence.forecasting.baselines import ModelFailure
from app.intelligence.forecasting.candidates import Path as CandidatePath
from app.intelligence.forecasting.config import (
    CALIBRATION_VERSION,
    FEATURE_SCHEMA_VERSION,
    FORECASTING_VERSION,
    ModelId,
)

SNAPSHOT_FORMAT = "forecast-serving-snapshot-1.0.0"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SnapshotEntry(Record):
    paths: dict[str, list[float] | str]
    global_cutoff: date | None
    scale: float | None
    ets_configuration: str | None
    ets_convergence_warning: bool


class ServingSnapshot(Record):
    snapshot_format: str
    forecasting_version: str
    feature_schema_version: str
    calibration_version: str
    dataset_id: str
    dataset_metrics_sha256: str
    as_of: date
    bound_artifacts: dict[str, str]
    artists: dict[str, dict[str, SnapshotEntry]]


def bound_artifacts(manifest: ForecastingManifest) -> dict[str, str]:
    """Checksums of every artifact that determines a serving path."""
    bound = {
        manifest.selection.path: manifest.selection.sha256,
        manifest.calibration.path: manifest.calibration.sha256,
    }
    for record in manifest.global_models:
        bound[record.xgboost.path] = record.xgboost.sha256
        bound[record.ridge.path] = record.ridge.sha256
    return bound


def snapshot_issues(snapshot: ServingSnapshot, manifest: ForecastingManifest) -> list[str]:
    issues = []
    if snapshot.snapshot_format != SNAPSHOT_FORMAT:
        issues.append("snapshot_format_mismatch")
    if (
        snapshot.forecasting_version != FORECASTING_VERSION
        or snapshot.feature_schema_version != FEATURE_SCHEMA_VERSION
        or snapshot.calibration_version != CALIBRATION_VERSION
    ):
        issues.append("snapshot_version_mismatch")
    if (
        snapshot.dataset_id != manifest.dataset_id
        or snapshot.dataset_metrics_sha256 != manifest.dataset_metrics_sha256
        or snapshot.as_of != manifest.dataset_end
    ):
        issues.append("snapshot_dataset_mismatch")
    if snapshot.bound_artifacts != bound_artifacts(manifest):
        issues.append("snapshot_artifacts_mismatch")
    return issues


def encode_paths(paths: dict[ModelId, CandidatePath]) -> dict[str, list[float] | str]:
    """Float paths as exact JSON floats, failures as their reason string."""
    return {
        model: path.reason if isinstance(path, ModelFailure) else [float(v) for v in path]
        for model, path in sorted(paths.items())
    }


def decode_paths(paths: dict[str, list[float] | str]) -> dict[ModelId, CandidatePath]:
    return {
        model: ModelFailure(path) if isinstance(path, str) else np.array(path, dtype=float)
        for model, path in paths.items()
    }
