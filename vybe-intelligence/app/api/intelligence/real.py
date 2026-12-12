from threading import BoundedSemaphore
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import StringConstraints

from app.api.intelligence.artists import Offset
from app.api.intelligence.features import AsOf, WindowDays
from app.api.intelligence.forecasting import Horizon
from app.intelligence.public_interest import PublicInterestService
from app.intelligence.real import RealCatalog
from app.schemas.artists import ErrorResponse
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ForecastHorizon
from app.schemas.public_interest import (
    PublicInterestCoverage,
    PublicInterestForecast,
    PublicInterestHistory,
    PublicInterestIntelligence,
)
from app.schemas.real import (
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
from vybe_collector.contract import RealArtistId
from vybe_collector.export import RealDataset

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
SearchLimit = Annotated[int, Query(ge=1, le=20)]
PageLimit = Annotated[int, Query(ge=1, le=50)]
HistoryLimit = Annotated[int, Query(ge=1, le=180)]
NOT_FOUND = {404: {"description": "Real artist identity not found", "model": ErrorResponse}}
BUSY = {503: {"description": "Local forecast workers are busy", "model": ErrorResponse}}


def create_real_router(catalog: RealCatalog, interest: PublicInterestService) -> APIRouter:
    router = APIRouter(prefix="/real", tags=["Real Artist Intelligence"])
    workers = BoundedSemaphore(2)

    def resolve(artist_id: str) -> tuple[RealIdentity, RealDataset | None]:
        dataset = catalog.active()
        identity = catalog.find(artist_id, dataset)
        if identity is None:
            raise HTTPException(404, "Real artist identity not found")
        return identity, dataset

    @router.get("/artists/search")
    def search(q: SearchText, limit: SearchLimit = 5, live: bool = True) -> RealSearch:
        return catalog.search(q, limit, live)

    @router.get("/artists")
    def artists(
        q: SearchText | None = None, limit: PageLimit = 10, offset: Offset = 0
    ) -> RealArtistPage:
        return catalog.page(q, limit, offset)

    @router.get("/artists/{artist_id}", responses=NOT_FOUND)
    def artist(artist_id: RealArtistId) -> RealProfile:
        return catalog.profile(*resolve(artist_id))

    @router.get("/artists/{artist_id}/history", responses=NOT_FOUND)
    def artist_history(
        artist_id: RealArtistId,
        as_of: AsOf = None,
        limit: HistoryLimit = 30,
        offset: Offset = 0,
    ) -> RealHistory:
        return catalog.history(*resolve(artist_id), as_of, limit, offset)

    @router.get("/artists/{artist_id}/intelligence", responses=NOT_FOUND)
    def artist_intelligence(
        artist_id: RealArtistId,
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
    ) -> RealIntelligence:
        return catalog.intelligence(*resolve(artist_id), as_of, window_days)

    @router.get("/artists/{artist_id}/forecast", responses={**NOT_FOUND, **BUSY})
    def artist_forecast(
        artist_id: RealArtistId,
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
        artist_id: RealArtistId,
        as_of: AsOf = None,
        limit: HistoryLimit = 30,
        offset: Offset = 0,
    ) -> PublicInterestHistory:
        return interest.history(resolve(artist_id)[0], as_of, limit, offset)

    @router.get("/artists/{artist_id}/public-interest/intelligence", responses=NOT_FOUND)
    def public_interest_intelligence(
        artist_id: RealArtistId,
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
    ) -> PublicInterestIntelligence:
        return interest.intelligence(resolve(artist_id)[0], as_of, window_days)

    @router.get("/artists/{artist_id}/public-interest/forecast", responses={**NOT_FOUND, **BUSY})
    def public_interest_forecast(
        artist_id: RealArtistId,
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
