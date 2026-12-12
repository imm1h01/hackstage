from math import log, sqrt

import numpy as np
import pytest

from app.intelligence.forecasting.evaluation import (
    SeriesForecast,
    direction,
    mae,
    mase_scale,
    rmse,
    summarize,
    wape,
)
from app.intelligence.forecasting.ranking import (
    is_event,
    kendall_tau_b,
    ordered,
    ranking_metrics,
    spearman,
)


def test_point_error_arithmetic() -> None:
    predicted = np.array([1.0, 2.0, 3.0])
    actual = np.array([2.0, 2.0, 5.0])
    errors = predicted - actual
    assert mae(errors) == 1.0
    assert rmse(errors) == pytest.approx(sqrt(5 / 3))
    assert wape(predicted, actual) == pytest.approx(3 / 9)
    assert wape(np.array([1.0]), np.array([0.0])) is None


def test_mase_scale_uses_training_lag_one_changes_and_rejects_constant_series() -> None:
    assert mase_scale(np.array([1.0, 3.0, 2.0, 2.0])) == pytest.approx(1.0)
    assert mase_scale(np.array([1.0, np.nan, 4.0, 6.0])) == pytest.approx(2.0)
    assert mase_scale(np.full(10, 7.0)) is None
    forecast = SeriesForecast("a", 3, np.array([4.0, 4.0]), np.array([2.0, 2.0]), 2.0, 0.5)
    assert forecast.mase() == pytest.approx(4.0)
    assert SeriesForecast("a", 3, np.ones(2), np.ones(2), 1.0, None).mase() is None


def test_direction_band_is_symmetric_on_the_log_scale() -> None:
    assert direction(log(1.06)) == "up"
    assert direction(log(1.04)) == "flat"
    assert direction(-log(1.04)) == "flat"
    assert direction(-log(1.06)) == "down"


def test_summary_separates_macro_and_volume_weighted_results() -> None:
    small = SeriesForecast("small", 10, np.full(7, 10.0), np.full(7, 20.0), 10.0, 1.0)
    large = SeriesForecast("large", 10, np.full(7, 1000.0), np.full(7, 1010.0), 1000.0, 10.0)
    perfect = SeriesForecast("exact", 10, np.full(7, 50.0), np.full(7, 50.0), 50.0, 5.0)
    result = summarize([small, large, perfect])
    assert result["series"] == 3 and result["points"] == 21
    assert result["wape"] == pytest.approx((70 + 70) / (70 + 7000 + 350))
    assert result["macro_wape"] == pytest.approx((1.0 + 0.01 + 0.0) / 3)
    assert result["mase"] == pytest.approx((10 + 1 + 0) / 3)
    assert result["bias"] == pytest.approx(20 / 3)
    assert result["percentage_bias"] == pytest.approx(140 / 7420)
    # Predicted classes: up (+100%), flat (+1%), flat. Realized classes are all flat.
    assert result["directional_accuracy"] == pytest.approx(2 / 3)
    assert result["actual_direction_counts"] == {"up": 0, "flat": 3, "down": 0}
    assert result["always_flat_directional_accuracy"] == 1.0
    assert summarize([]) == {"series": 0, "points": 0}


def test_rank_correlations_and_stable_ordering() -> None:
    left = np.array([1.0, 2.0, 3.0, 4.0])
    assert spearman(left, left * 10) == pytest.approx(1.0)
    assert spearman(left, -left) == pytest.approx(-1.0)
    assert kendall_tau_b(left, np.array([1.0, 3.0, 2.0, 4.0])) == pytest.approx(4 / 6)
    assert kendall_tau_b(np.array([1.0, 1.0, 2.0]), np.array([1.0, 2.0, 3.0])) == pytest.approx(
        2 / sqrt(2 * 3)
    )
    assert spearman(np.ones(4), left) is None
    assert ordered({"b": 1.0, "a": 1.0, "c": 2.0}) == ["c", "a", "b"]


def test_ranking_precision_recall_and_enrichment() -> None:
    cohort = [f"a{index}" for index in range(20)]
    realized = {artist: float(index) / 10 for index, artist in enumerate(cohort)}
    events = {artist for artist in cohort if is_event(500.0, realized[artist])}
    assert events == {f"a{index}" for index in range(2, 20)}
    assert not is_event(99.0, 5.0)
    scores = {artist: -value for artist, value in realized.items()}
    result = ranking_metrics(scores, realized, events, cohort)
    assert result["spearman"] == pytest.approx(-1.0)
    assert result["precision_at_5"] == pytest.approx(3 / 5)
    assert result["precision_at_10"] == pytest.approx(8 / 10)
    assert result["recall_at_10"] == pytest.approx(8 / 18)
    assert result["enrichment_at_10"] == pytest.approx(0.8 / (18 / 20))
    assert result["coverage"] == 1.0
