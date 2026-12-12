from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.intelligence.artists import NOT_FOUND, Offset
from app.api.intelligence.features import UNAVAILABLE, AsOf
from app.intelligence.forecasting.config import MINIMUM_ACTIVITY
from app.intelligence.forecasting.responses import (
    artist_evaluation,
    artist_forecast,
    forecasting_definitions,
    forecasting_models,
    forecasting_summary,
    leaderboard,
    predictive_ranking,
)
from app.intelligence.forecasting.service import ForecastService
from app.schemas.artists import ArtistId, ErrorResponse
from app.schemas.forecasting import (
    ArtistForecast,
    ArtistForecastEvaluation,
    EvaluationPeriod,
    ForecastHorizon,
    ForecastingDefinitions,
    ForecastingModels,
    ForecastingSummary,
    ForecastLeaderboard,
    ForecastMetricName,
    IntervalLevel,
    PredictiveRanking,
    RankingOrder,
)

Metric = Annotated[ForecastMetricName, Query(description="Daily activity metric to forecast")]
Horizon = Annotated[ForecastHorizon, Query(description="Forecast horizon in calendar days")]
Level = Annotated[IntervalLevel, Query(description="Nominal prediction interval level, percent")]
RankingLimit = Annotated[int, Query(ge=1, le=50)]
Filter = Annotated[str | None, Query(description="Case-insensitive exact match")]
Activity = Annotated[
    float,
    Query(ge=0, le=1_000_000, description="Minimum observed 7-day mean daily activity"),
]
ARTIST_ERRORS = {**NOT_FOUND, **UNAVAILABLE}
NO_REPORT = {404: {"description": "No evaluation report for this metric", "model": ErrorResponse}}


def require(service: ForecastService | None, artist_id: str | None = None) -> ForecastService:
    if service is None:
        raise HTTPException(503, "Synthetic dataset is not configured")
    if artist_id is not None and artist_id not in service.analysis.artists:
        raise HTTPException(404, "Artist not found")
    return service


def create_forecasting_router(service: ForecastService | None) -> APIRouter:
    router = APIRouter(tags=["Predictive Forecasting"])

    @router.get("/forecasting/definitions")
    def definitions() -> ForecastingDefinitions:
        return forecasting_definitions(service)

    @router.get("/forecasting/models", responses=UNAVAILABLE)
    def models() -> ForecastingModels:
        return forecasting_models(require(service))

    @router.get("/forecasting/leaderboard", responses={**UNAVAILABLE, **NO_REPORT})
    def model_leaderboard(
        metric: Metric = "streams",
        horizon_days: Horizon = ForecastHorizon.DAYS_30,
        period: Annotated[EvaluationPeriod, Query()] = "final_holdout",
    ) -> ForecastLeaderboard:
        result = leaderboard(require(service), metric, int(horizon_days), period)
        if result is None:
            raise HTTPException(404, "No forecasting evaluation report for this metric")
        return result

    @router.get("/forecasting/summary", responses=UNAVAILABLE)
    def summary(
        metric: Metric = "streams",
        horizon_days: Horizon = ForecastHorizon.DAYS_30,
        as_of: AsOf = None,
    ) -> ForecastingSummary:
        return forecasting_summary(require(service), metric, int(horizon_days), as_of)

    @router.get("/rankings/predictive-breakout", responses=UNAVAILABLE)
    def predictive_breakout(
        metric: Metric = "streams",
        horizon_days: Horizon = ForecastHorizon.DAYS_30,
        as_of: AsOf = None,
        interval_level: Level = IntervalLevel.PERCENT_80,
        order_by: Annotated[RankingOrder, Query()] = "expected_growth",
        minimum_activity: Activity = MINIMUM_ACTIVITY,
        genre: Filter = None,
        country: Filter = None,
        limit: RankingLimit = 10,
        offset: Offset = 0,
    ) -> PredictiveRanking:
        return predictive_ranking(
            require(service),
            metric,
            int(horizon_days),
            as_of,
            int(interval_level),
            order_by,
            minimum_activity,
            genre,
            country,
            limit,
            offset,
        )

    @router.get("/artists/{artist_id}/forecast", responses=ARTIST_ERRORS)
    def forecast(
        artist_id: ArtistId,
        metric: Metric = "streams",
        horizon_days: Horizon = ForecastHorizon.DAYS_30,
        as_of: AsOf = None,
        interval_level: Level = IntervalLevel.PERCENT_80,
    ) -> ArtistForecast:
        return artist_forecast(
            require(service, artist_id),
            artist_id,
            metric,
            int(horizon_days),
            as_of,
            int(interval_level),
        )

    @router.get("/artists/{artist_id}/forecast/evaluation", responses=ARTIST_ERRORS)
    def forecast_evaluation(
        artist_id: ArtistId,
        metric: Metric = "streams",
        horizon_days: Horizon = ForecastHorizon.DAYS_30,
        interval_level: Level = IntervalLevel.PERCENT_80,
    ) -> ArtistForecastEvaluation:
        return artist_evaluation(
            require(service, artist_id), artist_id, metric, int(horizon_days), int(interval_level)
        )

    return router
