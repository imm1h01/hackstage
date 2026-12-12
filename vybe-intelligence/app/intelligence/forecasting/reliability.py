"""Deterministic reliability evidence rules for forecasts and predictive rankings.

Evidence comes from the frozen final-holdout report. It is attached to a response only when every
holdout target is dated on or before the request's as_of date. No composite confidence score is
derived: each kind of evidence is reported separately with its own sample counts.
"""

from collections.abc import Mapping

import numpy as np

from app.intelligence.forecasting.baselines import Values

RELIABILITY_VERSION = "forecast-reliability-1.0.0"
# Product guidance from the Task 05 synthetic results, not a statistically established optimum.
SUGGESTED_DISCOVERY_HORIZON = 14
RECOMMENDED_DISPLAY_INTERVAL_LEVEL = 80
CONSERVATIVE_RANKING_EVALUATION_LEVEL = 80
LONG_HORIZON_DAYS = 30
# Fewer than three origins cannot show whether a score is stable across periods.
MIN_EVALUATION_ORIGINS = 3
# An average band at least as wide as the predicted level itself.
WIDE_INTERVAL_RELATIVE_WIDTH = 1.0
PREDICTIVE_ORDERINGS = {
    "expected_growth": "predictive_expected_growth",
    "conservative_growth": "predictive_conservative_growth",
}
REFERENCE_ORDERINGS = (
    "heuristic_breakout_score",
    "momentum_feature",
    "recent_relative_growth",
    "absolute_popularity",
)

WARNING_RULES: dict[str, str] = {
    "synthetic_validation_only": "Always present. All evaluation evidence comes from synthetic "
    "data and is not real-world validation.",
    "evaluation_unavailable": "No final-holdout evidence can be shown: the evaluation report is "
    "missing, the requested model or ranking configuration has no holdout record, or the holdout "
    "ends after as_of.",
    "holdout_evaluation_postdates_as_of": "A final-holdout report exists, but its last target "
    "date is after as_of, so it was not available when the forecast would have been issued.",
    "limited_evaluation_origins": f"Evidence is shown and the horizon has fewer than "
    f"{MIN_EVALUATION_ORIGINS} final-holdout forecast origins.",
    "experimental_long_horizon": f"horizon_days >= {LONG_HORIZON_DAYS}.",
    "wide_prediction_interval": "This forecast's mean of (upper - lower) / max(point, 1) over its "
    f"horizon is >= {WIDE_INTERVAL_RELATIVE_WIDTH:g}. Computed from the forecast itself, so it "
    "is available at as_of.",
    "weak_historical_breakout_precision": "Evidence is shown and the predictive ordering's mean "
    "final-holdout precision@10 is lower than the best descriptive reference ordering "
    "(heuristic Breakout score, momentum, recent growth or popularity).",
}

POINT_FORECAST_SEMANTICS = (
    "Daily point forecasts are back-transformed from the log1p scale without a mean bias "
    "correction. They approximate conditional medians, not calibrated expected values."
)
OUTPUT_SEMANTICS: dict[str, str] = {
    "predicted_value": POINT_FORECAST_SEMANTICS,
    "total_predicted_value": "Sum of daily point forecasts. Not a guaranteed or bias-corrected "
    "expected total.",
    "expected_growth_pct": "Growth of the median-like end-block point forecast against the "
    "observed 7-day baseline. 'Expected' is a legacy field name, not a statistical expectation.",
    "conservative_growth_pct": "Growth implied by the lower end-block prediction bound at the "
    "requested level. Not a probability.",
    "ranking_value": "A growth estimate used for ordering. Not a probability of breakout.",
    "prediction_interval": "Marginal per-day band calibrated on pooled development residuals. "
    "Coverage is a catalog-level historical rate, not a per-artist confidence, and does not "
    "cover a whole trajectory simultaneously.",
    "directional_accuracy": "Share of end-block up/flat/down classes predicted correctly. It is "
    "not overall forecasting accuracy.",
    "wape": "Pooled absolute error divided by pooled actual values. 1 - WAPE is not an accuracy "
    "percentage.",
}


def horizon_role(horizon: int) -> str:
    if horizon >= LONG_HORIZON_DAYS:
        return "experimental_long_horizon"
    if horizon == SUGGESTED_DISCOVERY_HORIZON:
        return "suggested_discovery_horizon"
    return "short_term"


def relative_width(point: Values, lower: Values, upper: Values) -> float:
    """Mean daily band width relative to the point forecast, matching the holdout definition."""
    if not (len(point) == len(lower) == len(upper)) or not len(point):
        raise ValueError("Bounds and points must be non-empty and the same length")
    if np.any(upper < lower):
        raise ValueError("Upper bounds must not be below lower bounds")
    return float(np.mean((upper - lower) / np.maximum(point, 1.0)))


def best_reference(orderings: Mapping[str, Mapping[str, float | None]]) -> tuple[str, float] | None:
    """Reference ordering with the highest precision@10, ties broken by the fixed order above."""
    best: tuple[str, float] | None = None
    for name in REFERENCE_ORDERINGS:
        value = orderings.get(name, {}).get("precision_at_10")
        if value is not None and (best is None or value > best[1]):
            best = (name, float(value))
    return best


def reliability_warnings(
    *,
    horizon: int,
    report_exists: bool,
    evidence_visible: bool,
    evidence_available: bool,
    origin_count: int | None,
    forecast_relative_width: float | None,
    predictive_precision: float | None,
    reference_precision: float | None,
) -> list[str]:
    """Apply WARNING_RULES in a fixed order."""
    warnings = ["synthetic_validation_only"]
    if not evidence_available:
        warnings.append("evaluation_unavailable")
    if report_exists and not evidence_visible:
        warnings.append("holdout_evaluation_postdates_as_of")
    if evidence_available and origin_count is not None and origin_count < MIN_EVALUATION_ORIGINS:
        warnings.append("limited_evaluation_origins")
    if horizon >= LONG_HORIZON_DAYS:
        warnings.append("experimental_long_horizon")
    if forecast_relative_width is not None and (
        forecast_relative_width >= WIDE_INTERVAL_RELATIVE_WIDTH
    ):
        warnings.append("wide_prediction_interval")
    if (
        evidence_available
        and predictive_precision is not None
        and reference_precision is not None
        and predictive_precision < reference_precision
    ):
        warnings.append("weak_historical_breakout_precision")
    return warnings


def validation_limitations(
    horizon: int, origin_count: int | None, forecast_count: int | None
) -> list[str]:
    """Plain-language caveats. Holdout findings appear only when the evidence is visible."""
    items = [
        "Evidence comes from one synthetic dataset and is not real-world validation.",
        "Artist forecasts from the same origin share one calendar period, so they are correlated "
        "samples, not independent observations.",
    ]
    if origin_count is not None and origin_count < MIN_EVALUATION_ORIGINS:
        items.append(
            f"The {horizon}-day final holdout has {origin_count} forecast origin(s)"
            + (f" ({forecast_count} artist forecasts)" if forecast_count is not None else "")
            + ", so its metrics have high sampling variance."
        )
    if horizon >= LONG_HORIZON_DAYS:
        items.append(f"The {horizon}-day horizon is experimental.")
    return items
