from math import log

import numpy as np
from numpy.typing import NDArray

from app.intelligence.forecasting.config import SEASONAL_PERIOD

type Values = NDArray[np.float64]

MOVING_AVERAGE_DAYS = 7
MOVING_AVERAGE_MINIMUM = 4
TREND_DAYS = 28
TREND_MINIMUM = 14
TREND_DAMPING = 0.97
TREND_ANCHOR_LAG = 3
TREND_MAX_LOG_CHANGE = log(3)


class ModelFailure(Exception):
    """A model cannot produce a valid forecast. The reason is a stable machine-readable code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def validated(path: Values) -> Values:
    if not np.all(np.isfinite(path)):
        raise ModelFailure("non_finite_forecast")
    return np.maximum(path, 0.0)


def naive_path(values: Values, steps: int) -> Values:
    """Repeat the latest valid observation."""
    valid = np.flatnonzero(np.isfinite(values))
    if not len(valid):
        raise ModelFailure("no_valid_observations")
    return validated(np.full(steps, values[valid[-1]], dtype=float))


def moving_average_path(values: Values, steps: int) -> Values:
    """Repeat the mean of the last 7 calendar days."""
    recent = values[-MOVING_AVERAGE_DAYS:]
    valid = recent[np.isfinite(recent)]
    if len(valid) < MOVING_AVERAGE_MINIMUM:
        raise ModelFailure("insufficient_recent_observations")
    return validated(np.full(steps, float(np.mean(valid))))


def seasonal_naive_path(values: Values, steps: int) -> Values:
    """Forecast day T+h with the observation at T+h-7k, where k=ceil(h/7)."""
    if len(values) < SEASONAL_PERIOD:
        raise ModelFailure("insufficient_history_for_seasonality")
    season = values[-SEASONAL_PERIOD:]
    if not np.all(np.isfinite(season)):
        raise ModelFailure("missing_observation_in_last_season")
    return validated(season[np.arange(steps) % SEASONAL_PERIOD].astype(float))


def damped_steps(steps: int, offset: int = TREND_ANCHOR_LAG) -> Values:
    """Sum of phi^i for i=1..(h+offset): the effective number of trend days at step h."""
    elapsed = np.arange(1, steps + 1) + offset
    return TREND_DAMPING * (1 - TREND_DAMPING**elapsed) / (1 - TREND_DAMPING)


def robust_trend_path(values: Values, steps: int) -> Values:
    """Extrapolate a damped Theil-Sen log1p slope from the 7-day mean, capped at 3x change."""
    window = np.log1p(values[-TREND_DAYS:])
    positions = np.flatnonzero(np.isfinite(window))
    recent = values[-MOVING_AVERAGE_DAYS:]
    recent = recent[np.isfinite(recent)]
    if len(positions) < TREND_MINIMUM or len(recent) < MOVING_AVERAGE_MINIMUM:
        raise ModelFailure("insufficient_trend_history")
    left, right = np.triu_indices(len(positions), k=1)
    observed = window[positions]
    slope = float(
        np.median((observed[right] - observed[left]) / (positions[right] - positions[left]))
    )
    anchor = float(np.log1p(np.mean(recent)))
    change = np.clip(slope * damped_steps(steps), -TREND_MAX_LOG_CHANGE, TREND_MAX_LOG_CHANGE)
    return validated(np.expm1(anchor + change))
