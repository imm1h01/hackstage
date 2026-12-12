from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.artists import DatasetRecord
from app.schemas.real import RealCapability, RealForecastPoint, RealIdentity

type InterestMetric = Literal["public_interest_views"]


class PublicInterestProvenance(DatasetRecord):
    source: str = "Wikimedia Analytics API"
    license: str
    project: str
    access: str
    agent: str
    article_title: str | None
    collected_at: datetime
    period_start: date
    period_end: date
    revision: str
    observed_days: int
    expected_days: int


class PublicInterestBase(DatasetRecord):
    metric: InterestMetric = "public_interest_views"
    artist: RealIdentity
    provenance: PublicInterestProvenance | None
    availability: RealCapability
    limitations: list[str]


class PublicInterestObservation(DatasetRecord):
    date: date
    public_interest_views: int | None = Field(description="null means not reported")


class PublicInterestHistory(PublicInterestBase):
    source: Literal["observed_public_interest"] = "observed_public_interest"
    as_of: date | None
    items: list[PublicInterestObservation]
    total: int
    limit: int
    offset: int


class PublicInterestAnomaly(DatasetRecord):
    date: date
    observed_views: float
    expected_views: float
    robust_z: float


class PublicInterestIntelligence(PublicInterestBase):
    source: Literal["derived"] = "derived"
    as_of: date | None
    window_days: int
    observed_view_days: int
    momentum_pct: float | None
    acceleration_pct_of_median_per_day: float | None
    consistency: float | None
    positive_interval_fraction: float | None = None
    daily_log_change_volatility: float | None = None
    anomaly_eligible_days: int
    anomalies: list[PublicInterestAnomaly]
    capabilities: dict[str, RealCapability]


class PublicInterestForecast(PublicInterestBase):
    source: Literal["forecast"] = "forecast"
    as_of: date | None
    horizon_days: int
    model: str | None
    ets_configuration: str | None
    fallback_used: bool
    fallback_reason: str | None
    points: list[RealForecastPoint]
    prediction_interval_reason: str = "no_public_interest_calibration"


class PublicInterestCoverage(DatasetRecord):
    metric: InterestMetric = "public_interest_views"
    status: Literal["available", "not_available"]
    source: str | None
    license: str | None
    revision: str | None
    period_start: date | None
    period_end: date | None
    requested_artists: int
    artists_with_observations: int
    observed_artist_days: int
    expected_artist_days: int
    limitations: list[str]
