from datetime import date, timedelta
from math import ceil

import numpy as np

from app.intelligence.forecasting.features import (
    FEATURE_NAMES,
    SERIES_FEATURES,
    design_matrix,
    empty_table,
    series_features,
)
from app.intelligence.forecasting.store import (
    STEPS,
    ArtistHistory,
    FeatureStore,
    training_design,
)

START = date(2025, 1, 1)


def noisy(days: int = 120, seed: int = 3) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 1000 * rng.lognormal(0, 0.2, days) * np.linspace(1, 2, days)


def test_series_features_use_only_trailing_observations() -> None:
    values = noisy()
    full = series_features(values)
    poisoned = values.copy()
    poisoned[61:] = 1e9
    after_poison = series_features(poisoned)
    for cutoff in (5, 27, 60, 119):
        truncated = series_features(values[: cutoff + 1])
        for name in SERIES_FEATURES:
            np.testing.assert_array_equal(full[name][: cutoff + 1], truncated[name], err_msg=name)
    for name in SERIES_FEATURES:
        np.testing.assert_array_equal(full[name][:61], after_poison[name][:61], err_msg=name)


def test_lag_level_and_window_definitions() -> None:
    values = np.arange(1.0, 41.0)
    features = series_features(values)
    t = 39
    level = np.log1p(np.mean(values[33:40]))
    assert features["log_level"][t] == level
    assert features["lag_1"][t] == np.log1p(values[39]) - level
    assert features["lag_7"][t] == np.log1p(values[33]) - level
    assert features["lag_28"][t] == np.log1p(values[12]) - level
    assert np.isclose(features["mean_28"][t], np.log1p(np.mean(values[12:40])) - level)
    assert np.isclose(features["growth_7"][t], level - np.log1p(np.mean(values[26:33])))
    assert np.isclose(features["previous_week_mean"][t], np.log1p(np.mean(values[26:33])) - level)
    assert features["drawdown"][t] == 0.0
    declining = series_features(values[::-1].copy())
    assert declining["drawdown"][t] < 0
    assert np.isnan(features["lag_28"][26]) and np.isfinite(features["lag_28"][27])


def test_design_rows_read_nothing_after_the_origin() -> None:
    values = noisy(80)
    origin = 60
    first = design_matrix(
        empty_table(80, values), values, START.toordinal(), np.array([origin]), STEPS
    )
    poisoned = values.copy()
    poisoned[origin + 1 :] = np.nan
    second = design_matrix(
        empty_table(80, poisoned), poisoned, START.toordinal(), np.array([origin]), STEPS
    )
    np.testing.assert_array_equal(first, second)
    weekday = first[:, FEATURE_NAMES.index("target_weekday")]
    seasonal = first[:, FEATURE_NAMES.index("seasonal_lag")]
    level = series_features(values)["log_level"][origin]
    for step in STEPS:
        target_day = START + timedelta(days=int(origin + step))
        assert weekday[step - 1] == target_day.weekday()
        source = origin + step - 7 * ceil(step / 7)
        assert np.isclose(seasonal[step - 1], np.log1p(values[source]) - level, atol=1e-5)


def test_training_targets_are_purged_after_the_cutoff() -> None:
    values = noisy(100)
    table = empty_table(100, values)
    store = FeatureStore(
        "fixture",
        START,
        START + timedelta(days=99),
        ("streams",),
        (ArtistHistory("a", {"streams": values}, {"streams": table}),),
    )
    design = training_design(store, "streams")
    assert np.any(design.origin + design.step > 70)
    features, target = design.through(70)
    keep = design.origin + design.step <= 70
    assert len(target) == int(keep.sum())
    expected = sum(1 for origin in range(27, 70) for step in range(1, 31) if origin + step <= 70)
    assert len(target) == expected
    rows = np.flatnonzero(keep)
    origin, step = design.origin[rows], design.step[rows]
    np.testing.assert_allclose(
        target, np.log1p(values[origin + step]) - table["log_level"][origin], rtol=1e-12
    )
    assert features.shape == (expected, len(FEATURE_NAMES))
