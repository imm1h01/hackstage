from threading import BoundedSemaphore
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import StringConstraints

from app.api.intelligence.artists import Offset
from app.api.intelligence.features import AsOf, WindowDays
from app.api.intelligence.forecasting import Horizon
from app.api.intelligence.real_market import create_real_market_router
from app.data.listenbrainz import ListenBrainz
from app.data.popular_charts import PopularCharts
from app.intelligence.forecasting.statistical import ETS_MINIMUM_DAYS
from app.intelligence.public_interest import PublicInterestService
from app.intelligence.real import IdentityUnavailable, RealCatalog, capability, wikidata_metadata
from app.intelligence.real_market import RealMarket
from app.schemas.artists import ErrorResponse
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ForecastHorizon
from app.schemas.niche import NicheArtist, NichePage, NicheTier
from app.schemas.public_interest import (
    PublicInterestCoverage,
    PublicInterestForecast,
    PublicInterestHistory,
    PublicInterestIntelligence,
)
from app.schemas.real import (
    ArtistListening,
    RealArtistPage,
    RealCoverage,
    RealDatasetStatus,
    RealForecast,
    RealForecastMetric,
    RealHistory,
    RealIdentity,
    RealIntelligence,
    RealProfile,
    RealSearch,
)
from app.schemas.real_market import NicheCatalogSummary, NicheCatalogSummaryArtist
from vybe_collector.contract import DiscoveredArtistId
from vybe_collector.export import RealDataset

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
SearchLimit = Annotated[int, Query(ge=1, le=20)]
SearchOffset = Annotated[int, Query(ge=0, le=20_000)]
PageLimit = Annotated[int, Query(ge=1, le=50)]
HistoryLimit = Annotated[int, Query(ge=1, le=180)]
FilterText = Annotated[str, Query(max_length=100)]
# Repeat `genre` to match artists with any of the listed catalog genres.
GenreFilter = Annotated[
    list[Annotated[str, StringConstraints(max_length=100)]] | None, Query(max_length=200)
]
# "eligible" serves only the artists VYBE evaluates (vybe-eligibility-1); "all" adds the others.
Eligibility = Literal["eligible", "all"]
NOT_FOUND = {404: {"description": "Real artist identity not found", "model": ErrorResponse}}
BUSY = {503: {"description": "Local forecast workers are busy", "model": ErrorResponse}}


def create_real_router(
    catalog: RealCatalog, interest: PublicInterestService, listening: ListenBrainz
) -> APIRouter:
    router = APIRouter(prefix="/real", tags=["Real Artist Intelligence"])
    router.include_router(
        create_real_market_router(RealMarket(PopularCharts(listening.user_agent), catalog.niche))
    )
    workers = BoundedSemaphore(2)

    def resolve(artist_id: str) -> tuple[RealIdentity, RealDataset | None]:
        dataset = catalog.active()
        try:
            identity = catalog.find(artist_id, dataset)
        except IdentityUnavailable as error:
            raise HTTPException(
                503, "Artist identity provider unavailable. Retry shortly."
            ) from error
        if identity is None:
            raise HTTPException(404, "Real artist identity not found")
        return identity, dataset

    @router.get("/artists/search")
    def search(
        q: SearchText, limit: SearchLimit = 5, live: bool = True, offset: SearchOffset = 0
    ) -> RealSearch:
        return catalog.search(q, limit, live, offset)

    @router.get("/artists")
    def artists(
        q: SearchText | None = None, limit: PageLimit = 10, offset: Offset = 0
    ) -> RealArtistPage:
        return catalog.page(q, limit, offset)

    @router.get("/niche/artists")
    def niche_artists(
        q: FilterText = "",
        region: FilterText = "",
        country: FilterText = "",
        genre: GenreFilter = None,
        tier: NicheTier | Literal[""] = "",
        platform: Literal[
            "", "spotify", "instagram", "youtube", "bandcamp", "soundcloud", "website"
        ] = "",
        history: bool = False,
        forecast: bool = False,
        breakout: bool = False,
        sort: Literal["", "observed_growth"] = "",
        eligibility: Eligibility = "eligible",
        limit: PageLimit = 24,
        offset: Offset = 0,
    ) -> NichePage:
        if not catalog.niche:
            return NichePage(
                items=[], total=0, catalog_total=0, countries=[], regions=[], genres=[]
            )
        return catalog.niche.page(
            q=q.strip(),
            region=region,
            country=country,
            genre=[value for value in genre or [] if value],
            tier=tier,
            platform=platform,
            history=history,
            forecast=forecast,
            breakout=breakout,
            sort=sort,
            eligibility=eligibility,
            limit=limit,
            offset=offset,
        )

    @router.get("/niche/artists/{artist_id}", responses=NOT_FOUND)
    def niche_artist(artist_id: DiscoveredArtistId) -> NicheArtist:
        if catalog.niche and (record := catalog.niche.find(artist_id)):
            return record
        raise HTTPException(404, "Underground catalog artist not found")

    @router.get("/niche/catalog-summary")
    def niche_catalog_summary(eligibility: Eligibility = "eligible") -> NicheCatalogSummary:
        rows = catalog.niche.records(eligibility=eligibility) if catalog.niche else []
        return NicheCatalogSummary(
            items=[
                NicheCatalogSummaryArtist(
                    id=row.artist.artist_id,
                    name=row.artist.name,
                    genre=row.artist.genre or (row.genres[0] if row.genres else None),
                    genres=row.genres,
                    country=row.artist.country,
                    dataMode="real_public_interest" if row.observed_days else "real_metadata",
                    verifiedReleases=sum(release.music_verified for release in row.releases),
                    listeners=row.visibility.unique_listeners,
                    pageviewGrowth=row.observed_growth.gain_daily_views
                    if row.observed_growth
                    else None,
                    eligibility=row.eligibility.status if row.eligibility else None,
                    followers=row.local_visibility.followers if row.local_visibility else None,
                    localNiche=row.local_visibility.niche_score if row.local_visibility else None,
                    localReferenceFallback=(
                        row.local_visibility.reference_fallback if row.local_visibility else None
                    ),
                    streamingGenres=row.streaming.genres if row.streaming else [],
                    latestRelease=row.streaming.latest_release if row.streaming else None,
                )
                for row in rows
            ]
        )

    @router.get("/artists/{artist_id}", responses=NOT_FOUND)
    def artist(artist_id: DiscoveredArtistId) -> RealProfile:
        identity, dataset = resolve(artist_id)
        profile = catalog.profile(identity, dataset)
        if (
            identity.wikipedia_title
            and profile.capabilities["public_interest_views"].status != "available"
        ):
            view = interest.visible(identity, None)
            profile.capabilities["public_interest_views"] = capability(view.reason)
            profile.capabilities["public_interest_forecasting"] = capability(
                view.reason
                or (
                    None
                    if view.provenance.observed_days >= ETS_MINIMUM_DAYS
                    else "insufficient_public_interest_history"
                )
            )
        return profile

    @router.get("/artists/{artist_id}/listening", responses=NOT_FOUND)
    def artist_listening(artist_id: DiscoveredArtistId) -> ArtistListening:
        identity, _ = resolve(artist_id)
        if not identity.provider_ids.get("musicbrainz") and (
            qid := identity.provider_ids.get("wikidata")
        ):
            _, entities = catalog.provider.details([qid])
            if entity := entities.get(qid):
                identity = wikidata_metadata(identity, entity)
        return listening.artist(identity.provider_ids.get("musicbrainz"))

    @router.get("/artists/{artist_id}/history", responses=NOT_FOUND)
    def artist_history(
        artist_id: DiscoveredArtistId,
        as_of: AsOf = None,
        limit: HistoryLimit = 30,
        offset: Offset = 0,
    ) -> RealHistory:
        return catalog.history(*resolve(artist_id), as_of, limit, offset)

    @router.get("/artists/{artist_id}/intelligence", responses=NOT_FOUND)
    def artist_intelligence(
        artist_id: DiscoveredArtistId,
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
    ) -> RealIntelligence:
        return catalog.intelligence(*resolve(artist_id), as_of, window_days)

    @router.get("/artists/{artist_id}/forecast", responses={**NOT_FOUND, **BUSY})
    def artist_forecast(
        artist_id: DiscoveredArtistId,
        metric: RealForecastMetric = "streams",
        as_of: AsOf = None,
        horizon_days: Horizon = ForecastHorizon.DAYS_14,
    ) -> RealForecast:
        identity, dataset = resolve(artist_id)
        if not workers.acquire(blocking=False):
            raise HTTPException(
                503, "Local forecast workers are busy", headers={"Retry-After": "2"}
            )
        try:
            return catalog.forecast(identity, dataset, as_of, metric, horizon_days)
        finally:
            workers.release()

    @router.get("/public-interest/coverage")
    def public_interest_coverage() -> PublicInterestCoverage:
        return interest.coverage()

    @router.get("/artists/{artist_id}/public-interest", responses=NOT_FOUND)
    def public_interest_history(
        artist_id: DiscoveredArtistId,
        as_of: AsOf = None,
        limit: HistoryLimit = 30,
        offset: Offset = 0,
    ) -> PublicInterestHistory:
        return interest.history(resolve(artist_id)[0], as_of, limit, offset)

    @router.get("/artists/{artist_id}/public-interest/intelligence", responses=NOT_FOUND)
    def public_interest_intelligence(
        artist_id: DiscoveredArtistId,
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
    ) -> PublicInterestIntelligence:
        return interest.intelligence(resolve(artist_id)[0], as_of, window_days)

    @router.get("/artists/{artist_id}/public-interest/forecast", responses={**NOT_FOUND, **BUSY})
    def public_interest_forecast(
        artist_id: DiscoveredArtistId,
        as_of: AsOf = None,
        horizon_days: Horizon = ForecastHorizon.DAYS_14,
    ) -> PublicInterestForecast:
        identity = resolve(artist_id)[0]
        if not workers.acquire(blocking=False):
            raise HTTPException(
                503, "Local forecast workers are busy", headers={"Retry-After": "2"}
            )
        try:
            return interest.forecast(identity, as_of, horizon_days)
        finally:
            workers.release()

    @router.get("/dataset/coverage")
    def coverage(limit: PageLimit = 10, offset: Offset = 0) -> RealCoverage:
        dataset = catalog.active()
        artists = list(catalog.imported.values()) if dataset is not None else []
        page = RealArtistPage(
            items=[catalog.profile(artist, dataset) for artist in artists[offset : offset + limit]],
            total=len(artists),
            limit=limit,
            offset=offset,
        )
        return RealCoverage(dataset=catalog.status(), artists=page)

    @router.get("/system/capabilities")
    def capabilities() -> RealDatasetStatus:
        return catalog.status()

    return router
