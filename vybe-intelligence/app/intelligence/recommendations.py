"""Collect point-in-time analytical evidence and serve bounded strategic recommendations."""

from datetime import date
from functools import lru_cache

from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.responses import artist_forecast
from app.intelligence.forecasting.service import ForecastService
from app.intelligence.lifecycle.service import LifecycleService
from app.intelligence.market import MarketService
from app.intelligence.recommendation_rules import (
    DISCOVERY_RULE,
    LIMITATIONS,
    MIN_COVERAGE,
    VERSION,
    matches,
    recommendations,
)
from app.intelligence.similarity import SimilarityService
from app.schemas.artists import Artist
from app.schemas.features import AnalysisWindow, QualityStatus
from app.schemas.forecasting import ArtistForecast
from app.schemas.recommendations import (
    ArtistRecommendations,
    ComparableResearch,
    EvidenceDatum,
    EvidenceSource,
    EvidenceValue,
    Priority,
    RecommendationCategory,
    RecommendationForecast,
)
from app.schemas.telemetry import CacheSummary

ASSUMPTIONS = [
    "Compare observations through the inclusive cutoff in the requested analysis window.",
    "Treat forecast and similarity signals as supporting research evidence.",
    "The source of the market context is the artist's primary genre cohort.",
]


def add(
    evidence: dict[str, EvidenceDatum],
    metric: str,
    value: EvidenceValue | None,
    unit: str,
    source: EvidenceSource,
    reference_date: date | None = None,
) -> None:
    if value is not None:
        evidence[metric] = EvidenceDatum(
            metric=metric, value=value, unit=unit, source=source, reference_date=reference_date
        )


def forecast_evidence(forecast: ArtistForecast) -> RecommendationForecast:
    summary = forecast.forecast_summary
    reliability = forecast.reliability
    eligible = (
        forecast.availability == "available"
        and forecast.metric == "streams"
        and forecast.horizon_days == 14
        and forecast.prediction_intervals.nominal_level == 80
        and summary is not None
        and summary.expected_growth_pct is not None
        and summary.growth_lower_pct is not None
        and summary.growth_upper_pct is not None
        and forecast.model_id is not None
        and not forecast.model_selection.fallback_used
        and forecast.data_quality.status == "sufficient"
        and forecast.prediction_intervals.available
        and reliability.evidence_timing.timing == "available_at_as_of"
        and reliability.evidence_timing.evaluation_target_end is not None
        and reliability.evidence_timing.evaluation_target_end <= forecast.as_of
        and reliability.historical_accuracy.available
        and reliability.interval_calibration.available
        and not (set(reliability.reliability_warnings) - {"synthetic_validation_only"})
    )
    return RecommendationForecast(
        horizon_days=forecast.horizon_days,
        as_of=forecast.as_of,
        model_id=forecast.model_id,
        fallback_used=forecast.model_selection.fallback_used,
        fallback_reason=forecast.model_selection.fallback_reason,
        interval_level=forecast.prediction_intervals.nominal_level,
        predicted_growth_pct=summary.expected_growth_pct if summary else None,
        growth_lower_pct=summary.growth_lower_pct if summary else None,
        growth_upper_pct=summary.growth_upper_pct if summary else None,
        reliable_for_rule=eligible,
        reliability_warnings=reliability.reliability_warnings,
        limitations=reliability.validation_limitations,
    )


class RecommendationService:
    def __init__(
        self,
        analysis: AnalysisService,
        lifecycle: LifecycleService,
        dataset_revision: str,
        forecasting: ForecastService | None,
        market: MarketService | None,
        similarity: SimilarityService | None,
    ) -> None:
        self.analysis = analysis
        self.lifecycle = lifecycle
        self.dataset_revision = dataset_revision
        self.forecasting = forecasting
        self.market = market
        self.similarity = similarity
        self._cached = lru_cache(maxsize=384)(self._collect)

    def _observed(
        self, artist_id: str, cutoff: date, window: AnalysisWindow
    ) -> tuple[dict[str, EvidenceDatum], list[str], QualityStatus, float]:
        trend, anomalies = self.analysis.feature_profile(artist_id, window, cutoff)
        breakout = self.analysis.breakout(artist_id, window, cutoff)
        metrics = trend.data_quality.metrics.get("streams")
        coverage = metrics.valid / window if metrics is not None else 0
        evidence: dict[str, EvidenceDatum] = {}
        add(evidence, "stream_coverage", coverage, "fraction", "coverage", cutoff)
        for feature in trend.features:
            add(evidence, feature.name, feature.score, "score_0_to_100", "trend_dna", cutoff)
            if feature.name in {"momentum", "engagement_quality", "audience_loyalty_proxy"}:
                add(
                    evidence,
                    f"{feature.name}_raw",
                    feature.raw_value,
                    feature.raw_unit,
                    "trend_dna",
                    cutoff,
                )
        add(evidence, "breakout_score", breakout.final_score, "score_0_to_100", "breakout", cutoff)
        add(
            evidence,
            "fragility_penalty",
            breakout.fragility.penalty,
            "score_points",
            "breakout",
            cutoff,
        )
        add(
            evidence,
            "core_evidence_available",
            {"momentum", "trend_persistence", "breakout_score"} <= evidence.keys(),
            "boolean",
            "coverage",
            cutoff,
        )
        recent_anomalies = [
            event
            for event in anomalies
            if event.direction == "positive" and 0 <= (cutoff - event.date).days < min(14, window)
        ]
        if recent_anomalies:
            latest = max(recent_anomalies, key=lambda event: event.date)
            add(
                evidence,
                "latest_positive_anomaly_z",
                latest.robust_z,
                "robust_z",
                "anomaly",
                latest.date,
            )
        if coverage > 0:
            self._lifecycle_evidence(evidence, artist_id, cutoff, window)
        return (
            evidence,
            [signal.id for signal in trend.signals],
            trend.data_quality.status,
            coverage,
        )

    def _lifecycle_evidence(
        self,
        evidence: dict[str, EvidenceDatum],
        artist_id: str,
        cutoff: date,
        window: AnalysisWindow,
    ) -> None:
        timeline = self.lifecycle.timeline(artist_id, window, cutoff, "streams")
        point = timeline.at(cutoff, window)
        add(evidence, "lifecycle_state", point.current_state, "state", "lifecycle", point.date)
        confirmed = point.state_confirmation_date
        add(
            evidence,
            "lifecycle_confirmed",
            confirmed is not None and confirmed <= cutoff,
            "boolean",
            "lifecycle",
            confirmed,
        )
        add(
            evidence,
            "drawdown_fraction",
            timeline.drawdown.current_fraction,
            "fraction",
            "lifecycle",
            cutoff,
        )
        recovery = timeline.recovery
        if recovery is not None:
            add(
                evidence,
                "recovery_status",
                recovery.status,
                "state",
                "lifecycle",
                recovery.confirmation_date,
            )
            add(
                evidence,
                "recovered_fraction",
                recovery.recovered_fraction,
                "fraction",
                "lifecycle",
                cutoff,
            )
        changes = [
            change
            for change in timeline.changes
            if change.analysis_mode == "point_in_time"
            and 0 <= (cutoff - change.detection_date).days < min(14, window)
        ]
        if changes:
            latest = max(changes, key=lambda change: change.detection_date)
            add(
                evidence,
                "change_magnitude_pct",
                latest.magnitude_pct,
                "percent",
                "lifecycle",
                latest.detection_date,
            )
        events = [
            event
            for event in timeline.events
            if 0 <= (cutoff - event.detection_date).days < min(14, window)
        ]
        if events:
            event = max(events, key=lambda item: item.detection_date)
            decline = event.observed_peak_decline_fraction
            followup = (
                event.status == "ongoing"
                or event.kind == "isolated_spike"
                or (decline is not None and decline >= 0.25)
            )
            add(
                evidence,
                "viral_followup_evidence",
                followup,
                "boolean",
                "lifecycle",
                event.detection_date,
            )
            add(evidence, "viral_kind", event.kind, "event_kind", "lifecycle", event.detection_date)
            add(
                evidence,
                "viral_robust_z",
                event.initial_robust_z,
                "robust_z",
                "lifecycle",
                event.detection_date,
            )
            add(
                evidence,
                "viral_peak_streams",
                event.peak_activity,
                "streams",
                "lifecycle",
                event.peak_date,
            )
            add(evidence, "viral_decline_fraction", decline, "fraction", "lifecycle", cutoff)

    def _market_evidence(
        self,
        evidence: dict[str, EvidenceDatum],
        artist: Artist,
        cutoff: date,
        window: AnalysisWindow,
    ) -> None:
        market = self.market
        if market is None:
            return
        groups = market.groups("genre", market.filter(artist.genre, None))
        if not groups:
            return
        name, members = next(iter(groups.items()))
        summary = market.summary("genre", name, members, market.scope(cutoff, window))
        add(evidence, "genre_cohort", name, "genre", "market", cutoff)
        add(
            evidence,
            "genre_opportunity_score",
            summary.opportunity_score.final_score,
            "score_0_to_100",
            "market",
            cutoff,
        )
        add(
            evidence,
            "genre_aggregate_growth_pct",
            summary.aggregate_growth_pct,
            "percent",
            "market",
            cutoff,
        )
        add(
            evidence,
            "genre_median_artist_growth",
            summary.artist_growth_pct.median,
            "percent",
            "market",
            cutoff,
        )
        add(
            evidence,
            "genre_positive_growth_breadth",
            summary.positive_growth_breadth,
            "fraction",
            "market",
            cutoff,
        )
        add(
            evidence,
            "genre_eligible_artists",
            summary.eligible_artist_count,
            "artists",
            "market",
            cutoff,
        )
        add(evidence, "genre_hhi", summary.catalog_concentration.hhi, "fraction", "market", cutoff)

    def _forecast(
        self, artist_id: str, cutoff: date, coverage: float
    ) -> tuple[RecommendationForecast | None, str | None]:
        if cutoff != self.analysis.dataset.summary.end_date:
            return None, "forecast_context_requires_latest_cutoff"
        if coverage < MIN_COVERAGE:
            return None, "insufficient_stream_coverage"
        forecast = self.forecasting
        if (
            forecast is None
            or forecast.bundle.status != "available"
            or not forecast.use_snapshot
            or forecast.bundle.snapshot_entry("streams", artist_id, cutoff) is None
        ):
            return None, "compatible_forecast_snapshot_unavailable"
        payload = artist_forecast(forecast, artist_id, "streams", 14, cutoff, 80)
        return forecast_evidence(payload), payload.unavailable_reason

    def _comparables(
        self, artist: Artist, cutoff: date, window: AnalysisWindow
    ) -> list[ComparableResearch]:
        similarity = self.similarity
        if similarity is None:
            return []
        candidates = [
            peer
            for peer in self.analysis.dataset.artists
            if peer.artist_id != artist.artist_id
            and peer.genre.casefold() == artist.genre.casefold()
        ]
        matches = similarity.similar(
            artist.artist_id, candidates, "hybrid", similarity.scope(cutoff, window), 2, 0
        )
        return [
            ComparableResearch(
                artist_id=match.artist.artist.artist_id,
                similarity=match.similarity.overall_similarity,
                methodology_version=matches.methodology_version,
                shared_characteristics=match.similarity.strongest_shared_characteristics,
                important_differences=match.similarity.largest_observed_differences,
            )
            for match in matches.items
            if match.similarity.overall_similarity is not None
            and match.similarity.overall_similarity >= 80
        ]

    def _collect(
        self, revision: str, version: str, artist_id: str, cutoff: date, window: AnalysisWindow
    ) -> ArtistRecommendations:
        with self.analysis.telemetry.time("recommendations_uncached"):
            artist = self.analysis.artists[artist_id]
            evidence, signals, quality, coverage = self._observed(artist_id, cutoff, window)
            if coverage >= MIN_COVERAGE:
                self._market_evidence(evidence, artist, cutoff, window)
            forecast, why = self._forecast(artist_id, cutoff, coverage)
            if forecast is not None:
                add(
                    evidence,
                    "forecast_eligible",
                    forecast.reliable_for_rule,
                    "boolean",
                    "forecast",
                    cutoff,
                )
                add(evidence, "forecast_horizon", 14, "days", "forecast", cutoff)
                add(
                    evidence,
                    "predicted_growth_pct",
                    forecast.predicted_growth_pct,
                    "percent",
                    "forecast",
                    cutoff,
                )
                add(
                    evidence,
                    "forecast_growth_lower_pct",
                    forecast.growth_lower_pct,
                    "percent",
                    "forecast",
                    cutoff,
                )
                add(
                    evidence,
                    "forecast_growth_upper_pct",
                    forecast.growth_upper_pct,
                    "percent",
                    "forecast",
                    cutoff,
                )
            comparables = (
                self._comparables(artist, cutoff, window)
                if matches(DISCOVERY_RULE, evidence)
                else []
            )
            if comparables:
                add(
                    evidence,
                    "top_comparable_similarity",
                    comparables[0].similarity,
                    "score_0_to_100",
                    "similarity",
                    cutoff,
                )
            items, risks = recommendations(
                artist,
                cutoff,
                window,
                quality,
                evidence,
                signals,
                [item.artist_id for item in comparables],
            )
            return ArtistRecommendations(
                artist=artist,
                provenance=self.analysis.dataset.summary.provenance,
                as_of=cutoff,
                window_days=window,
                methodology_version=VERSION,
                data_quality=quality,
                observed_evidence=[item for item in evidence.values() if item.source != "forecast"],
                forecast_evidence=forecast,
                forecast_unavailable_reason=why,
                comparables=comparables,
                risks=risks,
                assumptions=ASSUMPTIONS,
                limitations=LIMITATIONS,
                items=items,
                matched_count=len(items),
                limit=len(items),
            )

    def response(
        self,
        artist_id: str,
        cutoff: date | None,
        window: AnalysisWindow,
        category: RecommendationCategory | None,
        priority: Priority | None,
        limit: int,
    ) -> ArtistRecommendations:
        result = self._cached(
            self.dataset_revision,
            VERSION,
            artist_id,
            cutoff or self.analysis.dataset.summary.end_date,
            window,
        )
        items = [
            item
            for item in result.items
            if (category is None or item.category == category)
            and (priority is None or item.priority == priority)
        ]
        return result.model_copy(
            update={"items": items[:limit], "matched_count": len(items), "limit": limit}
        )

    def cache_summary(self) -> dict[str, CacheSummary]:
        info = self._cached.cache_info()
        total = info.hits + info.misses
        return {
            "recommendations": CacheSummary(
                hits=info.hits,
                misses=info.misses,
                hit_rate=info.hits / total if total else None,
                entries=info.currsize,
                capacity=info.maxsize,
            )
        }
