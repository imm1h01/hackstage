from dataclasses import dataclass
from datetime import date
from math import ceil

import numpy as np
import polars as pl
from numpy.typing import NDArray

from app.schemas.lifecycle import ActivityMetric, ActivityPoint, Coverage

type Values = NDArray[np.float64]


def finite(value: float) -> float | None:
    return float(value) if np.isfinite(value) else None


def valid_values(values: Values) -> Values:
    return values[np.isfinite(values)]


def median_or_none(values: Values, minimum: int = 1) -> float | None:
    valid = valid_values(values)
    return float(np.median(valid)) if len(valid) >= minimum else None


@dataclass(frozen=True)
class Series:
    dates: tuple[date, ...]
    raw: Values
    mean: Values
    median: Values
    ewma: Values
    invalid: NDArray[np.bool_]
    duplicates: NDArray[np.bool_]
    has_observed_dates: bool

    def activity(self, index: int) -> ActivityPoint:
        return ActivityPoint(
            observed_value=finite(self.raw[index]),
            trailing_mean_7=finite(self.mean[index]),
            trailing_median_7=finite(self.median[index]),
            ewma_7=finite(self.ewma[index]),
        )

    def coverage(self, index: int, window: int, required: float) -> Coverage:
        bounds = slice(max(0, index - window + 1), index + 1)
        observed = int(np.isfinite(self.raw[bounds]).sum())
        invalid = int(self.invalid[bounds].sum())
        duplicates = int(self.duplicates[bounds].sum())
        status = (
            "unavailable"
            if observed < max(7, ceil(window * required)) or finite(self.raw[index]) is None
            else "limited"
            if observed < window
            else "sufficient"
        )
        return Coverage(
            status=status,
            expected=window,
            observed=observed,
            invalid=invalid,
            missing=window - observed - invalid - duplicates,
            duplicate_dates=duplicates,
        )


def prepare_series(rows: pl.DataFrame, metric: ActivityMetric, cutoff: date) -> Series:
    """Align the observed prefix. Bound trailing empty days without truncating observations."""
    visible = rows.filter(pl.col("date") <= cutoff).select("date", metric).sort("date")
    first = visible["date"].min() if visible.height else cutoff
    last = visible["date"].max() if visible.height else cutoff
    last_ordinal = min(cutoff.toordinal(), last.toordinal() + 90)
    dates = tuple(date.fromordinal(day) for day in range(first.toordinal(), last_ordinal + 1))
    size = len(dates)
    raw = np.full(size, np.nan)
    invalid = np.zeros(size, dtype=bool)
    duplicates = np.zeros(size, dtype=bool)
    offsets = (visible["date"].to_numpy() - np.datetime64(first)).astype(int)
    unambiguous = ~visible["date"].is_duplicated().to_numpy()
    duplicates[offsets[~unambiguous]] = True
    source = visible[metric]
    numeric = source.cast(pl.Float64, strict=False).to_numpy()
    bad = (~np.isfinite(numeric) | (numeric < 0)) & ~source.is_null().to_numpy() & unambiguous
    invalid[offsets[bad]] = True
    usable = np.isfinite(numeric) & (numeric >= 0) & unambiguous
    raw[offsets[usable]] = numeric[usable]

    mean, medians, ewma = (np.full(size, np.nan) for _ in range(3))
    previous = None
    for index, value in enumerate(raw):
        if not np.isfinite(value):
            previous = None
            continue
        observed = valid_values(raw[max(0, index - 6) : index + 1])
        if len(observed) >= 5:
            mean[index] = np.mean(observed)
            medians[index] = np.median(observed)
        previous = float(value) if previous is None else 0.25 * value + 0.75 * previous
        ewma[index] = previous
    return Series(dates, raw, mean, medians, ewma, invalid, duplicates, bool(visible.height))
