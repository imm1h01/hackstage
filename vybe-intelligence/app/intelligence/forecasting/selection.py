from math import fsum, isclose, isfinite

import numpy as np

from app.intelligence.forecasting.baselines import ModelFailure, Values
from app.intelligence.forecasting.config import MODELS, SELECTION_TOLERANCE, ModelId

MINIMUM_SELECTION_COVERAGE = 0.95


def select_model(
    scores: dict[ModelId, float | None],
    coverage: dict[ModelId, float],
    tolerance: float = SELECTION_TOLERANCE,
) -> tuple[ModelId, list[ModelId], str]:
    """Pick the simplest model within a relative tolerance of the lowest validation score.

    Lower scores are better. Ties and near ties resolve by complexity, then identifier.
    """
    eligible = {
        model: score
        for model, score in scores.items()
        if score is not None
        and isfinite(score)
        and coverage.get(model, 0.0) >= MINIMUM_SELECTION_COVERAGE
    }
    if not eligible:
        raise ValueError("No candidate has a finite validation score and sufficient coverage")
    best = min(eligible.values())
    near = sorted(
        (model for model, score in eligible.items() if score <= best * (1 + tolerance)),
        key=lambda model: (MODELS[model].complexity, model),
    )
    winner = near[0]
    lowest = min(eligible, key=lambda model: (eligible[model], MODELS[model].complexity))
    reason = (
        "lowest_validation_score"
        if winner == lowest
        else f"simplest_within_{tolerance:.0%}_of_lowest_validation_score"
    )
    return winner, near, reason


def validate_weights(weights: tuple[tuple[ModelId, float], ...]) -> None:
    values = [weight for _, weight in weights]
    if not weights or len({model for model, _ in weights}) != len(weights):
        raise ValueError("Ensemble members must be unique")
    if any(not isfinite(weight) or weight < 0 for weight in values):
        raise ValueError("Ensemble weights must be finite and nonnegative")
    if not isclose(fsum(values), 1.0, abs_tol=1e-12):
        raise ValueError("Ensemble weights must sum to 1")


def combine(
    paths: dict[ModelId, Values | ModelFailure], weights: tuple[tuple[ModelId, float], ...]
) -> Values:
    """Weighted mean of member daily paths. Any failed member makes the ensemble unavailable."""
    validate_weights(weights)
    members = []
    for model, weight in weights:
        path = paths.get(model)
        if path is None or isinstance(path, ModelFailure):
            raise ModelFailure(f"ensemble_member_unavailable_{model}")
        members.append(weight * path)
    return np.sum(members, axis=0)
