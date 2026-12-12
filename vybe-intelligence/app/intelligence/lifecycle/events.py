from dataclasses import dataclass, field
from math import log

import numpy as np

from app.intelligence.features.anomalies import MIN_BASELINE
from app.intelligence.features.statistics import robust_sigma
from app.intelligence.features.windows import BASELINE_DAYS
from app.intelligence.lifecycle.config import LifecycleConfig
from app.intelligence.lifecycle.preprocessing import Series, finite, median_or_none, valid_values
from app.intelligence.lifecycle.trend import trailing
from app.schemas.lifecycle import ChangePoint, Peak, ViralEvent


@dataclass(frozen=True)
class ViralSpan:
    onset: int
    end: int | None
    baseline: float
    z: float


@dataclass
class ViralTracker:
    active: ViralSpan | None = None
    closed: list[ViralSpan] = field(default_factory=list)
    quiet: int = 0

    def update(self, series: Series, index: int, config: LifecycleConfig) -> float | None:
        value = finite(series.raw[index])
        if self.active is not None:
            floor = max(config.level_floor, self.active.baseline) * config.viral_close_ratio
            self.quiet = self.quiet + 1 if value is not None and value < floor else 0
            if self.quiet >= 2:
                self.closed.append(
                    ViralSpan(
                        self.active.onset,
                        index - 2,
                        self.active.baseline,
                        self.active.z,
                    )
                )
                self.active = None
                self.quiet = 0
            return None
        if value is None:
            return None
        before = valid_values(trailing(series.raw, index - 1, BASELINE_DAYS))
        if len(before) < MIN_BASELINE:
            return None
        baseline = float(np.median(before))
        excess = value - baseline
        if (
            value < config.viral_ratio * max(config.level_floor, baseline)
            or excess < config.level_floor
            or excess < config.viral_z * max(1.0, 0.05 * baseline)
        ):
            return None
        # A bimodal baseline can have zero MAD. Give its middle-half spread a scale floor.
        q1, q3 = np.percentile(before, [25, 75])
        z = excess / max(robust_sigma(before), 1.0, 0.05 * baseline, (q3 - q1) / 2)
        if z >= config.viral_z:
            self.active = ViralSpan(index, None, baseline, z)
            return z
        return None


def decay_fit(post: np.ndarray, baseline: float, peak: float) -> tuple[float | None, ...]:
    """Fit observed positive excess when at least five consecutive days support decay."""
    excess = post[:14] - baseline
    stops = np.flatnonzero(~np.isfinite(excess) | (excess <= 0))
    if len(stops):
        excess = excess[: stops[0]]
    if len(excess) < 5 or peak <= baseline or excess[-1] > 0.8 * excess[0]:
        return None, None, None
    log_excess = np.log(excess)
    time = np.arange(1, len(log_excess) + 1)
    centered = time - np.mean(time)
    slope = float(np.dot(centered, log_excess) / np.dot(centered, centered))
    fitted = np.mean(log_excess) + slope * centered
    total = float(np.sum((log_excess - np.mean(log_excess)) ** 2))
    fit = 1 - float(np.sum((log_excess - fitted) ** 2)) / total if total > 0 else 0
    if slope >= 0 or fit < 0.70 or float(np.mean(np.diff(excess) < 0)) < 0.60:
        return None, None, None
    return slope, log(2) / -slope, fit


def describe_viral(
    series: Series, tracker: ViralTracker, changes: list[ChangePoint], config: LifecycleConfig
) -> list[ViralEvent]:
    result = []
    spans = tracker.closed + ([tracker.active] if tracker.active is not None else [])
    for position, event in enumerate(spans):
        end = event.end if event.end is not None else len(series.raw) - 1
        observed = series.raw[event.onset : end + 1]
        peak_index = event.onset + int(np.nanargmax(observed))
        peak = float(series.raw[peak_index])
        # Never fit the tail through another event.
        next_onset = spans[position + 1].onset if position + 1 < len(spans) else len(series.raw)
        post = series.raw[peak_index + 1 : min(peak_index + 15, next_onset)]
        last = median_or_none(post[-7:], 3)
        slope, half_life, fit = decay_fit(post, event.baseline, peak)
        threshold = max(config.level_floor, event.baseline) * config.viral_close_ratio
        elevated = int(np.sum(observed >= threshold))
        onset_date = series.dates[event.onset]
        structural = elevated >= 7 and any(
            change.direction == "increase"
            and -2 <= (change.estimated_change_date - onset_date).days <= 7
            and 0 <= (change.detection_date - onset_date).days <= 14
            for change in changes
        )
        kind = (
            "structural_growth"
            if structural
            else "sustained_elevation"
            if elevated >= 7
            else "isolated_spike"
            if elevated <= 1
            else "temporary_elevation"
        )
        result.append(
            ViralEvent(
                onset_date=onset_date,
                detection_date=onset_date,
                end_date=series.dates[end] if event.end is not None else None,
                peak_date=series.dates[peak_index],
                peak_activity=peak,
                baseline=event.baseline,
                peak_to_baseline_ratio=peak / event.baseline if event.baseline > 0 else None,
                initial_robust_z=event.z,
                duration_days=end - event.onset + 1,
                excess_activity=float(np.nansum(np.maximum(observed - event.baseline, 0))),
                observed_days_above_baseline=int(np.sum(observed > event.baseline)),
                status="closed" if event.end is not None else "ongoing",
                kind=kind,
                post_peak_observations=int(np.isfinite(post).sum()),
                observed_peak_decline_fraction=(peak - last) / peak
                if last is not None and peak > 0
                else None,
                retention_ratio=last / event.baseline
                if last is not None and event.baseline > 0
                else None,
                observed_decay_slope=slope,
                observed_half_life_days=half_life,
                fitted_decay_r_squared=fit,
            )
        )
    return result


@dataclass
class PeakTracker:
    candidate: Peak | None = None
    candidate_index: int = -1
    confirmed: list[Peak] = field(default_factory=list)

    def update(self, series: Series, index: int, config: LifecycleConfig) -> None:
        value = finite(series.raw[index])
        prior = valid_values(trailing(series.raw, index - 1, 7))
        if self.candidate is not None and value is not None:
            post = valid_values(series.raw[self.candidate_index + 1 : index + 1])
            if value > self.candidate.observed_value or index - self.candidate_index > 7:
                self.candidate = None
            elif len(post) >= 3:
                decline = (
                    self.candidate.observed_value - float(np.median(post))
                ) / self.candidate.observed_value
                if decline >= config.peak_decline:
                    self.confirmed.append(
                        self.candidate.model_copy(
                            update={
                                "confirmation_date": series.dates[index],
                                "subsequent_decline_fraction": decline,
                                "status": "confirmed",
                            }
                        )
                    )
                    self.candidate = None
        if value is None or self.candidate is not None or len(prior) < 5:
            return
        if self.confirmed and (series.dates[index] - self.confirmed[-1].peak_date).days < 7:
            return
        baseline = float(np.median(prior))
        prominence = value - baseline
        if value > float(np.max(prior)) and prominence >= config.peak_lift * max(
            config.level_floor, baseline
        ):
            self.candidate_index = index
            self.candidate = Peak(
                peak_date=series.dates[index],
                confirmation_date=None,
                observed_value=value,
                baseline=baseline,
                prominence=prominence,
                peak_to_baseline_ratio=value / baseline if baseline > 0 else None,
                subsequent_decline_fraction=None,
                status="candidate",
            )
