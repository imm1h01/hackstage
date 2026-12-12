from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from app.schemas.features import AnalysisWindow

FORECASTING_VERSION = "forecasting-1.0.0"
FEATURE_SCHEMA_VERSION = "forecast-features-1.0.0"
CALIBRATION_VERSION = "split-conformal-normalized-log-1.0.0"
RANKING_VERSION = "predictive-breakout-1.0.0"
SELECTION_RULE_VERSION = "dev-macro-mase-1pct-simplest-1.0.0"

type ForecastMetric = Literal["streams", "listeners"]
type ModelId = Literal[
    "naive",
    "seasonal_naive",
    "moving_average_7",
    "robust_trend",
    "ets",
    "ridge_global",
    "xgboost_global",
    "ensemble_ets_xgboost",
]
type ModelFamily = Literal["baseline", "statistical", "machine_learning", "ensemble"]

HORIZONS = (7, 14, 30)
MAX_HORIZON = 30
INTERVAL_LEVELS = (80, 95)
SEED = 20261212
DEFAULT_THREADS = 4
SEASONAL_PERIOD = 7
CONTEXT_WINDOW = AnalysisWindow.DAYS_30
# Day index of the first origin with a 28-day lag available (0-based from the first observation).
FIRST_ORIGIN_INDEX = 27
GROWTH_BLOCK_DAYS = 7
FLAT_BAND = 0.05
SELECTION_TOLERANCE = 0.01
MINIMUM_ACTIVITY = 100.0
BREAKOUT_EVENT_GROWTH = 0.20
ENSEMBLE_MEMBERS: tuple[tuple[ModelId, float], ...] = (("ets", 0.5), ("xgboost_global", 0.5))
# Chosen before evaluation: the model used when no point-in-time selection evidence exists.
A_PRIORI_DEFAULT: ModelId = "ets"
FALLBACK_CHAIN: tuple[ModelId, ...] = ("ets", "seasonal_naive", "moving_average_7", "naive")


@dataclass(frozen=True)
class MetricSpec:
    metric: ForecastMetric
    unit: str
    semantics: str


METRICS: dict[ForecastMetric, MetricSpec] = {
    "streams": MetricSpec(
        "streams",
        "streams_per_day",
        "Daily additive stream count on each calendar date. Not cumulative.",
    ),
    "listeners": MetricSpec(
        "listeners",
        "listeners_per_day",
        "Daily listener count on each calendar date. Daily listeners are not additive across "
        "days because one person can listen on several days.",
    ),
}


@dataclass(frozen=True)
class ModelSpec:
    model_id: ModelId
    family: ModelFamily
    version: str
    complexity: int
    description: str


MODELS: dict[ModelId, ModelSpec] = {
    spec.model_id: spec
    for spec in (
        ModelSpec(
            "naive", "baseline", "naive-1.0.0", 0, "Repeats the latest valid daily observation."
        ),
        ModelSpec(
            "seasonal_naive",
            "baseline",
            "seasonal-naive-7-1.0.0",
            1,
            "Repeats the most recent observed 7-day weekly cycle.",
        ),
        ModelSpec(
            "moving_average_7",
            "baseline",
            "moving-average-7-1.0.0",
            2,
            "Repeats the mean of the last 7 calendar days (at least 4 valid values).",
        ),
        ModelSpec(
            "robust_trend",
            "baseline",
            "robust-log-trend-1.0.0",
            3,
            "Damped Theil-Sen log-scale trend from the last 28 days, anchored at the 7-day mean.",
        ),
        ModelSpec(
            "ets",
            "statistical",
            "ets-aicc-log1p-1.0.0",
            4,
            "Exponential smoothing state space model on log1p values. AICc picks one of four "
            "fixed configurations per fit.",
        ),
        ModelSpec(
            "ridge_global",
            "machine_learning",
            "ridge-global-direct-1.0.0",
            5,
            "Pooled ridge regression on point-in-time features with one direct row per step.",
        ),
        ModelSpec(
            "xgboost_global",
            "machine_learning",
            "xgboost-global-direct-1.0.0",
            6,
            "Pooled gradient-boosted trees on point-in-time features with one direct row per step.",
        ),
        ModelSpec(
            "ensemble_ets_xgboost",
            "ensemble",
            "ensemble-equal-ets-xgboost-1.0.0",
            7,
            "Fixed equal-weight mean of the ETS and XGBoost daily paths.",
        ),
    )
}

XGBOOST_SEARCH: tuple[dict[str, float | int], ...] = (
    {"max_depth": 3, "min_child_weight": 50, "num_boost_round": 300},
    {"max_depth": 5, "min_child_weight": 50, "num_boost_round": 300},
)
XGBOOST_BASE: dict[str, float | int | str] = {
    "objective": "reg:squarederror",
    "tree_method": "hist",
    "learning_rate": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
    "max_bin": 256,
}
RIDGE_PENALTY = 10.0


@dataclass(frozen=True)
class SplitPlan:
    """Chronological origins derived from the dataset's first and last observed dates."""

    start_date: date
    end_date: date
    holdout_origin: date
    development_origins: tuple[date, ...]
    holdout_origins: dict[int, tuple[date, ...]]

    @property
    def development_end(self) -> date:
        return self.holdout_origin

    def development_for(self, horizon: int) -> tuple[date, ...]:
        return tuple(
            origin
            for origin in self.development_origins
            if origin + timedelta(days=horizon) <= self.development_end
        )


def split_plan(start: date, end: date, development_origin_count: int = 11) -> SplitPlan:
    """Hold out the last 30 days and place weekly development origins before them."""
    holdout = end - timedelta(days=MAX_HORIZON)
    first_allowed = start + timedelta(days=FIRST_ORIGIN_INDEX + 1)
    development = tuple(
        origin
        for origin in (
            holdout - timedelta(days=7 * week) for week in range(development_origin_count, 0, -1)
        )
        if origin >= first_allowed
    )
    holdout_origins = {
        horizon: tuple(
            origin
            for origin in (holdout + timedelta(days=7 * week) for week in range(5))
            if origin + timedelta(days=horizon) <= end
        )
        for horizon in HORIZONS
    }
    return SplitPlan(start, end, holdout, development, holdout_origins)
