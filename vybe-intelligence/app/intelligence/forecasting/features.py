import warnings
from collections.abc import Callable
from math import nan

import numpy as np
from numpy.typing import NDArray

from app.intelligence.forecasting.config import SEASONAL_PERIOD
from app.intelligence.lifecycle.trend import trailing_slopes, windows
from app.schemas.features import Feature
from app.schemas.lifecycle import LifecyclePoint

type Values = NDArray[np.float64]
type Indices = NDArray[np.int64]

LAGS = (1, 2, 3, 7, 14, 28)
SERIES_FEATURES = (
    "log_level",
    *(f"lag_{lag}" for lag in LAGS),
    "mean_14",
    "mean_28",
    "previous_week_mean",
    "growth_7",
    "growth_14",
    "growth_28",
    "volatility_7",
    "volatility_28",
    "robust_dispersion_28",
    "min_28",
    "max_28",
    "slope_14",
    "slope_28",
    "drawdown",
)
TREND_DNA_FEATURES = (
    "momentum",
    "acceleration",
    "consistency",
    "virality",
    "engagement_quality",
    "audience_loyalty_proxy",
    "growth_sustainability",
    "trend_persistence",
    "anomaly_score",
)
LIFECYCLE_STATES = (
    "emerging",
    "rising",
    "accelerating",
    "viral",
    "peak",
    "stable",
    "declining",
    "recovery",
    "dormant",
    "uncertain",
)
LIFECYCLE_EVIDENCE = (
    "short_slope",
    "medium_slope",
    "long_slope",
    "acceleration",
    "growth_pct",
    "residual_dispersion",
    "positive_persistence",
    "negative_persistence",
)
CONTEXT_FEATURES = (
    *(f"dna_{name}" for name in TREND_DNA_FEATURES),
    *(f"state_{name}" for name in LIFECYCLE_STATES),
    "lifecycle_candidate_differs",
    "lifecycle_days_in_state",
    *(f"lifecycle_{name}" for name in LIFECYCLE_EVIDENCE),
)
ORIGIN_FEATURES = (*SERIES_FEATURES, *CONTEXT_FEATURES)
STEP_FEATURES = ("step", "target_weekday", "seasonal_lag")
FEATURE_NAMES = (*ORIGIN_FEATURES, *STEP_FEATURES)


def shift(values: Values, days: int) -> Values:
    shifted = np.full(len(values), nan)
    if days < len(values):
        shifted[days:] = values[: len(values) - days]
    return shifted


def rolling(
    values: Values, days: int, minimum: int, reducer: Callable[[NDArray[np.float64]], Values]
) -> Values:
    """Apply a trailing calendar window that ends at each index. Never centered."""
    data = windows(values, days)
    counts = np.isfinite(data).sum(axis=1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        result = reducer(data)
    return np.where(counts >= minimum, result, nan)


def robust_dispersion(data: NDArray[np.float64]) -> Values:
    centers = np.nanmedian(data, axis=1)
    return 1.4826 * np.nanmedian(np.abs(data - centers[:, None]), axis=1)


def series_features(values: Values) -> dict[str, Values]:
    """Point-in-time features of one daily series. Index t reads values[:t+1] only."""
    values = np.asarray(values, dtype=float)
    logs = np.log1p(values)
    mean_7 = rolling(values, 7, 4, lambda data: np.nanmean(data, axis=1))
    level = np.log1p(mean_7)
    changes = np.concatenate(([nan], np.diff(logs)))

    def relative(series: Values) -> Values:
        return np.log1p(series) - level

    features = {"log_level": level}
    for lag in LAGS:
        features[f"lag_{lag}"] = relative(shift(values, lag - 1))
    features["mean_14"] = relative(rolling(values, 14, 10, lambda data: np.nanmean(data, axis=1)))
    features["mean_28"] = relative(rolling(values, 28, 20, lambda data: np.nanmean(data, axis=1)))
    features["previous_week_mean"] = relative(shift(mean_7, 7))
    for days in (7, 14, 28):
        features[f"growth_{days}"] = level - shift(level, days)
    features["volatility_7"] = rolling(changes, 7, 5, lambda data: np.nanstd(data, axis=1))
    features["volatility_28"] = rolling(changes, 28, 20, lambda data: np.nanstd(data, axis=1))
    features["robust_dispersion_28"] = rolling(changes, 28, 20, robust_dispersion)
    features["min_28"] = relative(rolling(values, 28, 20, lambda data: np.nanmin(data, axis=1)))
    features["max_28"] = relative(rolling(values, 28, 20, lambda data: np.nanmax(data, axis=1)))
    features["slope_14"] = trailing_slopes(windows(logs, 14), 10)
    features["slope_28"] = trailing_slopes(windows(logs, 28), 20)
    features["drawdown"] = level - np.fmax.accumulate(level)
    return features


def trend_dna_context(features: list[Feature]) -> dict[str, float]:
    values = {feature.name: feature.raw_value for feature in features}
    return {
        f"dna_{name}": nan if values.get(name) is None else float(values[name])
        for name in TREND_DNA_FEATURES
    }


def lifecycle_context(point: LifecyclePoint) -> dict[str, float]:
    evidence = point.evidence.model_dump()
    context = {f"state_{state}": float(point.current_state == state) for state in LIFECYCLE_STATES}
    context["lifecycle_candidate_differs"] = float(point.candidate_state != point.current_state)
    context["lifecycle_days_in_state"] = (
        nan if point.current_state == "insufficient_data" else float(point.days_in_current_state)
    )
    for name in LIFECYCLE_EVIDENCE:
        value = evidence[name]
        context[f"lifecycle_{name}"] = nan if value is None else float(value)
    return context


def empty_table(length: int, values: Values) -> dict[str, Values]:
    table = series_features(values[:length])
    for name in CONTEXT_FEATURES:
        table[name] = np.full(length, nan)
    return table


def set_context(table: dict[str, Values], index: int, context: dict[str, float]) -> None:
    for name in CONTEXT_FEATURES:
        table[name][index] = context[name]


def design_matrix(
    table: dict[str, Values],
    values: Values,
    first_ordinal: int,
    origins: Indices,
    steps: Indices,
) -> NDArray[np.float32]:
    """Build one direct-forecast row per origin and step. Step features read values <= origin."""
    origin = np.repeat(origins, len(steps))
    step = np.tile(steps, len(origins))
    columns = [table[name][origin] for name in ORIGIN_FEATURES]
    weekday = (first_ordinal + origin + step - 1) % 7
    seasonal = origin + step - SEASONAL_PERIOD * np.ceil(step / SEASONAL_PERIOD).astype(np.int64)
    if np.any(seasonal > origin):
        raise AssertionError("Seasonal lag must not read beyond the forecast origin")
    available = seasonal >= 0
    with np.errstate(invalid="ignore"):
        seasonal_lag = np.where(
            available,
            np.log1p(values[np.where(available, seasonal, 0)]) - table["log_level"][origin],
            nan,
        )
    columns.extend((step.astype(float), weekday.astype(float), seasonal_lag))
    return np.column_stack(columns).astype(np.float32)
