from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

import xgboost as xgb

from app.intelligence.forecasting.baselines import (
    ModelFailure,
    Values,
    moving_average_path,
    naive_path,
    robust_trend_path,
    seasonal_naive_path,
)
from app.intelligence.forecasting.config import ENSEMBLE_MEMBERS, MAX_HORIZON, ModelId
from app.intelligence.forecasting.machine_learning import (
    Matrix,
    RidgeModel,
    level_path,
    predict_xgboost,
)
from app.intelligence.forecasting.selection import combine
from app.intelligence.forecasting.statistical import EtsFit, fit_ets

type Path = Values | ModelFailure

BASELINES: dict[ModelId, Callable[[Values, int], Values]] = {
    "naive": naive_path,
    "seasonal_naive": seasonal_naive_path,
    "moving_average_7": moving_average_path,
    "robust_trend": robust_trend_path,
}
GLOBAL_MODELS: tuple[ModelId, ...] = ("ridge_global", "xgboost_global")
LOCAL_MODELS: tuple[ModelId, ...] = (*BASELINES, "ets")


@dataclass(frozen=True)
class GlobalModels:
    """Pooled models fitted only on targets dated on or before the training cutoff."""

    training_cutoff: date
    xgboost: xgb.Booster | None
    ridge: RidgeModel | None


def attempt(function: Callable[[], Values]) -> Path:
    try:
        return function()
    except ModelFailure as failure:
        return failure


def local_paths(
    values: Values, models: Iterable[ModelId]
) -> tuple[dict[ModelId, Path], EtsFit | None]:
    """Fit per-series candidates on observations up to and including the origin."""
    paths: dict[ModelId, Path] = {}
    ets = None
    for model in models:
        if model in BASELINES:
            paths[model] = attempt(lambda model=model: BASELINES[model](values, MAX_HORIZON))
        elif model == "ets":
            try:
                ets = fit_ets(values, MAX_HORIZON)
                paths[model] = ets.path
            except ModelFailure as failure:
                paths[model] = failure
    return paths, ets


def global_ratios(
    design: Matrix, models: GlobalModels | None, requested: Iterable[ModelId]
) -> dict[ModelId, Values | ModelFailure]:
    """Predict log1p ratios to the 7-day level for a batch of direct rows."""
    ratios: dict[ModelId, Values | ModelFailure] = {}
    for model in requested:
        if model not in GLOBAL_MODELS:
            continue
        fitted = None if models is None else getattr(models, model.removesuffix("_global"))
        if fitted is None:
            ratios[model] = ModelFailure("no_compatible_model_artifact")
        elif model == "xgboost_global":
            ratios[model] = attempt(lambda fitted=fitted: predict_xgboost(fitted, design))
        else:
            ratios[model] = fitted.predict(design)
    return ratios


def ratio_path(ratio: Values | ModelFailure, log_level: float) -> Path:
    if isinstance(ratio, ModelFailure):
        return ratio
    return attempt(lambda: level_path(log_level, ratio))


def with_ensemble(paths: dict[ModelId, Path], requested: Iterable[ModelId]) -> dict[ModelId, Path]:
    if "ensemble_ets_xgboost" in requested:
        paths["ensemble_ets_xgboost"] = attempt(lambda: combine(paths, ENSEMBLE_MEMBERS))
    return paths


def required_models(requested: Iterable[ModelId]) -> set[ModelId]:
    """Expand the ensemble into its members."""
    models = set(requested)
    if "ensemble_ets_xgboost" in models:
        models.update(model for model, _ in ENSEMBLE_MEMBERS)
    return models


def candidate_paths(
    values: Values,
    design: Matrix,
    log_level: float,
    models: GlobalModels | None,
    requested: Iterable[ModelId],
) -> tuple[dict[ModelId, Path], EtsFit | None]:
    """Produce 30-step daily paths for one artist and origin. Failures are kept explicit."""
    requested = tuple(requested)
    needed = required_models(requested)
    paths, ets = local_paths(values, [model for model in LOCAL_MODELS if model in needed])
    for model, ratio in global_ratios(design, models, needed).items():
        paths[model] = ratio_path(ratio, log_level)
    return with_ensemble(paths, requested), ets
