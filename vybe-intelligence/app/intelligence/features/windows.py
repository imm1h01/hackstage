from dataclasses import dataclass
from datetime import date
from math import ceil

import numpy as np
import polars as pl
from numpy.typing import NDArray

from app.schemas.features import AnalysisWindow, MetricQuality

type Values = NDArray[np.float64]
METRICS = ("streams", "listeners", "saves")
BASELINE_DAYS = 28


def minimum_valid(days: int, floor: int = 1) -> int:
    """Require 75 percent calendar coverage and an optional sample floor."""
    return max(floor, ceil(0.75 * days))


def comparison_halves(values: Values) -> tuple[Values, Values]:
    """Compare equal elapsed periods, omitting the center of an odd window."""
    half = len(values) // 2
    return values[:half], values[-half:]


@dataclass(frozen=True)
class Window:
    start: date
    history_start: date
    values: dict[str, Values]
    metrics: dict[str, MetricQuality]
    observed_days: int

    def recent(self, metric: str, days: AnalysisWindow) -> Values:
        return self.values[metric][-days:]


def prepare_window(
    rows: pl.DataFrame,
    as_of: date,
    days: AnalysisWindow,
    channels: tuple[str, ...],
) -> Window:
    """Align the past on a calendar grid. NaN marks unusable values internally."""
    start_ordinal = as_of.toordinal() - days + 1
    start = date.fromordinal(max(1, start_ordinal))
    history_ordinal = start_ordinal - BASELINE_DAYS
    history_start = date.fromordinal(max(1, history_ordinal))
    if "date" in rows.columns:
        rows = rows.filter(pl.col("date").is_between(history_start, as_of)).sort("date")
        # Ambiguous duplicate days have no unique observation.
        rows = rows.filter(~pl.col("date").is_duplicated())
        offsets = (
            (rows["date"].to_numpy() - np.datetime64(history_start)).astype(int)
            + history_start.toordinal()
            - history_ordinal
        )
    else:
        offsets = np.array([], dtype=int)

    size = int(days) + BASELINE_DAYS
    values: dict[str, Values] = {}
    invalid = {}
    for metric in dict.fromkeys((*METRICS, *channels)):
        values[metric] = np.full(size, np.nan)
        invalid[metric] = np.zeros(size, dtype=bool)
        if metric not in rows.columns:
            continue
        source = rows[metric]
        numeric = source.cast(pl.Float64, strict=False).to_numpy()
        bad = (~np.isfinite(numeric) | (numeric < 0)) & ~source.is_null().to_numpy()
        invalid[metric][offsets] = bad
        values[metric][offsets] = np.where(bad, np.nan, numeric)

    for numerator, denominator in (("listeners", "streams"), ("saves", "listeners")):
        bad = values[numerator] > values[denominator]
        values[numerator][bad] = np.nan
        invalid[numerator] |= bad

    quality = {}
    for metric, series in values.items():
        recent = series[-days:]
        valid = recent[np.isfinite(recent)]
        invalid_count = int(np.count_nonzero(invalid[metric][-days:]))
        quality[metric] = MetricQuality(
            valid=len(valid),
            missing=int(days) - len(valid) - invalid_count,
            invalid=invalid_count,
            constant=len(valid) >= 2 and bool(np.all(valid == valid[0])),
        )
    return Window(
        start, history_start, values, quality, int(np.count_nonzero(offsets >= BASELINE_DAYS))
    )
