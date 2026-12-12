from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BeforeValidator

from app.api.intelligence.artists import NOT_FOUND, Offset
from app.intelligence.analysis import AnalysisService
from app.intelligence.features.definitions import DEFINITIONS, FEATURE_VERSION
from app.schemas.artists import ArtistId, ErrorResponse, Page
from app.schemas.features import (
    AnalysisWindow,
    AnomalyEvent,
    ArtistAnomalies,
    ArtistFeatures,
    ArtistSignals,
    FeatureDefinitions,
    TrendDNA,
)


def iso_day(value: str | date) -> date:
    if isinstance(value, date):
        return value
    parsed = date.fromisoformat(value)
    if value != parsed.isoformat():
        raise ValueError("Use an ISO calendar date (YYYY-MM-DD)")
    return parsed


AsOf = Annotated[
    Annotated[date, BeforeValidator(iso_day)] | None,
    Query(description="Inclusive ISO calendar cutoff. Defaults to the latest dataset date."),
]
WindowDays = Annotated[AnalysisWindow, Query(description="Number of calendar days ending at as_of")]
ComparisonLimit = Annotated[int, Query(ge=1, le=50)]
UNAVAILABLE = {503: {"description": "Synthetic dataset is not configured", "model": ErrorResponse}}
ARTIST_ERRORS = {**NOT_FOUND, **UNAVAILABLE}


def require_service(
    service: AnalysisService | None, artist_id: str | None = None
) -> AnalysisService:
    if service is None:
        raise HTTPException(503, "Synthetic dataset is not configured")
    if artist_id is not None and artist_id not in service.artists:
        raise HTTPException(404, "Artist not found")
    return service


def create_feature_router(service: AnalysisService | None) -> APIRouter:
    router = APIRouter(tags=["Trend DNA"])

    def analyze(
        artist_id: str, window: AnalysisWindow, as_of: date | None
    ) -> tuple[TrendDNA, list[AnomalyEvent]]:
        return require_service(service, artist_id).feature_profile(artist_id, window, as_of)

    @router.get("/artists/{artist_id}/features", responses=ARTIST_ERRORS)
    def artist_features(
        artist_id: ArtistId, window_days: WindowDays = AnalysisWindow.DAYS_30, as_of: AsOf = None
    ) -> ArtistFeatures:
        trend, _ = analyze(artist_id, window_days, as_of)
        return ArtistFeatures(**trend.model_dump(exclude={"signals"}))

    @router.get("/artists/{artist_id}/trend-dna", responses=ARTIST_ERRORS)
    def trend_dna(
        artist_id: ArtistId, window_days: WindowDays = AnalysisWindow.DAYS_30, as_of: AsOf = None
    ) -> TrendDNA:
        return analyze(artist_id, window_days, as_of)[0]

    @router.get("/artists/{artist_id}/signals", responses=ARTIST_ERRORS)
    def artist_signals(
        artist_id: ArtistId, window_days: WindowDays = AnalysisWindow.DAYS_30, as_of: AsOf = None
    ) -> ArtistSignals:
        trend, _ = analyze(artist_id, window_days, as_of)
        return ArtistSignals(**trend.model_dump(exclude={"features"}))

    @router.get("/artists/{artist_id}/anomalies", responses=ARTIST_ERRORS)
    def artist_anomalies(
        artist_id: ArtistId, window_days: WindowDays = AnalysisWindow.DAYS_30, as_of: AsOf = None
    ) -> ArtistAnomalies:
        trend, events = analyze(artist_id, window_days, as_of)
        return ArtistAnomalies(
            **trend.model_dump(exclude={"features", "signals"}), anomalies=events
        )

    @router.get("/features/definitions")
    def feature_definitions() -> FeatureDefinitions:
        return FeatureDefinitions(
            feature_version=FEATURE_VERSION, definitions=list(DEFINITIONS.values())
        )

    @router.get("/features/summary", responses=UNAVAILABLE)
    def feature_summary(
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        limit: ComparisonLimit = 10,
        offset: Offset = 0,
        genre: Annotated[str | None, Query(description="Exact genre, case-insensitive")] = None,
        market: Annotated[
            str | None, Query(description="Artist country code, case-insensitive")
        ] = None,
    ) -> Page[TrendDNA]:
        dataset = require_service(service).dataset
        matches = [
            artist
            for artist in dataset.artists
            if (genre is None or artist.genre.casefold() == genre.casefold())
            and (market is None or artist.country.casefold() == market.casefold())
        ]
        return Page[TrendDNA](
            provenance=dataset.summary.provenance,
            items=[
                analyze(artist.artist_id, window_days, as_of)[0]
                for artist in matches[offset : offset + limit]
            ],
            total=len(matches),
            limit=limit,
            offset=offset,
        )

    return router
