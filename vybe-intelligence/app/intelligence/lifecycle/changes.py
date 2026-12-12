from datetime import date
from math import ceil

import numpy as np

from app.intelligence.features.statistics import robust_sigma
from app.intelligence.lifecycle.config import LifecycleConfig
from app.intelligence.lifecycle.preprocessing import Series, median_or_none, valid_values
from app.intelligence.lifecycle.trend import robust_fit
from app.schemas.lifecycle import ActivityMetric, AnalysisMode, ChangePoint, Regime

MIN_SEGMENT = 14
SEQUENTIAL_PRE = 14
SEQUENTIAL_POST = 7
COOLDOWN = 21


def sequential_changes(
    series: Series, artist_id: str, metric: ActivityMetric, config: LifecycleConfig
) -> list[ChangePoint]:
    """Test adjacent causal windows for a persistent robust level break."""
    events = []
    last_detection = -COOLDOWN
    for index in range(SEQUENTIAL_PRE + SEQUENTIAL_POST - 1, len(series.raw)):
        if index - last_detection < COOLDOWN or not np.isfinite(series.raw[index]):
            continue
        boundary = index - SEQUENTIAL_POST + 1
        past = series.raw[boundary - SEQUENTIAL_PRE : boundary]
        recent = series.raw[boundary : index + 1]
        before, after = valid_values(past), valid_values(recent)
        if len(before) < 11 or len(after) < 6:
            continue
        former, latter = float(np.median(before)), float(np.median(after))
        delta = latter - former
        scale = max(config.level_floor, 0.05 * former, robust_sigma(before))
        fractional = delta / max(config.level_floor, former)
        if abs(fractional) < config.change_fraction or abs(delta) / scale < config.change_z:
            continue
        direction = 1 if delta > 0 else -1
        agreement = float(np.mean(direction * (after - former) >= 0.65 * abs(delta)))
        # A slow drift can change both medians. Require a localized, coherent level change.
        left_edge = median_or_none(past[-3:], 2)
        right_edge = median_or_none(recent[:3], 2)
        first = median_or_none(past[:7], 5)
        if left_edge is None or right_edge is None or first is None:
            continue
        jump = direction * (right_edge - left_edge)
        if (
            agreement < 0.80
            or jump < 0.50 * abs(delta)
            or abs(left_edge - first) > 0.65 * abs(delta)
        ):
            continue
        onset, detected = series.dates[boundary], series.dates[index]
        events.append(
            ChangePoint(
                id=f"sequential-{onset}",
                artist_id=artist_id,
                estimated_change_date=onset,
                detection_date=detected,
                method="sequential_robust_level_shift_v1",
                metric=metric,
                previous_baseline=former,
                subsequent_baseline=latter,
                magnitude_pct=100 * fractional,
                direction="increase" if delta > 0 else "decrease",
                evidence={
                    "robust_level_delta": abs(delta) / scale,
                    "post_agreement": agreement,
                    "boundary_jump": jump,
                    "pre_observations": len(before),
                    "post_observations": len(after),
                },
                analysis_mode="point_in_time",
                data_quality="sufficient" if len(before) == 14 and len(after) == 7 else "limited",
            )
        )
        last_detection = index
    return events


def retrospective_bounds(series: Series, config: LifecycleConfig) -> list[int]:
    """Exact penalized segment means on log trailing medians with bounded minimum lengths."""
    observed_dates = np.flatnonzero(np.isfinite(series.raw))
    size = int(observed_dates[-1]) + 1 if len(observed_dates) else 0
    if size < MIN_SEGMENT:
        return []
    log_level = np.log1p(series.median / config.level_floor)
    good = np.isfinite(log_level)
    level = np.where(good, log_level, 0)
    counts = np.r_[0, np.cumsum(good)]
    raw_counts = np.r_[0, np.cumsum(np.isfinite(series.raw))]
    sums = np.r_[0.0, np.cumsum(level)]
    squares = np.r_[0.0, np.cumsum(level * level)]
    costs = np.full(size + 1, np.inf)
    parents = np.full(size + 1, -1, dtype=int)
    costs[0] = -config.regime_penalty
    for end in range(MIN_SEGMENT, size + 1):
        starts = np.arange(end - MIN_SEGMENT + 1)
        length = end - starts
        observations = counts[end] - counts[starts]
        eligible = (
            np.isfinite(costs[starts])
            & (observations >= 10)
            & (raw_counts[end] - raw_counts[starts] >= np.ceil(config.coverage_fraction * length))
        )
        starts = starts[eligible]
        if not len(starts):
            continue
        loss = (
            squares[end]
            - squares[starts]
            - (sums[end] - sums[starts]) ** 2 / (counts[end] - counts[starts])
        )
        candidates = costs[starts] + np.maximum(loss, 0) + config.regime_penalty
        best = int(np.argmin(candidates))
        costs[end], parents[end] = candidates[best], starts[best]
    if parents[size] < 0:
        return []
    edges = [size]
    while edges[-1]:
        edges.append(int(parents[edges[-1]]))
    return list(reversed(edges))


def regimes_and_changes(
    series: Series,
    sequential: list[ChangePoint],
    artist_id: str,
    metric: ActivityMetric,
    as_of: date,
    mode: AnalysisMode,
    config: LifecycleConfig,
) -> tuple[list[Regime], list[ChangePoint]]:
    if mode == "retrospective":
        bounds = retrospective_bounds(series, config)
        changes = []
    else:
        positions = {day: index for index, day in enumerate(series.dates)}
        observed_dates = np.flatnonzero(np.isfinite(series.raw))
        end = int(observed_dates[-1]) + 1 if len(observed_dates) else 0
        bounds = [0, *(positions[event.detection_date] for event in sequential), end]
        changes = sequential

    segments = []
    last_level = None
    for start, end in zip(bounds, bounds[1:], strict=False):
        values = valid_values(series.raw[start:end])
        duration = end - start
        if duration < MIN_SEGMENT or len(values) < ceil(config.coverage_fraction * duration):
            last_level = None
            continue
        current_date = series.dates[start]
        level = float(np.median(values))
        if mode == "retrospective" and last_level is not None:
            delta = level - last_level
            changes.append(
                ChangePoint(
                    id=f"retrospective-{current_date}",
                    artist_id=artist_id,
                    estimated_change_date=current_date,
                    detection_date=as_of,
                    method="penalized_log_mean_v1",
                    metric=metric,
                    previous_baseline=last_level,
                    subsequent_baseline=level,
                    magnitude_pct=100 * delta / max(config.level_floor, last_level),
                    direction="increase" if delta >= 0 else "decrease",
                    evidence={
                        "segment_penalty": config.regime_penalty,
                        "min_segment_days": MIN_SEGMENT,
                    },
                    analysis_mode=mode,
                    data_quality="sufficient" if len(values) == duration else "limited",
                )
            )
        fit = robust_fit(np.log1p(series.median[start:end] / config.level_floor), 10)
        slope = fit[0] if fit else None
        dispersion = robust_sigma(np.log1p(values / config.level_floor))
        associated = [
            event
            for event in changes
            if (event.detection_date if mode == "point_in_time" else event.estimated_change_date)
            == current_date
        ]
        ratio = (
            (level - last_level) / max(last_level, config.level_floor)
            if last_level is not None
            else 0
        )
        classification = (
            "positive_growth"
            if slope is not None and slope >= config.rising_slope
            else "negative_growth"
            if slope is not None and slope < -config.flat_slope
            else "high_volatility"
            if dispersion > 0.25
            else "elevated_activity"
            if ratio >= config.change_fraction
            else "reduced_activity"
            if ratio <= -config.change_fraction
            else "stable"
        )
        half = duration // 2
        former = median_or_none(series.raw[start : start + half])
        latter = median_or_none(series.raw[end - half : end])
        growth = (
            100 * (latter - former) / max(former, config.level_floor)
            if former is not None and latter is not None
            else None
        )
        segments.append(
            Regime(
                start_date=current_date,
                end_date=series.dates[end - 1],
                duration_days=duration,
                observation_count=len(values),
                mean_activity=float(np.mean(values)),
                median_activity=level,
                trend_slope=slope,
                relative_growth_pct=growth,
                dispersion=dispersion,
                classification=classification,
                evidence={"coverage": len(values) / duration, "change_vs_previous_fraction": ratio},
                change_point_ids=[event.id for event in associated],
            )
        )
        last_level = level
    return segments, changes
