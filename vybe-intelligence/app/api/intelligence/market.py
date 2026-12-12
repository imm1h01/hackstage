from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.intelligence.artists import Offset
from app.api.intelligence.features import UNAVAILABLE, AsOf, WindowDays
from app.intelligence.market import MarketService, definitions
from app.schemas.artists import ErrorResponse
from app.schemas.features import AnalysisWindow
from app.schemas.market import (
    CohortDimension,
    MarketCohortDetail,
    MarketCohortPage,
    MarketDefinitions,
    MarketOpportunityPage,
    MarketScope,
    MarketTrends,
)

RosterFilter = Annotated[str | None, Query(description="Case-insensitive exact artist metadata")]
Limit = Annotated[int, Query(ge=1, le=50)]
GENRE_ERROR = {404: {"description": "Genre cohort not found", "model": ErrorResponse}}


def create_market_router(service: MarketService | None) -> APIRouter:
    router = APIRouter(prefix="/market", tags=["Market Opportunity Radar"])

    def require() -> MarketService:
        if service is None:
            raise HTTPException(503, "Synthetic dataset is not configured")
        return service

    def cohort_page(
        dimension: CohortDimension,
        genre: str | None,
        country: str | None,
        scope: MarketScope,
        limit: int,
        offset: int,
    ) -> MarketCohortPage:
        market = require()
        groups = market.groups(dimension, market.filter(genre, country))
        names = sorted(groups, key=str.casefold)
        return MarketCohortPage(
            **scope.model_dump(),
            items=[
                market.detail(
                    market.summary(dimension, name, groups[name], scope), groups[name], scope
                )
                for name in names[offset : offset + limit]
            ],
            total=len(groups),
            limit=limit,
            offset=offset,
        )

    @router.get("/definitions")
    def market_definitions() -> MarketDefinitions:
        return definitions()

    @router.get("/genres", responses=UNAVAILABLE)
    def market_genres(
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        genre: RosterFilter = None,
        country: RosterFilter = None,
        limit: Limit = 10,
        offset: Offset = 0,
    ) -> MarketCohortPage:
        return cohort_page(
            "genre", genre, country, require().scope(as_of, window_days), limit, offset
        )

    @router.get("/countries", responses=UNAVAILABLE)
    def market_countries(
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        genre: RosterFilter = None,
        country: RosterFilter = None,
        limit: Limit = 10,
        offset: Offset = 0,
    ) -> MarketCohortPage:
        return cohort_page(
            "country", genre, country, require().scope(as_of, window_days), limit, offset
        )

    @router.get("/genres/{genre}", responses={**UNAVAILABLE, **GENRE_ERROR})
    def market_genre_detail(
        genre: str,
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        country: RosterFilter = None,
    ) -> MarketCohortDetail:
        market = require()
        scope = market.scope(as_of, window_days)
        groups = market.groups("genre", market.filter(genre, country))
        if not groups:
            raise HTTPException(404, "Genre cohort not found")
        name, members = next(iter(groups.items()))
        return MarketCohortDetail(
            **scope.model_dump(),
            item=market.detail(market.summary("genre", name, members, scope), members, scope),
        )

    @router.get("/trends", responses=UNAVAILABLE)
    def market_trends(
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        genre: RosterFilter = None,
        country: RosterFilter = None,
    ) -> MarketTrends:
        market = require()
        return market.trends(
            genre, country, market.filter(genre, country), market.scope(as_of, window_days)
        )

    @router.get("/opportunities", responses=UNAVAILABLE)
    def market_opportunities(
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        genre: RosterFilter = None,
        country: RosterFilter = None,
        limit: Limit = 10,
        offset: Offset = 0,
    ) -> MarketOpportunityPage:
        market = require()
        scope = market.scope(as_of, window_days)
        with market.telemetry.time("market_opportunities"):
            groups = market.groups("genre", market.filter(genre, country))
            result = [
                market.summary("genre", name, members, scope) for name, members in groups.items()
            ]
            result.sort(
                key=lambda item: (
                    item.opportunity_score.final_score is None,
                    -(item.opportunity_score.final_score or 0),
                    item.cohort.casefold(),
                )
            )
            return MarketOpportunityPage(
                **scope.model_dump(),
                items=result[offset : offset + limit],
                total=len(result),
                limit=limit,
                offset=offset,
            )

    return router
