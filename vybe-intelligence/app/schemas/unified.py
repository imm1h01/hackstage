from datetime import date
from typing import Literal

from pydantic import Field, FiniteFloat

from app.schemas.artists import Artist, ArtistId, DatasetRecord, DatasetSummary, Provenance
from app.schemas.breakout import BreakoutProfile, Fraction, RankingEntry
from app.schemas.features import AnalysisWindow, ArtistAnomalies, ArtistSignals, TrendDNA
from app.schemas.forecasting import (
    ArtistForecast,
    ForecastHorizon,
    ForecastMetricName,
    IntervalLevel,
)
from app.schemas.lifecycle import LifecycleProfile, LifecycleState
from app.schemas.market import CatalogCohort
from app.schemas.recommendations import ArtistRecommendations
from app.schemas.similarity import SimilarArtists, SimilarityMode

type ArtistSection = Literal[
    "activity",
    "trend_dna",
    "breakout",
    "lifecycle",
    "signals",
    "anomalies",
    "forecast",
    "similarity",
    "market",
    "recommendations",
]
type CatalogSection = Literal["breakout", "market", "lifecycle"]
type SectionStatus = Literal[
    "available", "unavailable", "not_requested", "insufficient_data", "error"
]


class AnalyticalSection[T](DatasetRecord):
    status: SectionStatus = "not_requested"
    reason: str | None = None
    data: T | None = None


class ActivitySummary(DatasetRecord):
    start_date: date
    end_date: date
    expected_observations: int
    observed_observations: int
    coverage: Fraction
    observed_streams: FiniteFloat | None
    average_daily_observed_streams: FiniteFloat | None
    latest_observed_date: date | None
    latest_observed_streams: FiniteFloat | None


class IntelligenceSections(DatasetRecord):
    activity: AnalyticalSection[ActivitySummary] = Field(
        default_factory=AnalyticalSection[ActivitySummary]
    )
    trend_dna: AnalyticalSection[TrendDNA] = Field(default_factory=AnalyticalSection[TrendDNA])
    breakout: AnalyticalSection[BreakoutProfile] = Field(
        default_factory=AnalyticalSection[BreakoutProfile]
    )
    lifecycle: AnalyticalSection[LifecycleProfile] = Field(
        default_factory=AnalyticalSection[LifecycleProfile]
    )
    signals: AnalyticalSection[ArtistSignals] = Field(
        default_factory=AnalyticalSection[ArtistSignals]
    )
    anomalies: AnalyticalSection[ArtistAnomalies] = Field(
        default_factory=AnalyticalSection[ArtistAnomalies]
    )
    forecast: AnalyticalSection[ArtistForecast] = Field(
        default_factory=AnalyticalSection[ArtistForecast]
    )
    similarity: AnalyticalSection[SimilarArtists] = Field(
        default_factory=AnalyticalSection[SimilarArtists]
    )
    market: AnalyticalSection[CatalogCohort] = Field(
        default_factory=AnalyticalSection[CatalogCohort]
    )
    recommendations: AnalyticalSection[ArtistRecommendations] = Field(
        default_factory=AnalyticalSection[ArtistRecommendations]
    )


class IntelligenceContext(DatasetRecord):
    intelligence_version: str
    provenance: Provenance
    dataset_id: str
    dataset_revision: str
    data_source: Literal["synthetic"]
    as_of: date
    window_days: AnalysisWindow


class ArtistIntelligence(IntelligenceContext):
    artist: Artist
    artist_id: ArtistId
    artist_name: str
    forecast_horizon_days: ForecastHorizon
    interval_level: IntervalLevel
    availability: Literal["available", "partial", "insufficient_data", "unavailable"]
    requested_sections: list[ArtistSection]
    sections: IntelligenceSections
    warnings: list[str]
    limitations: list[str]


class CatalogActivity(DatasetRecord):
    observed_artist_days: int
    expected_artist_days: int
    observation_coverage: Fraction
    observed_streams: FiniteFloat | None
    observed_day_count: int
    average_daily_observed_streams: FiniteFloat | None
    comparable_artist_count: int
    previous_daily_streams: FiniteFloat | None
    recent_daily_streams: FiniteFloat | None
    comparable_growth_pct: FiniteFloat | None


class CatalogOverview(IntelligenceContext):
    dataset: DatasetSummary
    genre_artist_counts: dict[str, int]
    country_artist_counts: dict[str, int]
    activity: CatalogActivity
    breakout: AnalyticalSection[list[RankingEntry]]
    market: AnalyticalSection[list[CatalogCohort]]
    lifecycle: AnalyticalSection[dict[LifecycleState, int]]
    unavailable_metrics: dict[str, str]
    limitations: list[str]


class ModuleCapability(DatasetRecord):
    version: str | None
    status: Literal["available", "unavailable", "degraded", "disabled"]
    experimental: bool = False


class SystemCapabilities(DatasetRecord):
    backend_available: Literal[True] = True
    dataset_available: bool
    data_source: Literal["synthetic"] | None
    dataset_id: str | None
    dataset_revision: str | None
    forecast_artifacts: Literal["available", "missing", "incompatible", "not_configured"]
    forecast_snapshot_available: bool
    modules: dict[str, ModuleCapability]
    analysis_windows: list[AnalysisWindow]
    forecast_horizons: list[ForecastHorizon]
    forecast_metrics: list[ForecastMetricName]
    interval_levels: list[IntervalLevel]
    similarity_modes: list[SimilarityMode]
    default_artist_sections: list[ArtistSection]
    artist_sections: list[ArtistSection]
    catalog_sections: list[CatalogSection]
    unavailable_metrics: dict[str, str]
