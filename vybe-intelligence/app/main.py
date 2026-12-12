import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.docs import add_documentation
from app.api.intelligence.artists import create_artist_router
from app.api.intelligence.breakout import create_breakout_router
from app.api.intelligence.features import create_feature_router
from app.api.intelligence.forecasting import create_forecasting_router
from app.api.intelligence.lifecycle import create_lifecycle_router
from app.api.intelligence.market import create_market_router
from app.api.intelligence.real import create_real_router
from app.api.intelligence.recommendations import create_recommendation_router
from app.api.intelligence.similarity import create_similarity_router
from app.api.intelligence.system import create_system_router
from app.api.intelligence.telemetry import create_telemetry_router, install_http_telemetry
from app.api.intelligence.unified import create_unified_router
from app.core.config import Settings
from app.core.telemetry import Telemetry
from app.data.artist_identity_cache import ArtistIdentityCache
from app.data.listenbrainz import ListenBrainz
from app.data.musicbrainz import MusicBrainz
from app.data.niche_catalog import NicheCatalog
from app.data.pageviews import LivePageviews
from app.data.wikidata import WikidataSearch
from app.dataset import load_dataset, sha256
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.artifacts import DEFAULT_ARTIFACT_DIR
from app.intelligence.forecasting.service import ForecastService
from app.intelligence.lifecycle.service import LifecycleService
from app.intelligence.market import MarketService
from app.intelligence.public_interest import PublicInterestService
from app.intelligence.real import RealCatalog
from app.intelligence.recommendations import RecommendationService
from app.intelligence.similarity import SimilarityService
from app.intelligence.unified import UnifiedService

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct an independent service instance from its settings."""
    config = settings if settings is not None else Settings()
    start = perf_counter()
    dataset = load_dataset(config.dataset_dir) if config.dataset_dir.exists() else None
    telemetry = Telemetry(
        enabled=config.telemetry_enabled,
        dataset_load_ms=(perf_counter() - start) * 1000 if dataset is not None else None,
    )
    service = AnalysisService(dataset, telemetry) if dataset is not None else None
    lifecycle = LifecycleService(service, telemetry) if service is not None else None
    revision = sha256(config.dataset_dir / "manifest.json") if dataset is not None else ""
    similarity = (
        SimilarityService(service, lifecycle, revision)
        if service is not None and lifecycle is not None
        else None
    )
    forecasting = (
        ForecastService(
            service,
            telemetry,
            config.forecast_artifact_dir or DEFAULT_ARTIFACT_DIR,
            config.dataset_dir,
        )
        if service is not None
        else None
    )
    market = (
        MarketService(service, lifecycle, revision)
        if service is not None and lifecycle is not None
        else None
    )
    strategy = (
        RecommendationService(service, lifecycle, revision, forecasting, market, similarity)
        if service is not None and lifecycle is not None
        else None
    )
    unified = (
        UnifiedService(service, lifecycle, revision, market, forecasting, similarity, strategy)
        if service is not None and lifecycle is not None and market is not None
        else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("Starting %s %s (%s)", config.app_name, config.app_version, config.app_env)
        try:
            yield
        finally:
            logger.info("Stopped %s", config.app_name)

    app = FastAPI(
        title=config.app_name,
        version=config.app_version,
        description="System and synthetic artist data API for VYBE — The Breakout Lab.",
        debug=config.app_debug,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins, allow_methods=["GET"])
    app.include_router(create_system_router(config, dataset is not None), prefix=config.api_prefix)
    app.include_router(create_breakout_router(service, telemetry), prefix=config.api_prefix)
    app.include_router(create_artist_router(dataset), prefix=config.api_prefix)
    app.include_router(create_feature_router(service), prefix=config.api_prefix)
    app.include_router(create_lifecycle_router(lifecycle), prefix=config.api_prefix)
    app.include_router(create_forecasting_router(forecasting), prefix=config.api_prefix)
    app.include_router(create_similarity_router(similarity), prefix=config.api_prefix)
    app.include_router(create_market_router(market), prefix=config.api_prefix)
    app.include_router(create_recommendation_router(strategy), prefix=config.api_prefix)
    niche = NicheCatalog(config.niche_catalog_path)
    interest = PublicInterestService(
        config.public_interest_dir, LivePageviews(config.musicbrainz_user_agent), niche
    )
    real_catalog = RealCatalog(
        config.real_dataset_dir,
        WikidataSearch(config.wikidata_user_agent),
        public_interest=interest.observed_days(),
        musicbrainz=MusicBrainz(config.musicbrainz_user_agent),
        identity_cache=ArtistIdentityCache(config.real_identity_cache_path),
        niche=niche,
    )
    app.include_router(
        create_real_router(real_catalog, interest, ListenBrainz(config.musicbrainz_user_agent)),
        prefix=config.api_prefix,
    )
    app.include_router(
        create_unified_router(unified, config.telemetry_enabled), prefix=config.api_prefix
    )
    app.include_router(
        create_telemetry_router(
            telemetry, service, lifecycle, forecasting, similarity, market, strategy, unified
        ),
        prefix=config.api_prefix,
    )
    add_documentation(app)
    install_http_telemetry(app, telemetry, config.api_prefix)
    return app
