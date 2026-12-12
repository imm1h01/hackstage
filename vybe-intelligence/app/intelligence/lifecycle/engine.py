from dataclasses import dataclass
from datetime import date

import numpy as np

from app.intelligence.lifecycle.changes import sequential_changes
from app.intelligence.lifecycle.config import DEFAULT, LifecycleConfig
from app.intelligence.lifecycle.events import PeakTracker, ViralTracker, describe_viral
from app.intelligence.lifecycle.preprocessing import Series, finite, median_or_none
from app.intelligence.lifecycle.recovery import DrawdownTracker, RecoveryTracker
from app.intelligence.lifecycle.states import StateTracker, classify
from app.intelligence.lifecycle.trend import prepare_trends, trailing
from app.schemas.lifecycle import (
    ActivityMetric,
    ActivityPoint,
    ChangePoint,
    Coverage,
    Drawdown,
    LifecyclePoint,
    Peak,
    Recovery,
    Transition,
    TrendEvidence,
    ViralEvent,
)


@dataclass(frozen=True)
class Timeline:
    series: Series
    points: list[LifecyclePoint]
    transitions: list[Transition]
    changes: list[ChangePoint]
    events: list[ViralEvent]
    peaks: list[Peak]
    candidate_peak: Peak | None
    drawdown: Drawdown
    recovery: Recovery | None
    running_max_date: date | None
    running_max_activity: float | None

    def at(self, day: date, window: int) -> LifecyclePoint:
        if not self.series.has_observed_dates:
            return self.points[0].model_copy(update={"date": day})
        offset = (day - self.series.dates[0]).days
        if 0 <= offset < len(self.points):
            return self.points[offset]
        if offset >= len(self.points):
            last = self.points[-1]
            return last.model_copy(
                update={
                    "date": day,
                    "days_in_current_state": last.days_in_current_state + (day - last.date).days,
                }
            )
        return before_observed(day, window)


def before_observed(day: date, window: int) -> LifecyclePoint:
    return LifecyclePoint(
        date=day,
        current_state="insufficient_data",
        candidate_state="insufficient_data",
        previous_state=None,
        state_entry_date=None,
        state_confirmation_date=None,
        days_in_current_state=0,
        left_censored=True,
        trend_direction="insufficient",
        trend_strength=None,
        trend_velocity=None,
        trend_acceleration=None,
        activity=ActivityPoint(
            observed_value=None, trailing_mean_7=None, trailing_median_7=None, ewma_7=None
        ),
        evidence=TrendEvidence(
            short_slope=None,
            medium_slope=None,
            long_slope=None,
            acceleration=None,
            divergence=None,
            growth_pct=None,
            residual_dispersion=None,
            raw_residual_dispersion=None,
            positive_persistence=None,
            negative_persistence=None,
            consistency=None,
        ),
        data_quality=Coverage(
            status="unavailable",
            expected=window,
            observed=0,
            missing=window,
            invalid=0,
            duplicate_dates=0,
        ),
        rationale="The requested date precedes available activity.",
        warnings=["before_observed_history"],
    )


def build_timeline(
    series: Series,
    artist_id: str,
    metric: ActivityMetric,
    window: int,
    config: LifecycleConfig = DEFAULT,
    *,
    changes: list[ChangePoint] | None = None,
) -> Timeline:
    """Make one forward pass. Later detections never alter completed points."""
    state, viral, peak = StateTracker(), ViralTracker(), PeakTracker()
    drawdown, recovery_tracker = DrawdownTracker(), RecoveryTracker()
    trends = prepare_trends(series.raw, series.median, window, config.level_floor)
    points = []
    recovery = None
    for index, day in enumerate(series.dates):
        activity = series.activity(index)
        coverage = series.coverage(index, window, config.coverage_fraction)
        evidence = trends.at(index)
        z = viral.update(series, index, config)
        peak.update(series, index, config)
        level = activity.trailing_median_7
        drawdown_result = drawdown.update(day, level, evidence.negative_persistence)
        recovery = recovery_tracker.update(
            day, level if coverage.status != "unavailable" else None, drawdown, evidence, config
        )
        recent_peak = peak.confirmed[-1].confirmation_date if peak.confirmed else None
        candidate = classify(
            evidence,
            coverage,
            state.current,
            level,
            median_or_none(trailing(series.raw, index - 7, 14), 11),
            viral=viral.active is not None and index - viral.active.onset < config.viral_state_days,
            peak=recent_peak is not None and (day - recent_peak).days <= 4,
            recovery=recovery is not None and recovery.status == "confirmed",
            config=config,
        )
        # A peak or recovery has already accumulated the required post-event observations.
        strong = candidate in {"peak", "recovery"} or (
            candidate == "viral" and z is not None and z >= config.viral_override_z
        )
        points.append(
            state.update(
                day,
                candidate,
                evidence,
                coverage,
                activity,
                metric,
                config,
                strong_event=strong,
            )
        )

    if changes is None:
        changes = sequential_changes(series, artist_id, metric, config)
    if not series.has_observed_dates:
        points = [before_observed(series.dates[0], window)]
    indices = np.flatnonzero(np.isfinite(series.raw))
    running_max = int(np.nanargmax(series.raw)) if len(indices) else None
    return Timeline(
        series,
        points,
        state.transitions,
        changes,
        describe_viral(series, viral, changes, config),
        peak.confirmed,
        peak.candidate,
        drawdown_result,
        recovery,
        series.dates[running_max] if running_max is not None else None,
        finite(series.raw[running_max]) if running_max is not None else None,
    )
