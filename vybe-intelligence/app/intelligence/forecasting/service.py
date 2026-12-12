"""Runtime forecasts from frozen artifacts. Never trains models during a request."""

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import perf_counter

import numpy as np
import polars as pl
from pydantic import ValidationError

from app.core.telemetry import Telemetry
from app.dataset import sha256
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.artifacts import (
    ForecastingManifest,
    compatibility_issues,
    load_global,
    load_json,
    verified,
)
from app.intelligence.forecasting.baselines import ModelFailure, Values
from app.intelligence.forecasting.candidates import (
    GLOBAL_MODELS,
    GlobalModels,
    candidate_paths,
)
from app.intelligence.forecasting.candidates import Path as CandidatePath
from app.intelligence.forecasting.config import (
    A_PRIORI_DEFAULT,
    CALIBRATION_VERSION,
    CONTEXT_WINDOW,
    FALLBACK_CHAIN,
    FEATURE_SCHEMA_VERSION,
    FIRST_ORIGIN_INDEX,
    FORECASTING_VERSION,
    GROWTH_BLOCK_DAYS,
    HORIZONS,
    METRICS,
    MODELS,
    ForecastMetric,
    ModelId,
)
from app.intelligence.forecasting.features import (
    design_matrix,
    empty_table,
    lifecycle_context,
    series_features,
    set_context,
    trend_dna_context,
)
from app.intelligence.forecasting.intervals import (
    SCALE_FEATURE,
    interval_bounds,
    residual_scale,
)
from app.intelligence.forecasting.snapshot import (
    ServingSnapshot,
    SnapshotEntry,
    decode_paths,
    snapshot_issues,
)
from app.intelligence.forecasting.store import STEPS, aligned_values
from app.intelligence.lifecycle.config import DEFAULT as LIFECYCLE_DEFAULT
from app.intelligence.lifecycle.engine import build_timeline
from app.intelligence.lifecycle.preprocessing import prepare_series
from app.schemas.telemetry import CacheSummary

RECENT_WINDOW = 28


class ArtifactBundle:
    """Verified, compatible forecasting artifacts or an explicit reason they are unusable."""

    def __init__(self, root: Path, dataset_id: str, metrics_sha256: str | None) -> None:
        self.root = root
        self.status = "missing"
        self.issues: list[str] = []
        self.manifest: ForecastingManifest | None = None
        self.selection: dict = {}
        self.calibration: dict = {}
        self.report: dict | None = None
        self.holdout: pl.DataFrame | None = None
        self.models: dict[str, list[GlobalModels]] = {}
        self.snapshot: ServingSnapshot | None = None
        self.snapshot_issues: list[str] = []
        self.identity = "none"
        path = root / "manifest.json"
        if not path.exists():
            self.issues.append("manifest_not_found")
            return
        try:
            manifest = ForecastingManifest.model_validate_json(path.read_bytes())
            issues = compatibility_issues(manifest, dataset_id, metrics_sha256)
            if issues:
                self.status, self.issues = "incompatible", issues
                return
            self.selection = load_json(root, manifest.selection)
            self.calibration = load_json(root, manifest.calibration)
            if manifest.evaluation is not None:
                self.report = load_json(root, manifest.evaluation)
            if manifest.holdout_predictions is not None:
                self.holdout = pl.read_parquet(verified(root, manifest.holdout_predictions))
            for record in manifest.global_models:
                self.models.setdefault(record.metric, []).append(load_global(root, record))
            if manifest.serving_snapshot is None:
                self.snapshot_issues = ["snapshot_not_found"]
            else:
                snapshot = ServingSnapshot.model_validate_json(
                    verified(root, manifest.serving_snapshot).read_bytes()
                )
                self.snapshot_issues = snapshot_issues(snapshot, manifest)
                self.snapshot = None if self.snapshot_issues else snapshot
        except (OSError, ValueError, ValidationError, pl.exceptions.PolarsError) as error:
            self.status, self.issues = (
                "incompatible",
                [f"artifact_load_error:{type(error).__name__}"],
            )
            self.models = {}
            self.snapshot = None
            return
        for models in self.models.values():
            models.sort(key=lambda item: item.training_cutoff)
        self.manifest = manifest
        self.identity = sha256(path)
        self.status = "available"

    @property
    def selection_cutoff(self) -> date | None:
        return None if self.manifest is None else self.manifest.selection_cutoff

    def global_models(self, metric: str, cutoff: date) -> GlobalModels | None:
        """The latest pooled model whose training targets all precede or equal the cutoff."""
        eligible = [item for item in self.models.get(metric, []) if item.training_cutoff <= cutoff]
        return eligible[-1] if eligible else None

    def selected(self, metric: str, horizon: int) -> dict | None:
        return self.selection.get(metric, {}).get(str(horizon))

    def holdout_scores(self, metric: str, horizon: int) -> dict | None:
        if self.report is None:
            return None
        return self.report["holdout"].get(metric, {}).get(str(horizon))

    def holdout_visible(self, cutoff: date) -> bool:
        """Holdout evidence is reported only at cutoffs on or after its last target date."""
        if self.report is None:
            return False
        return cutoff >= date.fromisoformat(self.report["split"]["holdout_last_target"])

    def snapshot_entry(self, metric: str, artist_id: str, cutoff: date) -> SnapshotEntry | None:
        if self.snapshot is None or cutoff != self.snapshot.as_of:
            return None
        return self.snapshot.artists.get(metric, {}).get(artist_id)


@dataclass(frozen=True)
class Computation:
    """All candidate paths needed for one artist, metric and cutoff, plus the chosen models."""

    artist_id: str
    metric: ForecastMetric
    cutoff: date
    values: Values
    unavailable_reason: str | None
    selection_valid: bool
    preferred: dict[int, ModelId]
    paths: dict[ModelId, CandidatePath]
    used: dict[int, ModelId | None]
    global_cutoff: date | None
    scale: float | None
    ets_configuration: str | None
    ets_convergence_warning: bool


class ForecastService:
    def __init__(
        self,
        analysis: AnalysisService,
        telemetry: Telemetry,
        artifact_dir: Path,
        dataset_dir: Path | None,
        *,
        use_snapshot: bool = True,
    ) -> None:
        self.analysis = analysis
        self.dataset = analysis.dataset
        self.telemetry = telemetry
        start = perf_counter()
        metrics_file = None if dataset_dir is None else dataset_dir / "metrics.parquet"
        self.bundle = ArtifactBundle(
            artifact_dir,
            self.dataset.summary.provenance.dataset_id,
            sha256(metrics_file) if metrics_file is not None and metrics_file.exists() else None,
        )
        self.load_ms = (perf_counter() - start) * 1000
        telemetry.register_forecasting(self.bundle.status, self.load_ms, self.active_models())
        self._compute = lru_cache(maxsize=1024)(self._calculate)
        self.use_snapshot = use_snapshot
        self.catalog_lock = Lock()
        self._counter_lock = Lock()
        self._snapshot_hits = 0
        self._live_computations = 0

    def active_models(self) -> list[str]:
        if self.bundle.status != "available":
            return [MODELS[A_PRIORI_DEFAULT].version]
        return sorted(
            {
                MODELS[item["selected_model"]].version
                for horizons in self.bundle.selection.values()
                for item in horizons.values()
            }
        )

    def computation(
        self, artist_id: str, metric: ForecastMetric, as_of: date | None
    ) -> Computation:
        return self._compute(
            self.dataset.summary.provenance.dataset_id,
            FORECASTING_VERSION,
            FEATURE_SCHEMA_VERSION,
            CALIBRATION_VERSION,
            self.bundle.identity,
            artist_id,
            metric,
            as_of or self.dataset.summary.end_date,
        )

    def _design(
        self, artist_id: str, metric: ForecastMetric, values: Values, cutoff: date
    ) -> tuple[np.ndarray | None, float]:
        index = len(values) - 1
        table = empty_table(len(values), values)
        level = float(table["log_level"][index])
        if index < FIRST_ORIGIN_INDEX:
            return None, level
        features = self.analysis.feature_profile(artist_id, CONTEXT_WINDOW, cutoff)[0].features
        rows = self.analysis.rows[(artist_id,)]
        timeline = build_timeline(
            prepare_series(rows, metric, cutoff),
            artist_id,
            metric,
            CONTEXT_WINDOW,
            LIFECYCLE_DEFAULT,
            changes=[],
        )
        set_context(
            table,
            index,
            trend_dna_context(features) | lifecycle_context(timeline.at(cutoff, CONTEXT_WINDOW)),
        )
        design = design_matrix(
            table, values, self.dataset.summary.start_date.toordinal(), np.array([index]), STEPS
        )
        return design, level

    def _calculate(
        self,
        dataset_id: str,
        forecasting_version: str,
        feature_version: str,
        calibration_version: str,
        bundle_identity: str,
        artist_id: str,
        metric: ForecastMetric,
        cutoff: date,
    ) -> Computation:
        summary = self.dataset.summary
        try:
            with self.telemetry.time("forecast"):
                result = self._forecast(
                    artist_id, metric, cutoff, summary.start_date, summary.end_date
                )
        except Exception:
            self.telemetry.count_forecast("error")
            raise
        if result.unavailable_reason is not None or all(m is None for m in result.used.values()):
            self.telemetry.count_forecast("unavailable")
        elif any(result.used[h] != result.preferred[h] for h in HORIZONS):
            self.telemetry.count_forecast("fallback")
        elif result.selection_valid:
            self.telemetry.count_forecast("selected_model")
        else:
            self.telemetry.count_forecast("a_priori_default")
        return result

    def _forecast(
        self, artist_id: str, metric: ForecastMetric, cutoff: date, start: date, end: date
    ) -> Computation:
        selection_cutoff = self.bundle.selection_cutoff
        selection_valid = (
            self.bundle.status == "available"
            and self.bundle.selected(metric, HORIZONS[0]) is not None
            and selection_cutoff is not None
            and cutoff >= selection_cutoff
        )
        preferred: dict[int, ModelId] = {
            horizon: self.bundle.selected(metric, horizon)["selected_model"]
            if selection_valid
            else A_PRIORI_DEFAULT
            for horizon in HORIZONS
        }
        reason = None
        if cutoff < start:
            reason = "as_of_before_first_observation"
        elif cutoff > end:
            reason = "as_of_after_latest_observation"
        if reason is not None:
            return Computation(
                artist_id, metric, cutoff, np.array([]), reason, selection_valid, preferred,
                {}, dict.fromkeys(HORIZONS), None, None, None, False,
            )  # fmt: skip
        values = aligned_values(self.analysis.rows[(artist_id,)], metric, start, cutoff)
        entry = self.bundle.snapshot_entry(metric, artist_id, cutoff) if self.use_snapshot else None
        if entry is not None:
            paths = decode_paths(entry.paths)
            chosen = choose(paths, preferred)
            if chosen is not None:
                with self._counter_lock:
                    self._snapshot_hits += 1
                return Computation(
                    artist_id, metric, cutoff, values, None, selection_valid, preferred, paths,
                    chosen, entry.global_cutoff, entry.scale, entry.ets_configuration,
                    entry.ets_convergence_warning,
                )  # fmt: skip
        with self._counter_lock:
            self._live_computations += 1
        with self.telemetry.time("forecast_inference"):
            design, level = self._design(artist_id, metric, values, cutoff)
            models = None if design is None else self.bundle.global_models(metric, cutoff)
            features = np.zeros((len(STEPS), 1), dtype=np.float32) if design is None else design
            paths, ets = candidate_paths(values, features, level, models, set(preferred.values()))
            if design is None:
                for model in (*GLOBAL_MODELS, "ensemble_ets_xgboost"):
                    if isinstance(paths.get(model), ModelFailure):
                        paths[model] = ModelFailure("insufficient_history_for_features")
            used: dict[int, ModelId | None] = {}
            for horizon in HORIZONS:
                used[horizon] = None
                for model in fallback_chain(preferred[horizon]):
                    if model not in paths:
                        extra, extra_ets = candidate_paths(values, features, level, None, [model])
                        paths.update(extra)
                        ets = ets or extra_ets
                    if not isinstance(paths[model], ModelFailure):
                        used[horizon] = model
                        break
        global_cutoff = None if models is None else models.training_cutoff
        scale = residual_scale(float(series_features(values)[SCALE_FEATURE][-1]))
        return Computation(
            artist_id,
            metric,
            cutoff,
            values,
            None,
            selection_valid,
            preferred,
            paths,
            used,
            global_cutoff,
            scale,
            None if ets is None else ets.configuration,
            False if ets is None else ets.convergence_warning,
        )

    def interval(
        self, computation: Computation, model: ModelId, horizon: int, level: int
    ) -> tuple[np.ndarray | None, float | None, int | None, str | None]:
        """Scaled step quantiles, end-block quantile, minimum calibration count, or a reason."""
        if not computation.selection_valid:
            return None, None, None, "calibration_evidence_postdates_as_of"
        if computation.scale is None:
            return None, None, None, "artist_volatility_scale_unavailable"
        table = self.bundle.calibration.get(computation.metric, {}).get(model)
        if table is None:
            return None, None, None, "model_not_calibrated"
        rows = table["steps"][:horizon]
        quantiles = [row[f"q{level}"] for row in rows]
        if any(value is None for value in quantiles):
            return None, None, None, "insufficient_calibration_samples"
        block = table["end_block"][str(horizon)][f"q{level}"]
        return (
            np.array(quantiles) * computation.scale,
            None if block is None else block * computation.scale,
            min(row["samples"] for row in rows),
            None,
        )

    def cache_summary(self) -> dict[str, CacheSummary]:
        info = self._compute.cache_info()
        total = info.hits + info.misses
        snapshot = self.bundle.snapshot if self.use_snapshot else None
        entries = 0 if snapshot is None else sum(len(items) for items in snapshot.artists.values())
        computed = self._snapshot_hits + self._live_computations
        return {
            "forecast": CacheSummary(
                hits=info.hits,
                misses=info.misses,
                hit_rate=info.hits / total if total else None,
                entries=info.currsize,
                capacity=info.maxsize,
            ),
            "forecast_snapshot": CacheSummary(
                hits=self._snapshot_hits,
                misses=self._live_computations,
                hit_rate=self._snapshot_hits / computed if computed else None,
                entries=entries,
                capacity=entries,
            ),
        }


def fallback_chain(preferred: ModelId) -> list[ModelId]:
    return [preferred, *(model for model in FALLBACK_CHAIN if model != preferred)]


def choose(
    paths: dict[ModelId, CandidatePath], preferred: dict[int, ModelId]
) -> dict[int, ModelId | None] | None:
    """The live fallback decision replayed over stored paths, or None if a path is missing."""
    used: dict[int, ModelId | None] = {}
    for horizon in HORIZONS:
        used[horizon] = None
        for model in fallback_chain(preferred[horizon]):
            if model not in paths:
                return None
            if not isinstance(paths[model], ModelFailure):
                used[horizon] = model
                break
    return used


def baseline_window(values: Values) -> Values:
    return values[-GROWTH_BLOCK_DAYS:]


def forecast_dates(cutoff: date, horizon: int) -> list[date]:
    return [cutoff + timedelta(days=step) for step in range(1, horizon + 1)]


def additive(metric: ForecastMetric) -> bool:
    return metric == "streams"


def metric_unit(metric: ForecastMetric) -> str:
    return METRICS[metric].unit


def bounds(path: Values, quantiles: np.ndarray | None) -> tuple[Values | None, Values | None]:
    if quantiles is None:
        return None, None
    return interval_bounds(path, quantiles)
