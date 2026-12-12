from typing import Literal

from pydantic import FiniteFloat

from app.schemas.artists import DatasetRecord
from app.schemas.breakout import Fraction


class LatencySummary(DatasetRecord):
    count: int
    mean_ms: FiniteFloat | None
    max_ms: FiniteFloat | None


class CacheSummary(DatasetRecord):
    hits: int
    misses: int
    hit_rate: Fraction | None
    entries: int
    capacity: int


class TelemetrySummary(DatasetRecord):
    uptime_seconds: FiniteFloat
    request_count: int
    error_count: int
    error_rate: Fraction | None
    http_latency: LatencySummary
    requests_by_route: dict[str, int]
    operations: dict[str, LatencySummary]
    caches: dict[str, CacheSummary]
    lifecycle_outcomes: dict[str, int]
    dataset_status: Literal["validated_public_snapshot", "not_configured"]
    dataset_load_ms: FiniteFloat | None
    feature_version: str
    scoring_version: str
    forecasting_version: str
    forecast_outcomes: dict[str, int]
    forecast_artifact_status: Literal["available", "missing", "incompatible", "not_configured"]
    forecast_artifact_load_ms: FiniteFloat | None
    active_forecast_models: list[str]
