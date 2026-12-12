from math import ceil, log

import numpy as np
import pytest

from app.intelligence.forecasting.baselines import (
    ModelFailure,
    damped_steps,
    moving_average_path,
    naive_path,
    robust_trend_path,
    seasonal_naive_path,
    validated,
)


def test_naive_repeats_latest_valid_observation() -> None:
    path = naive_path(np.array([5.0, 7.0, 9.0, np.nan]), 30)
    assert path.shape == (30,)
    assert np.all(path == 9.0)
    with pytest.raises(ModelFailure, match="no_valid_observations"):
        naive_path(np.array([np.nan, np.nan]), 7)


def test_moving_average_uses_last_seven_calendar_days() -> None:
    values = np.array([1000.0] * 10 + [10, 20, 30, 40, np.nan, np.nan, np.nan])
    assert np.allclose(moving_average_path(values, 14), 25.0)
    with pytest.raises(ModelFailure, match="insufficient_recent_observations"):
        moving_average_path(np.array([1.0, 2.0, 3.0, np.nan, np.nan, np.nan, np.nan]), 7)


def test_seasonal_naive_aligns_each_step_with_the_same_weekday() -> None:
    values = np.arange(1.0, 22.0)
    path = seasonal_naive_path(values, 30)
    origin = len(values) - 1
    for step in range(1, 31):
        source = origin + step - 7 * ceil(step / 7)
        assert source <= origin
        assert path[step - 1] == values[source]
    assert path[0] == values[-7] and path[6] == values[-1] and path[7] == values[-7]
    with pytest.raises(ModelFailure, match="missing_observation_in_last_season"):
        seasonal_naive_path(np.array([1.0] * 10 + [np.nan] + [1.0] * 3), 7)
    with pytest.raises(ModelFailure, match="insufficient_history_for_seasonality"):
        seasonal_naive_path(np.ones(6), 7)


def test_robust_trend_is_flat_for_constant_and_damped_for_growth() -> None:
    assert np.allclose(robust_trend_path(np.full(40, 500.0), 30), 500.0)
    days = np.arange(60)
    growth = 200 * np.exp(0.02 * days)
    path = robust_trend_path(growth, 30)
    increments = np.diff(np.log1p(path))
    assert np.all(increments > 0)
    assert np.all(np.diff(increments) < 0), "damping must shrink daily log increments"


def test_robust_trend_caps_explosive_and_negative_extrapolation() -> None:
    explosive = 100 * np.exp(0.3 * np.arange(40))
    anchor = np.log1p(np.mean(explosive[-7:]))
    assert np.max(robust_trend_path(explosive, 30)) <= np.expm1(anchor + log(3)) * (1 + 1e-9)
    collapsing = np.maximum(5000 - 180 * np.arange(28), 1.0)
    path = robust_trend_path(collapsing, 30)
    assert np.all(path >= 0) and np.all(np.isfinite(path))
    assert damped_steps(1)[0] == pytest.approx(sum(0.97**i for i in range(1, 5)))


def test_validated_rejects_non_finite_and_clips_at_zero() -> None:
    assert np.array_equal(validated(np.array([-2.0, 3.0])), np.array([0.0, 3.0]))
    with pytest.raises(ModelFailure, match="non_finite_forecast"):
        validated(np.array([1.0, np.inf]))
