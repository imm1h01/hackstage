import json
import warnings
from dataclasses import asdict, dataclass

import numpy as np
import xgboost as xgb
from numpy.typing import NDArray

from app.intelligence.forecasting.baselines import ModelFailure, Values, validated
from app.intelligence.forecasting.config import RIDGE_PENALTY, SEED, XGBOOST_BASE
from app.intelligence.forecasting.features import FEATURE_NAMES

type Matrix = NDArray[np.float32]


@dataclass(frozen=True)
class RidgeModel:
    """Closed-form ridge on standardized features with training-median imputation."""

    feature_names: tuple[str, ...]
    medians: tuple[float, ...]
    means: tuple[float, ...]
    scales: tuple[float, ...]
    coefficients: tuple[float, ...]
    intercept: float
    target_low: float
    target_high: float
    penalty: float
    training_rows: int

    def standardized(self, features: Matrix) -> NDArray[np.float64]:
        data = np.asarray(features, dtype=float)
        data = np.where(np.isfinite(data), data, np.asarray(self.medians))
        return (data - np.asarray(self.means)) / np.asarray(self.scales)

    def predict(self, features: Matrix) -> Values:
        raw = self.standardized(features) @ np.asarray(self.coefficients) + self.intercept
        return np.clip(raw, self.target_low, self.target_high)

    def to_json(self) -> str:
        return json.dumps(asdict(self), allow_nan=False, indent=1)

    @classmethod
    def from_json(cls, text: str) -> "RidgeModel":
        payload = json.loads(text)
        model = cls(
            **{
                key: tuple(value) if isinstance(value, list) else value
                for key, value in payload.items()
            }
        )
        if model.feature_names != FEATURE_NAMES:
            raise ValueError("Ridge feature schema does not match this service")
        return model


def fit_ridge(features: Matrix, target: Values, penalty: float = RIDGE_PENALTY) -> RidgeModel:
    data = np.asarray(features, dtype=float)
    with warnings.catch_warnings():
        # Columns with no observed values (for example unavailable context) impute to zero.
        warnings.simplefilter("ignore", RuntimeWarning)
        medians = np.nanmedian(data, axis=0)
    medians = np.where(np.isfinite(medians), medians, 0.0)
    data = np.where(np.isfinite(data), data, medians)
    means = data.mean(axis=0)
    scales = data.std(axis=0)
    scales = np.where(scales > 1e-12, scales, 1.0)
    standardized = (data - means) / scales
    intercept = float(target.mean())
    gram = standardized.T @ standardized + penalty * np.eye(standardized.shape[1])
    coefficients = np.linalg.solve(gram, standardized.T @ (target - intercept))
    return RidgeModel(
        FEATURE_NAMES,
        tuple(medians.tolist()),
        tuple(means.tolist()),
        tuple(scales.tolist()),
        tuple(coefficients.tolist()),
        intercept,
        float(target.min()),
        float(target.max()),
        penalty,
        len(target),
    )


def xgboost_parameters(search: dict[str, float | int], threads: int, seed: int = SEED) -> dict:
    parameters = {key: value for key, value in search.items() if key != "num_boost_round"}
    return {**XGBOOST_BASE, **parameters, "nthread": threads, "seed": seed}


def fit_xgboost(
    features: Matrix,
    target: Values,
    search: dict[str, float | int],
    threads: int,
    seed: int = SEED,
) -> xgb.Booster:
    matrix = xgb.DMatrix(features, label=target, feature_names=list(FEATURE_NAMES), nthread=threads)
    booster = xgb.train(
        xgboost_parameters(search, threads, seed),
        matrix,
        num_boost_round=int(search["num_boost_round"]),
    )
    booster.set_attr(
        target_low=repr(float(target.min())),
        target_high=repr(float(target.max())),
        training_rows=str(len(target)),
    )
    return booster


def predict_xgboost(booster: xgb.Booster, features: Matrix) -> Values:
    if booster.feature_names != list(FEATURE_NAMES):
        raise ModelFailure("incompatible_feature_schema")
    low, high = float(booster.attr("target_low")), float(booster.attr("target_high"))
    matrix = xgb.DMatrix(features, feature_names=list(FEATURE_NAMES), nthread=1)
    return np.clip(booster.predict(matrix).astype(float), low, high)


def level_path(log_level: float, log_ratio: Values) -> Values:
    """Map predicted log1p ratios to the level back to nonnegative daily values."""
    if not np.isfinite(log_level):
        raise ModelFailure("insufficient_recent_observations")
    return validated(np.expm1(log_level + log_ratio))
