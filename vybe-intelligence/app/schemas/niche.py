from datetime import date, datetime
from typing import Literal

from pydantic import Field, computed_field

from app.schemas.artists import DatasetRecord
from app.schemas.real import RealCapability, RealIdentity

type NicheTier = Literal["ultra_niche", "micro_niche", "emerging", "visibility_unverified"]
PUBLIC_INTEREST_ANALYTICS = (
    "historical_activity",
    "momentum",
    "acceleration",
    "consistency",
    "anomaly_detection",
    "persistence",
    "volatility",
    "forecasting",
    "observed_growth",
)
MODEL_DEPENDENT_ANALYTICS = (
    "sustainability",
    "change_point_detection",
    "lifecycle",
    "viral_event_detection",
    "breakout",
    "similarity",
    "recommendations",
    "market_context",
)


class PlatformLink(DatasetRecord):
    url: str
    provider_id: str | None = None
    source: str
    verification: Literal["musicbrainz_artist_relationship"] = "musicbrainz_artist_relationship"
    verified_at: datetime


class VerifiedRelease(DatasetRecord):
    mbid: str
    title: str
    date: str | None = None
    recording_mbid: str | None = None
    release_mbid: str | None = None
    music_verified: bool = False
    source: str


class CommunityVisibility(DatasetRecord):
    source: Literal["ListenBrainz"] = "ListenBrainz"
    measured_at: datetime | None = None
    total_listens: int | None = None
    unique_listeners: int | None = None
    tier: NicheTier
    methodology: Literal["listenbrainz-cumulative-v1"] = "listenbrainz-cumulative-v1"


class ObservedGrowth(DatasetRecord):
    metric: Literal["public_interest_views"] = "public_interest_views"
    recent_median_daily_views: float
    previous_median_daily_views: float
    gain_daily_views: float
    momentum_pct: float
    acceleration_pct_of_median_per_day: float
    consistency: float
    anomalies: int
    as_of: date


class NicheArtist(DatasetRecord):
    artist: RealIdentity
    area: str | None = None
    region: str
    genres: list[str] = Field(default_factory=list)
    genre_sources: dict[str, list[str]] = Field(default_factory=dict)
    releases: list[VerifiedRelease] = Field(min_length=1)
    platforms: dict[str, PlatformLink | None]
    platform_coverage: Literal["complete", "partial"]
    visibility: CommunityVisibility
    observed_days: int = 0
    forecast_horizons: list[int] = Field(default_factory=list)
    analytics: list[str] = Field(default_factory=list)
    observed_growth: ObservedGrowth | None = None
    acquisition_source: str
    # False once the provider records the artist as deceased or disbanded.
    active: bool = True
    updated_at: datetime

    @computed_field
    @property
    def capabilities(self) -> dict[str, RealCapability]:
        supported = {
            name: RealCapability(
                status="available" if name in self.analytics else "unavailable",
                reason=None if name in self.analytics else "insufficient_public_interest_evidence",
            )
            for name in PUBLIC_INTEREST_ANALYTICS
        }
        return supported | {
            name: RealCapability(
                status="unavailable", reason="method_unvalidated_for_available_metric"
            )
            for name in MODEL_DEPENDENT_ANALYTICS
        }


class NichePage(DatasetRecord):
    items: list[NicheArtist]
    total: int
    catalog_total: int
    next_offset: int | None = None
    countries: list[str]
    regions: list[str]
    genres: list[str]
