from collections.abc import Awaitable, Callable
from time import perf_counter

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response

from app.core.telemetry import Telemetry
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.service import ForecastService
from app.intelligence.lifecycle.service import LifecycleService
from app.intelligence.market import MarketService
from app.intelligence.recommendations import RecommendationService
from app.intelligence.similarity import SimilarityService
from app.intelligence.unified import UnifiedService
from app.schemas.artists import ErrorResponse
from app.schemas.telemetry import TelemetrySummary

SUMMARY_ROUTE = "/telemetry/summary"


def create_telemetry_router(
    telemetry: Telemetry,
    service: AnalysisService | None,
    lifecycle: LifecycleService | None,
    forecasting: ForecastService | None = None,
    similarity: SimilarityService | None = None,
    market: MarketService | None = None,
    strategy: RecommendationService | None = None,
    unified: UnifiedService | None = None,
) -> APIRouter:
    router = APIRouter(tags=["Technical diagnostics"])

    @router.get(
        SUMMARY_ROUTE,
        responses={404: {"description": "Local telemetry is disabled", "model": ErrorResponse}},
    )
    def telemetry_summary() -> TelemetrySummary:
        if not telemetry.enabled:
            raise HTTPException(404, "Local telemetry is disabled")
        caches = service.cache_summary() if service else {}
        if lifecycle:
            caches.update(lifecycle.cache_summary())
        if forecasting:
            caches.update(forecasting.cache_summary())
        if similarity:
            caches.update(similarity.cache_summary())
        if market:
            caches.update(market.cache_summary())
        if strategy:
            caches.update(strategy.cache_summary())
        if unified:
            caches.update(unified.cache_summary())
        return telemetry.summary(caches)

    return router


def install_http_telemetry(app: FastAPI, telemetry: Telemetry, prefix: str) -> None:
    if not telemetry.enabled:
        return
    summary = prefix + SUMMARY_ROUTE

    @app.middleware("http")
    async def record_http(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            route = getattr(request.scope.get("route"), "path", None)
            if route not in {summary, SUMMARY_ROUTE}:
                telemetry.record_request(
                    route or "<unmatched>", status, (perf_counter() - start) * 1000
                )
