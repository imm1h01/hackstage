from datetime import date, datetime
from typing import Literal

from pydantic import Field, FiniteFloat

from app.schemas.artists import DatasetRecord
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ForecastHorizon
from vybe_collector.contract import DiscoveredArtistId, Metric

type RealForecastMetric = Literal["streams", "listeners"]
type RealAvailability = Literal["available", "unavailable"]
type SearchProviderStatus = Literal[
    "available", "not_requested", "rate_limited", "busy", "unavailable"
]


class RealIdentity(DatasetRecord):
    artist_id: DiscoveredArtistId
    name: str
    provider_ids: dict[str, str]
    aliases: list[str]
    genre: str | None
    country: str | None
    identity_source: Literal["collector", "wikidata", "musicbrainz"]
    match_status: Literal["verified_identity", "candidate"]
    artist_type: str | None = None
    disambiguation: str | None = None
    wikipedia_title: str | None = None


class RealMetricAccess(DatasetRecord):
    source_id: str | None
    provider: str | None
    timezone: str | None
    channel: str | None
    scope: str | None
    retain_until: date | None
    descriptive: bool
    forecasting: bool
    model_training: bool
    handoff: bool
    definition: str
    observed_days: int | None
    missing_days: int | None


class RealCapability(DatasetRecord):
    status: RealAvailability
    reason: str | None


class RealProfile(DatasetRecord):
    artist: RealIdentity
    dataset_id: str | None
    revision: str | None
    historical_data_available: bool
    capabilities: dict[str, RealCapability]
    metrics: dict[Metric, RealMetricAccess]


class RealArtistPage(DatasetRecord):
    items: list[RealProfile]
    total: int
    limit: int
    offset: int


class RealSearch(DatasetRecord):
    query: str
    provider: Literal["wikidata"] = "wikidata"
    provider_status: SearchProviderStatus
    providers: dict[str, SearchProviderStatus] = Field(default_factory=dict)
    next_offset: int | None = None
    ambiguous: bool
    items: list[RealProfile]


class ListeningItem(DatasetRecord):
    mbid: str
    name: str
    listens: int


class ArtistListening(DatasetRecord):
    source: Literal["ListenBrainz"] = "ListenBrainz"
    artist_mbid: str | None = None
    retrieved_at: datetime | None = None
    availability: RealCapability
    total_listens: int | None = None
    unique_listeners: int | None = None
    top_tracks: list[ListeningItem] | None = None
    top_release_groups: list[ListeningItem] | None = None


class RealObservation(DatasetRecord):
    date: date
    streams: int | None
    listeners: int | None
    saves: int | None


class RealHistory(DatasetRecord):
    source: Literal["real_observed"] = "real_observed"
    artist_id: DiscoveredArtistId
    dataset_id: str | None
    as_of: date | None
    availability: RealCapability
    metrics: dict[Metric, RealMetricAccess]
    items: list[RealObservation]
    total: int
    limit: int
    offset: int


class RealTrend(DatasetRecord):
    source: Literal["derived"] = "derived"
    as_of: date
    window_days: AnalysisWindow
    observed_stream_days: int
    momentum_pct: FiniteFloat | None
    acceleration_pct_of_median_per_day: FiniteFloat | None
    consistency: FiniteFloat | None
    anomaly_eligible_days: int
    anomalies: list["RealAnomaly"]
    limitations: list[str]


class RealAnomaly(DatasetRecord):
    date: date
    observed_streams: FiniteFloat
    expected_streams: FiniteFloat
    robust_z: FiniteFloat


class RealIntelligence(DatasetRecord):
    profile: RealProfile
    as_of: date | None
    window_days: AnalysisWindow
    trend: RealTrend | None


class RealForecastPoint(DatasetRecord):
    date: date
    value: FiniteFloat
    lower_bound: None = None
    upper_bound: None = None


class RealForecast(DatasetRecord):
    source: Literal["forecast"] = "forecast"
    artist_id: DiscoveredArtistId
    dataset_id: str | None
    as_of: date | None
    metric: RealForecastMetric
    horizon_days: ForecastHorizon
    availability: RealCapability
    model: str | None
    ets_configuration: str | None
    fallback_used: bool
    fallback_reason: str | None
    points: list[RealForecastPoint]
    prediction_interval_reason: Literal["no_real_data_calibration"] = "no_real_data_calibration"


class RealDatasetStatus(DatasetRecord):
    status: Literal["available", "not_configured", "rejected"]
    dataset_id: str | None
    revision: str | None
    collected_at: datetime | None
    period_start: date | None
    period_end: date | None
    imported_artists: int
    metadata_only_artists: int
    exposed_artist_days: int
    history_metrics: list[Metric]
    forecast_metrics: list[RealForecastMetric]
    forecastable_artists: int
    limitations: list[str]


class RealCoverage(DatasetRecord):
    dataset: RealDatasetStatus
    artists: RealArtistPage
