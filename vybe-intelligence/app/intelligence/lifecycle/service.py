from datetime import date
from functools import lru_cache

from app.core.telemetry import Telemetry
from app.intelligence.analysis import AnalysisService
from app.intelligence.features.definitions import FEATURE_VERSION
from app.intelligence.lifecycle.changes import regimes_and_changes, sequential_changes
from app.intelligence.lifecycle.config import DEFAULT, VERSION, LifecycleConfig
from app.intelligence.lifecycle.engine import Timeline, build_timeline
from app.intelligence.lifecycle.preprocessing import prepare_series
from app.schemas.features import AnalysisWindow
from app.schemas.lifecycle import (
    ActivityMetric,
    AnalysisMode,
    ChangePoint,
    LifecycleContext,
    LifecycleProfile,
    Regime,
)
from app.schemas.telemetry import CacheSummary


class LifecycleService:
    """Bounded caches scoped to the validated dataset and immutable configuration."""

    def __init__(
        self, analysis: AnalysisService, telemetry: Telemetry, config: LifecycleConfig = DEFAULT
    ) -> None:
        self.analysis = analysis
        self.dataset = analysis.dataset
        self.telemetry = telemetry
        self.config = config
        self.cached_timeline = lru_cache(maxsize=192)(self.calculate)
        self.cached_segments = lru_cache(maxsize=192)(self.segment)

    def context(
        self,
        artist_id: str,
        window: AnalysisWindow,
        cutoff: date,
        metric: ActivityMetric,
    ) -> LifecycleContext:
        provenance = self.dataset.summary.provenance
        start = date.fromordinal(max(1, cutoff.toordinal() - window + 1))
        return LifecycleContext(
            artist_id=artist_id,
            artist_name=self.analysis.artists[artist_id].name,
            dataset_id=provenance.dataset_id,
            data_source=provenance.source,
            provenance=provenance,
            as_of=cutoff,
            window_days=window,
            analysis_start_date=start,
            analysis_end_date=cutoff,
            lifecycle_version=VERSION,
            feature_version=FEATURE_VERSION,
            primary_metric=metric,
            metric_unit="streams_per_day" if metric == "streams" else "listeners_per_day",
        )

    def timeline(
        self, artist_id: str, window: AnalysisWindow, cutoff: date, metric: ActivityMetric
    ) -> Timeline:
        return self.cached_timeline(
            self.dataset.summary.provenance.dataset_id,
            FEATURE_VERSION,
            VERSION,
            artist_id,
            window,
            cutoff,
            metric,
        )

    def calculate(
        self,
        dataset_id: str,
        feature_version: str,
        lifecycle_version: str,
        artist_id: str,
        window: AnalysisWindow,
        cutoff: date,
        metric: ActivityMetric,
    ) -> Timeline:
        try:
            with self.telemetry.time("lifecycle"):
                series = prepare_series(self.analysis.rows[(artist_id,)], metric, cutoff)
                with self.telemetry.time("lifecycle_change_points"):
                    changes = sequential_changes(series, artist_id, metric, self.config)
                result = build_timeline(
                    series, artist_id, metric, window, self.config, changes=changes
                )
                self.telemetry.count_lifecycle(
                    "unavailable"
                    if result.points[-1].current_state == "insufficient_data"
                    else "classified"
                )
                return result
        except Exception:
            self.telemetry.count_lifecycle("error")
            raise

    def profile(
        self, artist_id: str, window: AnalysisWindow, cutoff: date, metric: ActivityMetric
    ) -> LifecycleProfile:
        timeline = self.timeline(artist_id, window, cutoff, metric)
        context = self.context(artist_id, window, cutoff, metric)
        point = timeline.at(cutoff, window)
        drawdown = timeline.drawdown
        return LifecycleProfile(
            **context.model_dump(),
            **point.model_dump(),
            transition_count=len(timeline.transitions),
            last_transition_date=timeline.transitions[-1].confirmation_date
            if timeline.transitions
            else None,
            recent_transitions=timeline.transitions[-10:],
            recent_change_points=timeline.changes[-10:],
            running_max_date=timeline.running_max_date,
            running_max_activity=timeline.running_max_activity,
            peak_candidate=timeline.candidate_peak,
            confirmed_peaks=timeline.peaks,
            viral_event_summary=timeline.events,
            repeated_viral_events=len(timeline.events) >= 2,
            drawdown=drawdown,
            recovery=timeline.recovery,
        )

    def segment(
        self,
        dataset_id: str,
        feature_version: str,
        lifecycle_version: str,
        artist_id: str,
        window: AnalysisWindow,
        cutoff: date,
        metric: ActivityMetric,
        mode: AnalysisMode,
    ) -> tuple[list[Regime], list[ChangePoint]]:
        timeline = self.cached_timeline(
            dataset_id, feature_version, lifecycle_version, artist_id, window, cutoff, metric
        )
        with self.telemetry.time("lifecycle_segmentation"):
            return regimes_and_changes(
                timeline.series, timeline.changes, artist_id, metric, cutoff, mode, self.config
            )

    def segments(
        self,
        artist_id: str,
        window: AnalysisWindow,
        cutoff: date,
        metric: ActivityMetric,
        mode: AnalysisMode,
    ) -> tuple[list[Regime], list[ChangePoint]]:
        return self.cached_segments(
            self.dataset.summary.provenance.dataset_id,
            FEATURE_VERSION,
            VERSION,
            artist_id,
            window,
            cutoff,
            metric,
            mode,
        )

    def cache_summary(self) -> dict[str, CacheSummary]:
        summary = {}
        for key, stats in (
            ("lifecycle", self.cached_timeline.cache_info()),
            ("lifecycle_segments", self.cached_segments.cache_info()),
        ):
            total = stats.hits + stats.misses
            summary[key] = CacheSummary(
                hits=stats.hits,
                misses=stats.misses,
                hit_rate=stats.hits / total if total else None,
                entries=stats.currsize,
                capacity=stats.maxsize,
            )
        return summary
