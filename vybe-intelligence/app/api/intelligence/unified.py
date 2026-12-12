from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from app.api.intelligence.features import (
    ARTIST_ERRORS,
    UNAVAILABLE,
    AsOf,
    WindowDays,
    require_service,
)
from app.api.intelligence.forecasting import Horizon, Level
from app.intelligence.unified import ARTIST_SECTIONS, DEFAULT_SECTIONS, UnifiedService, capabilities
from app.schemas.artists import ArtistId, ErrorResponse
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ForecastHorizon, IntervalLevel
from app.schemas.unified import (
    ArtistIntelligence,
    ArtistSection,
    CatalogOverview,
    CatalogSection,
    SystemCapabilities,
)

ArtistInclude = Annotated[
    list[ArtistSection | Literal["full"]] | None,
    Query(max_length=11, description="Repeat to select sections, or use include=full by itself"),
]
CatalogInclude = Annotated[
    list[CatalogSection] | None,
    Query(max_length=3, description="Repeat to include optional catalog sections"),
]
Limit = Annotated[int, Query(ge=1, le=10)]


def create_unified_router(service: UnifiedService | None, telemetry_enabled: bool) -> APIRouter:
    router = APIRouter(tags=["Unified Intelligence"])

    def require(artist_id: str | None = None) -> UnifiedService:
        if service is None:
            raise HTTPException(503, "Synthetic dataset is not configured")
        require_service(service.analysis, artist_id)
        return service

    @router.get(
        "/artists/{artist_id}/intelligence",
        responses={
            **ARTIST_ERRORS,
            400: {"description": "Conflicting section selection", "model": ErrorResponse},
        },
    )
    def artist_intelligence(
        artist_id: ArtistId,
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        horizon_days: Horizon = ForecastHorizon.DAYS_14,
        interval_level: Level = IntervalLevel.PERCENT_80,
        include: ArtistInclude = None,
    ) -> ArtistIntelligence:
        if include and "full" in include and len(include) != 1:
            raise HTTPException(400, "Use include=full by itself")
        if not include:
            selected = DEFAULT_SECTIONS
        elif include == ["full"]:
            selected = ARTIST_SECTIONS
        else:
            selected = tuple(name for name in ARTIST_SECTIONS if name in include)
        return require(artist_id).profile(
            artist_id, as_of, window_days, horizon_days, interval_level, selected
        )

    @router.get("/catalog/overview", responses=UNAVAILABLE)
    def catalog_overview(
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        include: CatalogInclude = None,
        limit: Limit = 5,
    ) -> CatalogOverview:
        return require().catalog(as_of, window_days, include or [], limit)

    @router.get("/system/capabilities")
    def system_capabilities() -> SystemCapabilities:
        return capabilities(service, telemetry_enabled=telemetry_enabled)

    return router
