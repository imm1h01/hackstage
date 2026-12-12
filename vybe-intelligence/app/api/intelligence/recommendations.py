from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.intelligence.features import ARTIST_ERRORS, AsOf, WindowDays, require_service
from app.intelligence.recommendation_rules import definitions
from app.intelligence.recommendations import RecommendationService
from app.schemas.artists import ArtistId
from app.schemas.features import AnalysisWindow
from app.schemas.recommendations import (
    ArtistRecommendations,
    Priority,
    RecommendationCategory,
    RecommendationDefinitions,
)

Limit = Annotated[int, Query(ge=1, le=20)]


def create_recommendation_router(service: RecommendationService | None) -> APIRouter:
    router = APIRouter(tags=["Strategic Recommendations"])

    @router.get("/recommendations/definitions")
    def recommendation_definitions() -> RecommendationDefinitions:
        return definitions()

    @router.get("/artists/{artist_id}/recommendations", responses=ARTIST_ERRORS)
    def artist_recommendations(
        artist_id: ArtistId,
        as_of: AsOf = None,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        category: RecommendationCategory | None = None,
        priority: Priority | None = None,
        limit: Limit = 10,
    ) -> ArtistRecommendations:
        if service is None:
            raise HTTPException(503, "Synthetic dataset is not configured")
        require_service(service.analysis, artist_id)
        return service.response(artist_id, as_of, window_days, category, priority, limit)

    return router
