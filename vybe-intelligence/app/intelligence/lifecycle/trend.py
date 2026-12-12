from dataclasses import dataclass
from functools import lru_cache
from math import ceil, exp

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray

from app.intelligence.features.statistics import robust_sigma
from app.intelligence.lifecycle.preprocessing import Values, finite
from app.schemas.lifecycle import TrendEvidence


@lru_cache(maxsize=96)
def pairs(length: int) -> tuple[NDArray[np.intp], NDArray[np.intp]]:
    return np.triu_indices(length, k=1)


def robust_fit(values: Values, minimum: int) -> tuple[float, float] | None:
    positions = np.flatnonzero(np.isfinite(values))
    if len(positions) < minimum:
        return None
    left, right = pairs(len(positions))
    observed = values[positions]
    slope = float(
        np.median((observed[right] - observed[left]) / (positions[right] - positions[left]))
    )
    dispersion = robust_sigma(observed - slope * positions)
    return slope, dispersion


def trailing(values: Values, index: int, size: int) -> Values:
    return values[max(0, index - size + 1) : index + 1] if index >= 0 else values[:0]


def windows(values: Values, length: int) -> NDArray[np.float64]:
    return sliding_window_view(np.pad(values, (length - 1, 0), constant_values=np.nan), length)


def row_medians(values: NDArray[np.float64], counts: NDArray[np.intp]) -> Values:
    """Median of valid values in each trailing window. NaNs sort after the valid prefix."""
    data = np.sort(values, axis=1)
    index = np.arange(len(data))
    low, high = np.maximum(0, (counts - 1) // 2), counts // 2
    return (data[index, low] + data[index, high]) / 2


def trailing_slopes(data: NDArray[np.float64], minimum: int) -> Values:
    left, right = pairs(data.shape[1])
    counts = np.isfinite(data).sum(axis=1)
    slopes = row_medians(
        (data[:, right] - data[:, left]) / (right - left), counts * (counts - 1) // 2
    )
    return np.where(counts >= minimum, slopes, np.nan)


def trailing_dispersion(data: NDArray[np.float64], slopes: Values) -> Values:
    residuals = data - slopes[:, None] * np.arange(data.shape[1])
    counts = np.isfinite(residuals).sum(axis=1)
    centers = row_medians(residuals, counts)
    return np.where(
        counts >= 10, 1.4826 * row_medians(np.abs(residuals - centers[:, None]), counts), np.nan
    )


@dataclass(frozen=True)
class TrendSeries:
    short: Values
    medium: Values
    long: Values
    recent_level: Values
    dispersion: Values
    raw_dispersion: Values
    positive: Values
    negative: Values
    floor: float

    def at(self, index: int) -> TrendEvidence:
        short, medium, long = self.short[index], self.medium[index], self.long[index]
        previous = self.short[index - 7] if index >= 7 else np.nan
        recent = self.recent_level[index]
        prior = self.recent_level[index - 7] if index >= 7 else np.nan
        dispersion = self.dispersion[index]
        return TrendEvidence(
            short_slope=finite(short),
            medium_slope=finite(medium),
            long_slope=finite(long),
            acceleration=finite((short - previous) / 7),
            divergence=finite(short - long),
            growth_pct=finite(100 * (recent - prior) / (prior + self.floor)),
            residual_dispersion=finite(dispersion),
            raw_residual_dispersion=finite(self.raw_dispersion[index]),
            positive_persistence=finite(self.positive[index]),
            negative_persistence=finite(self.negative[index]),
            consistency=finite(100 * exp(-dispersion / 0.15)),
        )


def prepare_trends(raw: Values, medians: Values, window: int, floor: float) -> TrendSeries:
    """Batch independent trailing fits. Each row still sees only its own historical prefix."""
    levels = np.log1p(medians / floor)
    medium_data = windows(levels, 14)
    short = trailing_slopes(windows(levels, 7), 5)
    medium = trailing_slopes(medium_data, 10)
    long = trailing_slopes(windows(levels, window), max(5, ceil(0.70 * window)))
    raw7 = windows(raw, 7)
    raw_counts = np.isfinite(raw7).sum(axis=1)
    recent = np.where(raw_counts >= 5, row_medians(raw7, raw_counts), np.nan)
    lag_delta = np.full(len(levels), np.nan)
    lag_delta[7:] = levels[7:] - levels[:-7]
    deltas = windows(lag_delta, 14)
    counts = np.isfinite(deltas).sum(axis=1)
    positive = np.where(counts >= 5, (deltas > 0.01).sum(axis=1) / np.maximum(counts, 1), np.nan)
    negative = np.where(counts >= 5, (deltas < -0.01).sum(axis=1) / np.maximum(counts, 1), np.nan)
    return TrendSeries(
        short,
        medium,
        long,
        recent,
        trailing_dispersion(medium_data, medium),
        trailing_dispersion(windows(np.log1p(raw / floor), 14), medium),
        positive,
        negative,
        floor,
    )
