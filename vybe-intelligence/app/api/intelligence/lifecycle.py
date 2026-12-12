from dataclasses import asdict
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BeforeValidator

from app.api.intelligence.artists import Offset
from app.api.intelligence.features import (
    ARTIST_ERRORS,
    UNAVAILABLE,
    AsOf,
    WindowDays,
    iso_day,
    require_service,
)
from app.intelligence.features.definitions import FEATURE_VERSION
from app.intelligence.lifecycle.config import DEFAULT, DESCRIPTIONS, VERSION
from app.intelligence.lifecycle.service import LifecycleService
from app.schemas.artists import Artist, ArtistId, ErrorResponse
from app.schemas.features import AnalysisWindow
from app.schemas.lifecycle import (
    ActivityMetric,
    AnalysisMode,
    ArtistChangePoints,
    ArtistRegimes,
    ArtistTransitions,
    ArtistViralEvents,
    DiscoveryEntry,
    FeedEntry,
    LifecycleDefinitions,
    LifecycleHistory,
    LifecycleProfile,
    LifecycleState,
    LifecycleSummary,
    TransitionFeed,
)

IsoDate = Annotated[date, BeforeValidator(iso_day)]
Limit = Annotated[int, Query(ge=1, le=50)]
CatalogFilter = Annotated[str | None, Query(description="Case-insensitive exact catalog match")]
BOUNDS = {400: {"description": "Inverted or oversized date range", "model": ErrorResponse}}


def require(service: LifecycleService | None, artist_id: str | None = None) -> LifecycleService:
    if service is None:
        raise HTTPException(503, "Synthetic dataset is not configured")
    require_service(service.analysis, artist_id)
    return service


def catalog(artists: tuple[Artist, ...], genre: str | None, country: str | None) -> list[Artist]:
    return [
        artist
        for artist in artists
        if (genre is None or artist.genre.casefold() == genre.casefold())
        and (country is None or artist.country.casefold() == country.casefold())
    ]


def recent_start(cutoff: date) -> date:
    return date.fromordinal(max(1, cutoff.toordinal() - 29))


def sort_feed(items: list[FeedEntry]) -> list[FeedEntry]:
    return sorted(
        items,
        key=lambda row: (
            -row.transition.confirmation_date.toordinal(),
            row.artist.artist_id,
            row.transition.id,
        ),
    )


def create_lifecycle_router(service: LifecycleService | None) -> APIRouter:
    router = APIRouter(tags=["Trend lifecycle"])

    def cutoff_date(analysis: LifecycleService, value: date | None) -> date:
        return value or analysis.dataset.summary.end_date

    @router.get("/lifecycle/definitions")
    def definitions() -> LifecycleDefinitions:
        return LifecycleDefinitions(
            lifecycle_version=VERSION,
            feature_version=FEATURE_VERSION,
            thresholds=asdict(DEFAULT),
            descriptions=DESCRIPTIONS,
            methods={
                "trend": "Theil–Sen slopes of trailing median log activity, in log units per day.",
                "states": "Causal classification with consecutive confirmation and hysteresis.",
                "change_points": "Robust causal level windows or penalized retrospective segments.",
                "interpretation": "Describes synthetic activity available at the cutoff.",
            },
        )

    @router.get("/artists/{artist_id}/lifecycle", responses=ARTIST_ERRORS)
    def lifecycle(
        artist_id: ArtistId,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        metric: ActivityMetric = "streams",
    ) -> LifecycleProfile:
        analysis = require(service, artist_id)
        return analysis.profile(artist_id, window_days, cutoff_date(analysis, as_of), metric)

    @router.get("/artists/{artist_id}/lifecycle/history", responses={**ARTIST_ERRORS, **BOUNDS})
    def history(
        artist_id: ArtistId,
        start_date: IsoDate,
        end_date: IsoDate,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        metric: ActivityMetric = "streams",
        interval_days: Annotated[int, Query(ge=1, le=90)] = 7,
    ) -> LifecycleHistory:
        analysis = require(service, artist_id)
        span = (end_date - start_date).days
        if not 0 <= span < 180 or span // interval_days + 1 > 60:
            raise HTTPException(400, "History must span 1–180 inclusive days and at most 60 points")
        with analysis.telemetry.time("lifecycle_history"):
            timeline = analysis.timeline(artist_id, window_days, end_date, metric)
            return LifecycleHistory(
                **analysis.context(artist_id, window_days, end_date, metric).model_dump(),
                start_date=start_date,
                end_date=end_date,
                interval_days=interval_days,
                points=[
                    timeline.at(start_date + timedelta(days=offset), window_days)
                    for offset in range(0, span + 1, interval_days)
                ],
            )

    @router.get("/artists/{artist_id}/lifecycle/transitions", responses=ARTIST_ERRORS)
    def artist_transitions(
        artist_id: ArtistId,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        metric: ActivityMetric = "streams",
    ) -> ArtistTransitions:
        analysis = require(service, artist_id)
        cutoff = cutoff_date(analysis, as_of)
        return ArtistTransitions(
            **analysis.context(artist_id, window_days, cutoff, metric).model_dump(),
            transitions=analysis.timeline(artist_id, window_days, cutoff, metric).transitions,
        )

    @router.get("/artists/{artist_id}/change-points", responses=ARTIST_ERRORS)
    def change_points(
        artist_id: ArtistId,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        metric: ActivityMetric = "streams",
        analysis_mode: AnalysisMode = "point_in_time",
    ) -> ArtistChangePoints:
        analysis = require(service, artist_id)
        cutoff = cutoff_date(analysis, as_of)
        changes = (
            analysis.timeline(artist_id, window_days, cutoff, metric).changes
            if analysis_mode == "point_in_time"
            else analysis.segments(artist_id, window_days, cutoff, metric, analysis_mode)[1]
        )
        return ArtistChangePoints(
            **analysis.context(artist_id, window_days, cutoff, metric).model_dump(),
            analysis_mode=analysis_mode,
            change_points=changes,
        )

    @router.get("/artists/{artist_id}/regimes", responses=ARTIST_ERRORS)
    def regimes(
        artist_id: ArtistId,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        metric: ActivityMetric = "streams",
        analysis_mode: AnalysisMode = "retrospective",
    ) -> ArtistRegimes:
        analysis = require(service, artist_id)
        cutoff = cutoff_date(analysis, as_of)
        return ArtistRegimes(
            **analysis.context(artist_id, window_days, cutoff, metric).model_dump(),
            analysis_mode=analysis_mode,
            regimes=analysis.segments(artist_id, window_days, cutoff, metric, analysis_mode)[0],
        )

    @router.get("/artists/{artist_id}/viral-events", responses=ARTIST_ERRORS)
    def viral_events(
        artist_id: ArtistId,
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        metric: ActivityMetric = "streams",
    ) -> ArtistViralEvents:
        analysis = require(service, artist_id)
        cutoff = cutoff_date(analysis, as_of)
        return ArtistViralEvents(
            **analysis.context(artist_id, window_days, cutoff, metric).model_dump(),
            events=analysis.timeline(artist_id, window_days, cutoff, metric).events,
        )

    @router.get("/lifecycle/summary", responses=UNAVAILABLE)
    def summary(
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        metric: ActivityMetric = "streams",
        genre: CatalogFilter = None,
        country: CatalogFilter = None,
        lifecycle_state: LifecycleState | None = None,
        limit: Limit = 10,
        offset: Offset = 0,
    ) -> LifecycleSummary:
        analysis = require(service)
        cutoff = cutoff_date(analysis, as_of)
        counts = dict.fromkeys(DESCRIPTIONS, 0)
        rising, accelerating, viral, recoveries, deteriorating, feed = [], [], [], [], [], []
        with analysis.telemetry.time("lifecycle_aggregation"):
            for artist in catalog(analysis.dataset.artists, genre, country):
                timeline = analysis.timeline(artist.artist_id, window_days, cutoff, metric)
                point = timeline.at(cutoff, window_days)
                state = point.current_state
                if lifecycle_state is not None and state != lifecycle_state:
                    continue
                counts[state] += 1
                entry = DiscoveryEntry(
                    artist=artist,
                    state=state,
                    confirmation_date=point.state_confirmation_date,
                    trend_velocity=point.trend_velocity,
                )
                if (
                    state == "rising"
                    and point.state_confirmation_date
                    and point.state_confirmation_date >= recent_start(cutoff)
                ):
                    rising.append(entry)
                if (
                    state == "accelerating"
                    and point.state_confirmation_date
                    and point.state_confirmation_date >= recent_start(cutoff)
                ):
                    accelerating.append(entry)
                if any(event.detection_date >= recent_start(cutoff) for event in timeline.events):
                    viral.append(entry)
                if timeline.recovery and timeline.recovery.status == "confirmed":
                    recoveries.append(entry)
                if point.trend_direction == "negative" and state != "insufficient_data":
                    deteriorating.append(entry)
                feed.extend(
                    FeedEntry(artist=artist, transition=event)
                    for event in timeline.transitions
                    if event.confirmation_date >= recent_start(cutoff)
                )
        total = sum(counts.values())
        unavailable = counts["insufficient_data"]
        end = offset + limit
        return LifecycleSummary(
            provenance=analysis.dataset.summary.provenance,
            as_of=cutoff,
            window_days=window_days,
            metric=metric,
            lifecycle_version=VERSION,
            total_matching=total,
            unavailable_count=unavailable,
            classified_count=total - unavailable,
            counts=counts,
            percentages={key: 100 * count / total if total else 0 for key, count in counts.items()},
            recently_rising=sorted(
                rising, key=lambda row: (-(row.trend_velocity or 0), row.artist.artist_id)
            )[offset:end],
            recently_accelerating=sorted(
                accelerating, key=lambda row: (-(row.trend_velocity or 0), row.artist.artist_id)
            )[offset:end],
            detected_viral=viral[offset:end],
            confirmed_recoveries=recoveries[offset:end],
            deteriorating=sorted(
                deteriorating, key=lambda row: (row.trend_velocity or 0, row.artist.artist_id)
            )[offset:end],
            recent_feed=sort_feed(feed)[offset:end],
        )

    @router.get("/lifecycle/transitions", responses={**UNAVAILABLE, **BOUNDS})
    def transition_feed(
        window_days: WindowDays = AnalysisWindow.DAYS_30,
        as_of: AsOf = None,
        metric: ActivityMetric = "streams",
        genre: CatalogFilter = None,
        country: CatalogFilter = None,
        lifecycle_state: LifecycleState | None = None,
        start_date: Annotated[IsoDate | None, Query()] = None,
        end_date: Annotated[IsoDate | None, Query()] = None,
        limit: Limit = 10,
        offset: Offset = 0,
    ) -> TransitionFeed:
        analysis = require(service)
        cutoff = cutoff_date(analysis, as_of)
        end = end_date or cutoff
        start = start_date or recent_start(end)
        if not 0 <= (end - start).days < 180 or end > cutoff:
            raise HTTPException(400, "Feed must span 1–180 inclusive days and end by as_of")
        with analysis.telemetry.time("lifecycle_aggregation"):
            feed = sort_feed(
                [
                    FeedEntry(artist=artist, transition=event)
                    for artist in catalog(analysis.dataset.artists, genre, country)
                    for event in analysis.timeline(
                        artist.artist_id, window_days, cutoff, metric
                    ).transitions
                    if start <= event.confirmation_date <= end
                    and (lifecycle_state is None or event.new_state == lifecycle_state)
                ]
            )
        return TransitionFeed(
            provenance=analysis.dataset.summary.provenance,
            as_of=cutoff,
            window_days=window_days,
            metric=metric,
            lifecycle_version=VERSION,
            total=len(feed),
            limit=limit,
            offset=offset,
            items=feed[offset : offset + limit],
        )

    return router
