from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.intelligence.artists import Offset
from app.api.intelligence.features import (
    ARTIST_ERRORS,
    UNAVAILABLE,
    AsOf,
    WindowDays,
    require_service,
)
from app.intelligence.similarity import SimilarityService, definitions
from app.schemas.artists import ArtistId
from app.schemas.features import AnalysisWindow
from app.schemas.similarity import (
    ArtistSimilarity,
    SimilarArtists,
    SimilarityDefinitions,
    SimilarityMap,
    SimilarityMode,
)

CandidateFilter = Annotated[str | None, Query(description="Case-insensitive exact candidate match")]
MatchLimit = Annotated[int, Query(ge=1, le=50)]


def create_similarity_router(service: SimilarityService | None) -> APIRouter:
    router = APIRouter(tags=["Artist Similarity"])

    def require(artist_id: str | None = None) -> SimilarityService:
        if service is None:
            raise HTTPException(503, "Synthetic dataset is not configured")
        require_service(service.analysis, artist_id)
        return service

    @router.get("/similarity/definitions")
    def similarity_definitions() -> SimilarityDefinitions:
        return definitions()

    @router.get("/artists/{artist_id}/similar", responses=ARTIST_ERRORS)
    def similar_artists(
        artist_id: ArtistId,
        mode: SimilarityMode = "hybrid",
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        limit: MatchLimit = 10,
        offset: Offset = 0,
        genre: CandidateFilter = None,
        country: CandidateFilter = None,
    ) -> SimilarArtists:
        similarity = require(artist_id)
        candidates = [
            artist
            for artist in similarity.analysis.dataset.artists
            if artist.artist_id != artist_id
            and (genre is None or artist.genre.casefold() == genre.casefold())
            and (country is None or artist.country.casefold() == country.casefold())
        ]
        return similarity.similar(
            artist_id, candidates, mode, similarity.scope(as_of, window_days), limit, offset
        )

    @router.get("/artists/{artist_id}/similarity/{other_artist_id}", responses=ARTIST_ERRORS)
    def artist_similarity(
        artist_id: ArtistId,
        other_artist_id: ArtistId,
        mode: SimilarityMode = "hybrid",
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
    ) -> ArtistSimilarity:
        similarity = require(artist_id)
        require_service(similarity.analysis, other_artist_id)
        return similarity.pair(
            artist_id, other_artist_id, mode, similarity.scope(as_of, window_days)
        )

    @router.get("/similarity/map", responses=UNAVAILABLE)
    def similarity_map(
        window_days: WindowDays = AnalysisWindow.DAYS_30, as_of: AsOf = None
    ) -> SimilarityMap:
        similarity = require()
        return similarity.catalog_map(similarity.scope(as_of, window_days))

    return router
