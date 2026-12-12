import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from time import perf_counter
from typing import Literal

from app.intelligence.breakout.config import DEFAULT_SCORING
from app.intelligence.features.definitions import FEATURE_VERSION
from app.intelligence.forecasting.config import FORECASTING_VERSION
from app.schemas.telemetry import CacheSummary, LatencySummary, TelemetrySummary

logger = logging.getLogger(__name__)
type Operation = Literal[
    "trend_dna_uncached",
    "breakout_uncached",
    "ranking",
    "history",
    "sensitivity",
    "lifecycle",
    "lifecycle_history",
    "lifecycle_change_points",
    "lifecycle_segmentation",
    "lifecycle_aggregation",
    "forecast",
    "forecast_inference",
    "forecast_ranking",
    "similarity_pair",
    "similarity_matching",
    "similarity_map",
    "market_cohort",
    "market_lifecycle_context",
    "market_opportunities",
    "market_trends",
    "recommendations_uncached",
    "unified_artist_uncached",
    "unified_catalog",
]
type LifecycleOutcome = Literal["classified", "unavailable", "error"]
type ForecastOutcome = Literal[
    "selected_model", "a_priori_default", "fallback", "unavailable", "error"
]
type ArtifactStatus = Literal["available", "missing", "incompatible", "not_configured"]


@dataclass
class RunningLatency:
    count: int = 0
    total_ms: float = 0
    max_ms: float = 0

    def update(self, milliseconds: float) -> None:
        self.count += 1
        self.total_ms += milliseconds
        self.max_ms = max(self.max_ms, milliseconds)

    def snapshot(self) -> LatencySummary:
        return LatencySummary(
            count=self.count,
            mean_ms=self.total_ms / self.count if self.count else None,
            max_ms=self.max_ms if self.count else None,
        )


class Telemetry:
    """Per-app aggregates. Callers supply fixed operation and route labels."""

    def __init__(self, *, enabled: bool, dataset_load_ms: float | None) -> None:
        self.enabled = enabled
        self.dataset_load_ms = dataset_load_ms
        self.started = perf_counter()
        self.lock = Lock()
        self.http = RunningLatency()
        self.errors = 0
        self.routes: dict[str, int] = {}
        self.operations: dict[Operation, RunningLatency] = {}
        self.lifecycle_outcomes: dict[LifecycleOutcome, int] = {
            "classified": 0,
            "unavailable": 0,
            "error": 0,
        }
        self.forecast_outcomes: dict[ForecastOutcome, int] = dict.fromkeys(
            ("selected_model", "a_priori_default", "fallback", "unavailable", "error"), 0
        )
        self.forecast_artifact_status: ArtifactStatus = "not_configured"
        self.forecast_artifact_load_ms: float | None = None
        self.active_forecast_models: list[str] = []

    def register_forecasting(
        self, status: ArtifactStatus, load_ms: float, active_models: list[str]
    ) -> None:
        with self.lock:
            self.forecast_artifact_status = status
            self.forecast_artifact_load_ms = load_ms
            self.active_forecast_models = list(active_models)

    def count_forecast(self, outcome: ForecastOutcome) -> None:
        if self.enabled:
            with self.lock:
                self.forecast_outcomes[outcome] += 1

    def count_lifecycle(self, outcome: LifecycleOutcome) -> None:
        if self.enabled:
            with self.lock:
                self.lifecycle_outcomes[outcome] += 1

    @contextmanager
    def time(self, name: Operation) -> Iterator[None]:
        if not self.enabled:
            yield
            return
        start = perf_counter()
        try:
            yield
        finally:
            milliseconds = (perf_counter() - start) * 1000
            with self.lock:
                self.operations.setdefault(name, RunningLatency()).update(milliseconds)

    def record_request(self, route: str, status: int, elapsed_ms: float) -> None:
        with self.lock:
            self.http.update(elapsed_ms)
            self.routes[route] = self.routes.get(route, 0) + 1
            if status >= 400:
                self.errors += 1
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "route": route,
                    "status": status,
                    "duration_ms": round(elapsed_ms, 3),
                }
            )
        )

    def summary(self, caches: dict[str, CacheSummary]) -> TelemetrySummary:
        with self.lock:
            return TelemetrySummary(
                uptime_seconds=perf_counter() - self.started,
                request_count=self.http.count,
                error_count=self.errors,
                error_rate=self.errors / self.http.count if self.http.count else None,
                http_latency=self.http.snapshot(),
                requests_by_route=dict(self.routes),
                operations={name: data.snapshot() for name, data in self.operations.items()},
                caches=caches,
                lifecycle_outcomes=dict(self.lifecycle_outcomes),
                dataset_load_ms=self.dataset_load_ms,
                dataset_status="validated_public_snapshot"
                if self.dataset_load_ms is not None
                else "not_configured",
                feature_version=FEATURE_VERSION,
                scoring_version=DEFAULT_SCORING.version,
                forecasting_version=FORECASTING_VERSION,
                forecast_outcomes=dict(self.forecast_outcomes),
                forecast_artifact_status=self.forecast_artifact_status,
                forecast_artifact_load_ms=self.forecast_artifact_load_ms,
                active_forecast_models=list(self.active_forecast_models),
            )
