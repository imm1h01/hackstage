"""Compose public analytical results from one immutable artist dataset snapshot."""

from __future__ import annotations

from collections import Counter
from datetime import date
from functools import lru_cache

import numpy as np

from app.intelligence.analysis import AnalysisService
from app.intelligence.breakout.config import DEFAULT_SCORING
from app.intelligence.breakout.ranking import rank_artists
from app.intelligence.features.definitions import FEATURE_VERSION
from app.intelligence.forecasting.config import FORECASTING_VERSION, GROWTH_BLOCK_DAYS
from app.intelligence.forecasting.responses import artist_forecast
from app.intelligence.forecasting.service import ForecastService
from app.intelligence.forecasting.store import aligned_values
from app.intelligence.lifecycle.config import VERSION as LIFECYCLE_VERSION
from app.intelligence.lifecycle.service import LifecycleService
from app.intelligence.market import VERSION as MARKET_VERSION
from app.intelligence.market import MarketService, comparison_means, growth_pct
from app.intelligence.market import definitions as market_definitions
from app.intelligence.recommendation_rules import VERSION as STRATEGY_VERSION
from app.intelligence.recommendations import RecommendationService
from app.intelligence.similarity import VERSION as SIMILARITY_VERSION
from app.intelligence.similarity import SimilarityService
from app.schemas.features import AnalysisWindow, ArtistAnomalies, ArtistSignals
from app.schemas.forecasting import ForecastHorizon, IntervalLevel
from app.schemas.telemetry import CacheSummary
from app.schemas.unified import (
    ActivitySummary,
    ArtistIntelligence,
    ArtistSection,
    CatalogActivity,
    CatalogOverview,
    CatalogSection,
    IntelligenceContext,
    IntelligenceSections,
    ModuleCapability,
    SectionStatus,
    SystemCapabilities,
)

VERSION = "unified-intelligence-1.0.0"
DEFAULT_SECTIONS: tuple[ArtistSection, ...] = ("activity", "trend_dna", "breakout", "lifecycle")
ARTIST_SECTIONS: tuple[ArtistSection, ...] = (
    *DEFAULT_SECTIONS,
    "signals",
    "anomalies",
    "forecast",
    "similarity",
    "market",
    "recommendations",
)
CATALOG_SECTIONS: tuple[CatalogSection, ...] = ("breakout", "market", "lifecycle")
LIMITATIONS = [
    "Catalog evidence is synthetic. Forecasts are experimental model outputs.",
    "Activity totals count stream events. Artist country is roster metadata.",
]


def capabilities(service: UnifiedService | None, *, telemetry_enabled: bool) -> SystemCapabilities:
    dataset = service.analysis.dataset.summary if service else None
    forecast = service.forecasting if service else None
    status = forecast.bundle.status if forecast else "not_configured"
    availability = "available" if dataset else "unavailable"
    modules = {
        "artist_dataset": ModuleCapability(
            version=dataset.provenance.generator_version if dataset else None, status=availability
        ),
        "trend_dna": ModuleCapability(version=FEATURE_VERSION, status=availability),
        "breakout": ModuleCapability(
            version=service.analysis.config.version if service else DEFAULT_SCORING.version,
            status=availability,
        ),
        "lifecycle": ModuleCapability(version=LIFECYCLE_VERSION, status=availability),
        "forecasting": ModuleCapability(
            version=FORECASTING_VERSION,
            experimental=True,
            status="available"
            if status == "available"
            else "degraded"
            if forecast
            else "unavailable",
        ),
        "similarity": ModuleCapability(
            version=SIMILARITY_VERSION,
            status="available" if service and service.similarity else "unavailable",
        ),
        "market": ModuleCapability(version=MARKET_VERSION, status=availability),
        "recommendations": ModuleCapability(
            version=STRATEGY_VERSION,
            status="available" if service and service.strategy else "unavailable",
        ),
        "unified": ModuleCapability(version=VERSION, status=availability),
        "telemetry": ModuleCapability(
            version="1", status="available" if telemetry_enabled else "disabled"
        ),
    }
    return SystemCapabilities(
        dataset_available=dataset is not None,
        data_source=dataset.provenance.source if dataset else None,
        dataset_id=dataset.provenance.dataset_id if dataset else None,
        dataset_revision=service.dataset_revision if service else None,
        forecast_artifacts=status,
        forecast_snapshot_available=bool(
            forecast and forecast.use_snapshot and forecast.bundle.snapshot
        ),
        modules=modules,
        analysis_windows=list(AnalysisWindow),
        forecast_horizons=list(ForecastHorizon),
        forecast_metrics=["streams", "listeners"],
        interval_levels=list(IntervalLevel),
        similarity_modes=["behavioral", "trajectory", "hybrid"],
        default_artist_sections=list(DEFAULT_SECTIONS),
        artist_sections=list(ARTIST_SECTIONS),
        catalog_sections=list(CATALOG_SECTIONS),
        unavailable_metrics=unavailable_metrics(),
    )


def unavailable_metrics() -> dict[str, str]:
    markets = market_definitions().unavailable_metrics
    return {
        **markets,
        "verified_audience_overlap": "The dataset has no user-level audience links.",
        "audio_similarity": "The dataset has no audio or embeddings.",
    }


def section(data: object, status: SectionStatus = "available", reason: str | None = None) -> dict:
    return {"data": data, "status": status, "reason": reason}


class UnifiedService:
    def __init__(
        self,
        analysis: AnalysisService,
        lifecycle: LifecycleService,
        dataset_revision: str,
        market: MarketService,
        forecasting: ForecastService | None,
        similarity: SimilarityService | None,
        strategy: RecommendationService | None,
    ) -> None:
        self.analysis = analysis
        self.lifecycle = lifecycle
        self.dataset_revision = dataset_revision
        self.market = market
        self.forecasting = forecasting
        self.similarity = similarity
        self.strategy = strategy
        self.telemetry = analysis.telemetry
        self._profile = lru_cache(maxsize=96)(self._assemble)

    def context(self, as_of: date | None, window: AnalysisWindow) -> IntelligenceContext:
        summary = self.analysis.dataset.summary
        return IntelligenceContext(
            intelligence_version=VERSION,
            provenance=summary.provenance,
            dataset_id=summary.provenance.dataset_id,
            dataset_revision=self.dataset_revision,
            data_source=summary.provenance.source,
            as_of=as_of or summary.end_date,
            window_days=window,
        )

    def profile(
        self,
        artist_id: str,
        as_of: date | None,
        window: AnalysisWindow,
        horizon: ForecastHorizon,
        interval: IntervalLevel,
        include: tuple[ArtistSection, ...],
    ) -> ArtistIntelligence:
        cutoff = as_of or self.analysis.dataset.summary.end_date
        # All services and their versions are fixed for the lifetime of this app instance.
        versions = (
            VERSION,
            FEATURE_VERSION,
            self.analysis.config.version,
            FORECASTING_VERSION,
            LIFECYCLE_VERSION,
            SIMILARITY_VERSION,
            MARKET_VERSION,
            STRATEGY_VERSION,
        )
        return self._profile(
            self.dataset_revision, versions, artist_id, cutoff, window, horizon, interval, include
        )

    def _activity(self, artist_id: str, cutoff: date, window: AnalysisWindow) -> dict:
        start = date.fromordinal(max(1, cutoff.toordinal() - window + 1))
        values = aligned_values(self.analysis.rows[(artist_id,)], "streams", start, cutoff)
        indices = np.flatnonzero(np.isfinite(values))
        observed = values[indices]
        data = ActivitySummary(
            start_date=start,
            end_date=cutoff,
            expected_observations=window,
            observed_observations=len(observed),
            coverage=len(observed) / window,
            observed_streams=float(observed.sum()) if observed.size else None,
            average_daily_observed_streams=float(observed.mean()) if observed.size else None,
            latest_observed_date=date.fromordinal(start.toordinal() + int(indices[-1]))
            if observed.size
            else None,
            latest_observed_streams=float(observed[-1]) if observed.size else None,
        )
        return (
            section(data)
            if observed.size
            else section(data, "insufficient_data", "no_observed_streams")
        )

    def _features(
        self,
        artist_id: str,
        cutoff: date,
        window: AnalysisWindow,
        requested: tuple[ArtistSection, ...],
    ) -> dict:
        trend, events = self.analysis.feature_profile(artist_id, window, cutoff)
        sufficient = trend.data_quality.status != "unavailable"
        values = {}
        if "trend_dna" in requested:
            values["trend_dna"] = trend
        if "signals" in requested:
            values["signals"] = ArtistSignals(**trend.model_dump(exclude={"features"}))
        if "anomalies" in requested:
            values["anomalies"] = ArtistAnomalies(
                **trend.model_dump(exclude={"features", "signals"}), anomalies=events
            )
        return {
            key: section(value)
            if sufficient
            else section(value, "insufficient_data", "trend_evidence_unavailable")
            for key, value in values.items()
        }

    def _forecast(
        self, artist_id: str, cutoff: date, horizon: ForecastHorizon, interval: IntervalLevel
    ) -> dict:
        if self.forecasting is None:
            return section(None, "unavailable", "forecast_service_unavailable")
        if not GROWTH_BLOCK_DAYS <= cutoff.toordinal() <= date.max.toordinal() - horizon:
            return section(None, "unavailable", "forecast_calendar_out_of_range")
        forecast = artist_forecast(
            self.forecasting, artist_id, "streams", int(horizon), cutoff, int(interval)
        )
        if forecast.availability == "available":
            return section(forecast)
        reason = forecast.unavailable_reason or "forecast_unavailable"
        insufficient = reason == "as_of_before_first_observation" or reason.startswith(
            "insufficient_"
        )
        return section(forecast, "insufficient_data" if insufficient else "unavailable", reason)

    def _similarity(self, artist_id: str, cutoff: date, window: AnalysisWindow) -> dict:
        if self.similarity is None:
            return section(None, "unavailable", "similarity_service_unavailable")
        candidates = [
            artist for artist in self.analysis.dataset.artists if artist.artist_id != artist_id
        ]
        matches = self.similarity.similar(
            artist_id,
            candidates,
            "hybrid",
            self.similarity.scope(cutoff, window),
            5,
            0,
        )
        return (
            section(matches)
            if matches.items
            else section(matches, "insufficient_data", "no_comparable_artists")
        )

    def _market(self, artist_id: str, cutoff: date, window: AnalysisWindow) -> dict:
        genre = self.analysis.artists[artist_id].genre
        groups = self.market.groups("genre", self.market.filter(genre, None))
        if not groups:
            return section(None, "unavailable", "genre_cohort_unavailable")
        name, members = next(iter(groups.items()))
        cohort = self.market.summary("genre", name, members, self.market.scope(cutoff, window))
        return (
            section(cohort)
            if cohort.observed_streams is not None
            else section(cohort, "insufficient_data", "genre_activity_unavailable")
        )

    def _assemble(
        self,
        revision: str,
        versions: tuple[str, ...],
        artist_id: str,
        cutoff: date,
        window: AnalysisWindow,
        horizon: ForecastHorizon,
        interval: IntervalLevel,
        include: tuple[ArtistSection, ...],
    ) -> ArtistIntelligence:
        with self.telemetry.time("unified_artist_uncached"):
            artist = self.analysis.artists[artist_id]
            blocks = {}
            warnings = ["synthetic_catalog"]
            if "activity" in include:
                blocks["activity"] = self._activity(artist_id, cutoff, window)
            if any(name in include for name in ("trend_dna", "signals", "anomalies")):
                blocks.update(self._features(artist_id, cutoff, window, include))
            if "breakout" in include:
                breakout = self.analysis.breakout(artist_id, window, cutoff)
                blocks["breakout"] = (
                    section(breakout)
                    if breakout.final_score is not None
                    else section(breakout, "insufficient_data", "breakout_score_unavailable")
                )
            if "lifecycle" in include:
                lifecycle = self.lifecycle.profile(artist_id, window, cutoff, "streams")
                blocks["lifecycle"] = (
                    section(lifecycle)
                    if lifecycle.current_state != "insufficient_data"
                    else section(lifecycle, "insufficient_data", "lifecycle_evidence_unavailable")
                )
            if "forecast" in include:
                blocks["forecast"] = self._forecast(artist_id, cutoff, horizon, interval)
                if self.forecasting and self.forecasting.bundle.status != "available":
                    warnings.append("forecast_artifacts_" + self.forecasting.bundle.status)
            if "similarity" in include:
                blocks["similarity"] = self._similarity(artist_id, cutoff, window)
            if "market" in include:
                blocks["market"] = self._market(artist_id, cutoff, window)
            if "recommendations" in include:
                if self.strategy is None:
                    blocks["recommendations"] = section(
                        None, "unavailable", "recommendation_service_unavailable"
                    )
                else:
                    strategy = self.strategy.response(artist_id, cutoff, window, None, None, 10)
                    blocks["recommendations"] = (
                        section(strategy)
                        if strategy.data_quality != "unavailable"
                        else section(
                            strategy, "insufficient_data", "recommendation_inputs_unavailable"
                        )
                    )
            statuses = {value["status"] for value in blocks.values()}
            if statuses == {"available"}:
                availability = "available"
            elif "available" in statuses:
                availability = "partial"
            elif "insufficient_data" in statuses:
                availability = "insufficient_data"
            else:
                availability = "unavailable"
            return ArtistIntelligence(
                **self.context(cutoff, window).model_dump(),
                artist=artist,
                artist_id=artist_id,
                artist_name=artist.name,
                forecast_horizon_days=horizon,
                interval_level=interval,
                requested_sections=list(include),
                availability=availability,
                sections=IntelligenceSections.model_validate(blocks),
                warnings=warnings,
                limitations=[
                    *LIMITATIONS,
                    "Recommendations use their own 14-day, 80% snapshot forecast policy.",
                ],
            )

    def catalog(
        self, as_of: date | None, window: AnalysisWindow, include: list[CatalogSection], limit: int
    ) -> CatalogOverview:
        with self.telemetry.time("unified_catalog"):
            return self._catalog(as_of, window, include, limit)

    def _catalog(
        self, as_of: date | None, window: AnalysisWindow, include: list[CatalogSection], limit: int
    ) -> CatalogOverview:
        context = self.context(as_of, window)
        members = self.market.filter(None, None)
        artists = self.analysis.dataset.artists
        scope = self.market.scope(context.as_of, window)
        series = self.market.trends(None, None, members, scope)
        days = [
            point.observed_streams for point in series.points if point.observed_streams is not None
        ]
        observations = sum(point.contributing_artists for point in series.points)
        expected = len(members) * window
        total = sum(days) if days else None
        previous = recent = growth = None
        if series.comparable_artist_count:
            paired = np.array([[point.comparable_streams for point in series.points]], dtype=float)
            previous_means, recent_means = comparison_means(paired, window)
            previous, recent = float(previous_means[0]), float(recent_means[0])
            growth = growth_pct(previous, recent)
        activity = CatalogActivity(
            observed_artist_days=observations,
            expected_artist_days=expected,
            observation_coverage=observations / expected if expected else 0,
            observed_streams=total,
            observed_day_count=len(days),
            average_daily_observed_streams=total / len(days) if days else None,
            comparable_artist_count=series.comparable_artist_count,
            previous_daily_streams=previous,
            recent_daily_streams=recent,
            comparable_growth_pct=growth,
        )
        genres = self.market.groups("genre", members)
        countries = self.market.groups("country", members)
        blocks = {name: section(None, "not_requested") for name in CATALOG_SECTIONS}
        if "breakout" in include:
            candidates = [
                (artist, self.analysis.breakout(artist.artist_id, window, context.as_of), None)
                for artist in artists
            ]
            leaders, _ = rank_artists(candidates, "breakout", self.analysis.config.minimum_coverage)
            blocks["breakout"] = (
                section(leaders[:limit])
                if leaders
                else section([], "insufficient_data", "no_breakout_scores")
            )
        if "market" in include:
            cohorts = [
                self.market.summary("genre", name, group, scope) for name, group in genres.items()
            ]
            ranked = sorted(
                (cohort for cohort in cohorts if cohort.opportunity_score.final_score is not None),
                key=lambda cohort: (
                    -cohort.opportunity_score.final_score,
                    cohort.cohort.casefold(),
                ),
            )
            blocks["market"] = (
                section(ranked[:limit])
                if ranked
                else section([], "insufficient_data", "no_scored_genre_opportunities")
            )
        if "lifecycle" in include:
            distribution = Counter(
                self.lifecycle.timeline(artist.artist_id, window, context.as_of, "streams")
                .at(context.as_of, window)
                .current_state
                for artist in artists
            )
            blocks["lifecycle"] = section(dict(sorted(distribution.items())))
        return CatalogOverview(
            **context.model_dump(),
            dataset=self.analysis.dataset.summary,
            activity=activity,
            genre_artist_counts={name: len(group) for name, group in sorted(genres.items())},
            country_artist_counts={name: len(group) for name, group in sorted(countries.items())},
            **blocks,
            unavailable_metrics=unavailable_metrics(),
            limitations=[
                *LIMITATIONS,
                "Predictive discovery rankings use the dedicated ranking endpoint.",
            ],
        )

    def cache_summary(self) -> dict[str, CacheSummary]:
        info = self._profile.cache_info()
        total = info.hits + info.misses
        return {
            "unified_artist": CacheSummary(
                hits=info.hits,
                misses=info.misses,
                hit_rate=info.hits / total if total else None,
                entries=info.currsize,
                capacity=info.maxsize,
            )
        }
