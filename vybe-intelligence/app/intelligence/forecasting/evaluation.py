from collections import Counter
from dataclasses import dataclass
from math import log, sqrt

import numpy as np

from app.intelligence.forecasting.baselines import Values
from app.intelligence.forecasting.config import FLAT_BAND, GROWTH_BLOCK_DAYS

type Direction = str


def mae(errors: Values) -> float:
    return float(np.mean(np.abs(errors)))


def rmse(errors: Values) -> float:
    return sqrt(float(np.mean(np.square(errors))))


def wape(predicted: Values, actual: Values) -> float | None:
    """Sum of absolute errors over the sum of absolute actuals. None for a zero denominator."""
    denominator = float(np.sum(np.abs(actual)))
    if denominator == 0:
        return None
    return float(np.sum(np.abs(predicted - actual))) / denominator


def mase_scale(history: Values) -> float | None:
    """In-sample mean absolute lag-1 naive error of the training series. None if constant."""
    changes = np.abs(np.diff(history))
    changes = changes[np.isfinite(changes)]
    if not len(changes):
        return None
    scale = float(np.mean(changes))
    return scale if scale > 0 else None


def block_mean(values: Values) -> float | None:
    valid = values[np.isfinite(values)]
    return float(np.mean(valid)) if len(valid) else None


def direction(change: float, band: float = FLAT_BAND) -> Direction:
    """Classify a relative change into up, flat or down with a symmetric log band."""
    threshold = log(1 + band)
    if change > threshold:
        return "up"
    if change < -threshold:
        return "down"
    return "flat"


def growth_change(baseline: float, future: float) -> float:
    """Log change between 7-day block means: log((1+future)/(1+baseline))."""
    return log1p_ratio(future, baseline)


def log1p_ratio(numerator: float, denominator: float) -> float:
    return float(np.log1p(numerator) - np.log1p(denominator))


@dataclass(frozen=True)
class SeriesForecast:
    """One artist forecast issued at one origin, compared with later observed values."""

    artist_id: str
    origin_index: int
    actual: Values
    predicted: Values
    baseline_mean: float
    scale: float | None

    @property
    def errors(self) -> Values:
        return self.predicted - self.actual

    def mase(self) -> float | None:
        return None if self.scale is None else mae(self.errors) / self.scale

    def directions(self) -> tuple[Direction, Direction]:
        future_actual = float(np.mean(self.actual[-GROWTH_BLOCK_DAYS:]))
        future_predicted = float(np.mean(self.predicted[-GROWTH_BLOCK_DAYS:]))
        return (
            direction(growth_change(self.baseline_mean, future_predicted)),
            direction(growth_change(self.baseline_mean, future_actual)),
        )


def summarize(forecasts: list[SeriesForecast]) -> dict[str, object]:
    """Pooled, volume-weighted and artist-level macro statistics over equal-length forecasts."""
    if not forecasts:
        return {"series": 0, "points": 0}
    predicted = np.concatenate([item.predicted for item in forecasts])
    actual = np.concatenate([item.actual for item in forecasts])
    errors = predicted - actual
    series_wape = [
        value for item in forecasts if (value := wape(item.predicted, item.actual)) is not None
    ]
    series_mase = [value for item in forecasts if (value := item.mase()) is not None]
    pairs = [item.directions() for item in forecasts]
    actual_classes = Counter(actual_class for _, actual_class in pairs)
    predicted_classes = Counter(predicted_class for predicted_class, _ in pairs)
    return {
        "series": len(forecasts),
        "points": int(len(errors)),
        "mae": mae(errors),
        "rmse": rmse(errors),
        "wape": wape(predicted, actual),
        "macro_wape": float(np.mean(series_wape)) if series_wape else None,
        "mase": float(np.mean(series_mase)) if series_mase else None,
        "median_mase": float(np.median(series_mase)) if series_mase else None,
        "mase_series": len(series_mase),
        "bias": float(np.mean(errors)),
        "percentage_bias": float(np.sum(errors) / np.sum(np.abs(actual)))
        if np.sum(np.abs(actual))
        else None,
        "directional_accuracy": sum(p == a for p, a in pairs) / len(pairs),
        "actual_direction_counts": {
            key: actual_classes.get(key, 0) for key in ("up", "flat", "down")
        },
        "predicted_direction_counts": {
            key: predicted_classes.get(key, 0) for key in ("up", "flat", "down")
        },
        "always_flat_directional_accuracy": actual_classes.get("flat", 0) / len(pairs),
    }
