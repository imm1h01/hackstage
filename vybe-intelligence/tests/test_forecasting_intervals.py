from math import log

import numpy as np
import pytest

from app.intelligence.forecasting.intervals import (
    SCALE_FLOOR,
    conformal_quantile,
    empirical_coverage,
    interval_bounds,
    log_residuals,
    monotone_quantiles,
    residual_scale,
)


def test_conformal_quantile_uses_finite_sample_rank() -> None:
    residuals = np.arange(1.0, 10.0)
    assert conformal_quantile(residuals, 0.8) == 8.0
    assert conformal_quantile(residuals, 0.95) is None
    assert conformal_quantile(np.array([np.nan, 1.0, 2.0, 3.0, 4.0]), 0.5) == 3.0
    assert conformal_quantile(np.array([]), 0.8) is None
    with pytest.raises(ValueError):
        conformal_quantile(residuals, 80)


def test_step_quantiles_never_shrink_and_stay_unavailable_after_a_gap() -> None:
    assert monotone_quantiles([0.1, 0.05, 0.2, None, 0.3]) == [0.1, 0.1, 0.2, None, None]


def test_interval_arithmetic_contains_point_and_stays_nonnegative() -> None:
    point = np.array([100.0, 0.0, 5.0])
    quantile = np.array([log(2), 1.0, 5.0])
    lower, upper = interval_bounds(point, quantile)
    assert lower[0] == pytest.approx(np.expm1(np.log1p(100) - log(2)))
    assert upper[0] == pytest.approx(np.expm1(np.log1p(100) + log(2)))
    assert np.all(np.isfinite(lower)) and np.all(np.isfinite(upper))
    assert np.all(lower >= 0) and np.all(lower <= point) and np.all(point <= upper)
    assert lower[1] == 0.0


def test_residual_scale_floor_and_unavailable_volatility() -> None:
    assert residual_scale(0.001) == SCALE_FLOOR
    assert residual_scale(0.3) == 0.3
    assert residual_scale(float("nan")) is None


def test_log_residuals_and_coverage() -> None:
    assert log_residuals(np.array([9.0]), np.array([99.0]))[0] == pytest.approx(log(10))
    actual = np.array([1.0, 5.0, 10.0, 20.0])
    assert empirical_coverage(np.full(4, 2.0), np.full(4, 12.0), actual) == 0.5
