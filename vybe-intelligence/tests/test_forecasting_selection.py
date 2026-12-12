import numpy as np
import pytest

from app.intelligence.forecasting.baselines import ModelFailure
from app.intelligence.forecasting.config import ENSEMBLE_MEMBERS, MODELS
from app.intelligence.forecasting.selection import combine, select_model, validate_weights

FULL = dict.fromkeys(MODELS, 1.0)


def test_lowest_score_wins_and_near_ties_prefer_simpler_models() -> None:
    assert select_model({"ets": 0.9, "naive": 1.2}, FULL)[0] == "ets"
    winner, near, reason = select_model({"xgboost_global": 1.000, "naive": 1.005}, FULL)
    assert winner == "naive" and near == ["naive", "xgboost_global"]
    assert reason.startswith("simplest_within")
    assert select_model({"ets": 1.0, "seasonal_naive": 1.0}, FULL)[0] == "seasonal_naive"


def test_selection_ignores_unscored_or_poorly_covered_candidates() -> None:
    coverage = {**FULL, "ets": 0.5}
    scores = {"ets": 0.1, "naive": 1.0, "ridge_global": None, "robust_trend": float("nan")}
    assert select_model(scores, coverage)[0] == "naive"
    with pytest.raises(ValueError):
        select_model({"ets": None}, FULL)


def test_selection_is_independent_of_candidate_order() -> None:
    scores = {"ets": 0.95, "xgboost_global": 0.9, "ensemble_ets_xgboost": 0.905, "naive": 1.5}
    reversed_scores = dict(reversed(list(scores.items())))
    assert select_model(scores, FULL) == select_model(reversed_scores, FULL)
    assert select_model(scores, FULL)[0] == "xgboost_global"


def test_ensemble_weights_are_validated_and_combined() -> None:
    validate_weights(ENSEMBLE_MEMBERS)
    for weights in (
        (("ets", 0.7), ("xgboost_global", 0.2)),
        (("ets", 1.5), ("xgboost_global", -0.5)),
        (("ets", 0.5), ("ets", 0.5)),
        (),
    ):
        with pytest.raises(ValueError):
            validate_weights(weights)
    paths = {"ets": np.array([10.0, 20.0]), "xgboost_global": np.array([30.0, 40.0])}
    assert np.array_equal(combine(paths, ENSEMBLE_MEMBERS), np.array([20.0, 30.0]))
    with pytest.raises(ModelFailure, match="ensemble_member_unavailable_xgboost_global"):
        combine({"ets": paths["ets"], "xgboost_global": ModelFailure("x")}, ENSEMBLE_MEMBERS)
