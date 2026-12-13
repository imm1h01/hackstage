from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.artists import DatasetRecord
from app.schemas.niche import CommunityVisibility, ObservedGrowth
from app.schemas.real import RealAvailability, RealIdentity
from vybe_collector.contract import DiscoveredArtistId


class PopularArtist(DatasetRecord):
    name: str
    rank: int
    listen_count: int
    url: str | None = None
    country: str | None = None
    area: str | None = None
    genres: list[str] = Field(default_factory=list)


class PopularGenre(DatasetRecord):
    name: str
    artist_count: int
    listen_count: int


class MarketBenchmark(DatasetRecord):
    status: RealAvailability
    reason: str | None = None
    market: str | None = None
    requested_region: str | None = None
    source: Literal["ListenBrainz"] = "ListenBrainz"
    source_url: str
    metadata_source: Literal["MusicBrainz"] = "MusicBrainz"
    observed_at: datetime | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None
    benchmark_scope: Literal["global", "region", "country"] = "global"
    benchmark_country: str | None = None
    benchmark_region: str | None = None
    benchmark_size: int = 0
    tagged_artist_count: int = 0
    tagged_listen_count: int = 0
    geography: Literal["artist_origin"] = "artist_origin"
    listening_scope: Literal["global_listenbrainz_community"] = "global_listenbrainz_community"


class RealMarketTrends(MarketBenchmark):
    artists: list[PopularArtist] = Field(default_factory=list)
    genres: list[PopularGenre] = Field(default_factory=list)


class NicheMarketFit(DatasetRecord):
    artist: RealIdentity
    genres: list[str]
    matched_genres: list[str]
    score: float | None = Field(ge=0, le=100)
    reason: str | None = None
    matching_artist_count: int
    matching_listen_count: int
    visibility: CommunityVisibility
    observed_growth: ObservedGrowth | None = None
    platform_count: int
    release_count: int


class RealMarketOpportunities(MarketBenchmark):
    methodology: Literal["genre-listen-share-v1"] = "genre-listen-share-v1"
    total: int
    evaluated_count: int
    matched_count: int
    next_offset: int | None = None
    items: list[NicheMarketFit]


class RealNicheMarketFit(MarketBenchmark):
    methodology: Literal["genre-listen-share-v1"] = "genre-listen-share-v1"
    item: NicheMarketFit


class NicheCatalogSummaryArtist(DatasetRecord):
    id: DiscoveredArtistId
    name: str
    genre: str | None
    genres: list[str] = Field(default_factory=list)
    country: str | None
    source: Literal["real"] = "real"
    dataMode: Literal["real_public_interest", "real_metadata"]
    verifiedReleases: int
    listeners: int | None
    pageviewGrowth: float | None
    # vybe-eligibility-1 status and the vybe-local-niche-1 inputs from the catalog status script.
    eligibility: Literal["eligible", "excluded", "unverified"] | None = None
    followers: int | None = None
    localNiche: float | None = None
    localReferenceFallback: bool | None = None
    streamingGenres: list[str] = Field(default_factory=list)
    latestRelease: date | None = None


class NicheCatalogSummary(DatasetRecord):
    items: list[NicheCatalogSummaryArtist]
