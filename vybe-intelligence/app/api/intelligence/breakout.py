from datetime import date, timedelta
from itertools import combinations
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import AfterValidator, BeforeValidator

from app.api.intelligence.artists import NOT_FOUND, Offset
from app.api.intelligence.features import (
    ARTIST_ERRORS,
    UNAVAILABLE,
    AsOf,
    WindowDays,
    iso_day,
    require_service,
)
from app.core.telemetry import Telemetry
from app.intelligence.analysis import AnalysisService
from app.intelligence.breakout.config import DEFAULT_SCORING
from app.intelligence.breakout.engine import feature_scores, sensitivity_points
from app.intelligence.breakout.ranking import rank_artists
from app.intelligence.features.definitions import FEATURE_VERSION
from app.schemas.artists import ArtistId, ErrorResponse
from app.schemas.breakout import (
    ArtistComparison,
    BreakoutContext,
    BreakoutHistory,
    BreakoutProfile,
    ComparedArtist,
    ComparisonDifference,
    HistoryPoint,
    Ranking,
    RankingKind,
    ScoringDefinitions,
    Sensitivity,
)
from app.schemas.features import AnalysisWindow

IsoDate = Annotated[date, BeforeValidator(iso_day)]
RankingLimit = Annotated[int, Query(ge=1, le=50)]
Coverage = Annotated[float, Query(ge=0, le=1)]
RankingFilters = Annotated[str | None, Query(description="Case-insensitive exact match")]
BOUNDS_ERROR = {
    400: {"description": "Invalid history range or too many points", "model": ErrorResponse}
}
MAX_HISTORY_DAYS = 180
MAX_HISTORY_POINTS = 60


def unique_artists(artist_ids: list[str]) -> list[str]:
    if len(set(artist_ids)) != len(artist_ids):
        raise ValueError("Artist IDs must be unique")
    return artist_ids


def context(service: AnalysisService, window: AnalysisWindow, cutoff: date) -> BreakoutContext:
    provenance = service.dataset.summary.provenance
    return BreakoutContext(
        dataset_id=provenance.dataset_id,
        data_source=provenance.source,
        provenance=provenance,
        as_of=cutoff,
        window_days=window,
        feature_version=FEATURE_VERSION,
        scoring_version=service.config.version,
    )


def create_breakout_router(service: AnalysisService | None, telemetry: Telemetry) -> APIRouter:
    router = APIRouter(tags=["Breakout Intelligence"])

    @router.get("/scoring/definitions")
    def scoring_definitions() -> ScoringDefinitions:
        return (service.config if service else DEFAULT_SCORING).definitions()

    @router.get("/artists/compare", responses={**NOT_FOUND, **UNAVAILABLE})
    def artist_comparison(
        artist_ids: Annotated[
            list[ArtistId], Query(min_length=2, max_length=5), AfterValidator(unique_artists)
        ],
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
    ) -> ArtistComparison:
        analysis = require_service(service)
        for artist_id in artist_ids:
            require_service(analysis, artist_id)
        cutoff = as_of or analysis.dataset.summary.end_date
        artists = [
            ComparedArtist(
                artist=analysis.artists[artist_id],
                breakout=analysis.breakout(artist_id, window_days, cutoff),
                features=analysis.feature_profile(artist_id, window_days, cutoff)[0].features,
            )
            for artist_id in artist_ids
        ]
        differences = []
        for left, right in combinations(artists, 2):
            lhs, rhs = left.breakout.final_score, right.breakout.final_score
            differences.append(
                ComparisonDifference(
                    left_artist_id=left.artist.artist_id,
                    right_artist_id=right.artist.artist_id,
                    final_score_delta=lhs - rhs if lhs is not None and rhs is not None else None,
                )
            )
        return ArtistComparison(
            **context(analysis, window_days, cutoff).model_dump(),
            artists=artists,
            differences=differences,
        )

    @router.get("/artists/{artist_id}/breakout", responses=ARTIST_ERRORS)
    def artist_breakout(
        artist_id: ArtistId, window_days: WindowDays = AnalysisWindow.DAYS_30, as_of: AsOf = None
    ) -> BreakoutProfile:
        return require_service(service, artist_id).breakout(artist_id, window_days, as_of)

    @router.get(
        "/artists/{artist_id}/breakout/history", responses={**ARTIST_ERRORS, **BOUNDS_ERROR}
    )
    def breakout_history(
        artist_id: ArtistId,
        start_date: IsoDate,
        end_date: IsoDate,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        interval_days: Annotated[int, Query(ge=1, le=90)] = 7,
    ) -> BreakoutHistory:
        analysis = require_service(service, artist_id)
        span = (end_date - start_date).days
        if not 0 <= span < MAX_HISTORY_DAYS or span // interval_days + 1 > MAX_HISTORY_POINTS:
            raise HTTPException(400, "History must span 1–180 inclusive days and at most 60 points")
        points = []
        with telemetry.time("history"):
            for elapsed in range(0, span + 1, interval_days):
                cutoff = start_date + timedelta(days=elapsed)
                score = analysis.breakout(artist_id, window_days, cutoff)
                points.append(
                    HistoryPoint(
                        date=cutoff,
                        base_score=score.base_score,
                        final_score=score.final_score,
                        penalty=score.fragility.penalty,
                        category=score.category,
                        weighted_feature_coverage=score.data_confidence.weighted_feature_coverage,
                        availability=score.availability,
                        warnings=score.warnings,
                    )
                )
        return BreakoutHistory(
            **context(analysis, window_days, end_date).model_dump(),
            artist_id=artist_id,
            start_date=start_date,
            end_date=end_date,
            interval_days=interval_days,
            points=points,
        )

    @router.get("/artists/{artist_id}/breakout/sensitivity", responses=ARTIST_ERRORS)
    def breakout_sensitivity(
        artist_id: ArtistId,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        perturbation: Annotated[float, Query(gt=0, le=25)] = 10,
    ) -> Sensitivity:
        analysis = require_service(service, artist_id)
        with telemetry.time("sensitivity"):
            trend, _ = analysis.feature_profile(artist_id, window_days, as_of)
            original = analysis.breakout(artist_id, window_days, as_of)
            scenarios = sensitivity_points(trend, perturbation, analysis.config)
        return Sensitivity(
            **context(analysis, window_days, trend.as_of).model_dump(),
            artist_id=artist_id,
            perturbation=perturbation,
            availability=original.availability,
            scenarios=scenarios,
            interpretation="Each scenario changes one input and holds the other inputs fixed.",
        )

    def rankings(
        kind: RankingKind,
        window: AnalysisWindow,
        as_of: date | None,
        limit: int,
        offset: int,
        genre: str | None,
        country: str | None,
        market: str | None,
        minimum_coverage: float,
    ) -> Ranking:
        analysis = require_service(service)
        cutoff = as_of or analysis.dataset.summary.end_date
        with telemetry.time("ranking"):
            candidates = []
            for artist in analysis.dataset.artists:
                if genre is not None and artist.genre.casefold() != genre.casefold():
                    continue
                if any(
                    code is not None and artist.country.casefold() != code.casefold()
                    for code in (country, market)
                ):
                    continue
                profile = analysis.breakout(artist.artist_id, window, cutoff)
                momentum = None
                if kind == "momentum":
                    trend, _ = analysis.feature_profile(artist.artist_id, window, cutoff)
                    momentum = feature_scores({value.name: value for value in trend.features}).get(
                        "momentum"
                    )
                candidates.append((artist, profile, momentum))
            entries, exclusions = rank_artists(candidates, kind, minimum_coverage)
        return Ranking(
            **context(analysis, window, cutoff).model_dump(),
            ranking=kind,
            items=entries[offset : offset + limit],
            eligible_count=len(entries),
            matching_count=len(candidates),
            excluded_count=len(candidates) - len(entries),
            exclusion_counts=exclusions,
            minimum_feature_coverage=minimum_coverage,
            limit=limit,
            offset=offset,
        )

    @router.get("/rankings/breakout", responses=UNAVAILABLE)
    def breakout_rankings(
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        limit: RankingLimit = 10,
        offset: Offset = 0,
        genre: RankingFilters = None,
        country: RankingFilters = None,
        market: RankingFilters = None,
        min_feature_coverage: Coverage = DEFAULT_SCORING.minimum_coverage,
    ) -> Ranking:
        return rankings(
            "breakout",
            window_days,
            as_of,
            limit,
            offset,
            genre,
            country,
            market,
            min_feature_coverage,
        )

    @router.get("/rankings/momentum", responses=UNAVAILABLE)
    def momentum_rankings(
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        limit: RankingLimit = 10,
        offset: Offset = 0,
        genre: RankingFilters = None,
        country: RankingFilters = None,
        market: RankingFilters = None,
        min_feature_coverage: Coverage = DEFAULT_SCORING.minimum_coverage,
    ) -> Ranking:
        return rankings(
            "momentum",
            window_days,
            as_of,
            limit,
            offset,
            genre,
            country,
            market,
            min_feature_coverage,
        )

    return router
