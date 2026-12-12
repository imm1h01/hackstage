import warnings
from dataclasses import dataclass
from math import isfinite

import numpy as np
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.exponential_smoothing.ets import ETSModel

from app.intelligence.forecasting.baselines import ModelFailure, Values, validated
from app.intelligence.forecasting.config import SEASONAL_PERIOD

ETS_HISTORY_DAYS = 120
ETS_MINIMUM_DAYS = 28
ETS_MAXIMUM_MISSING_FRACTION = 0.10
ETS_MAXIMUM_GROWTH = 10.0
# Ordered from simplest to most complex. AICc picks one; ties keep the simpler configuration.
ETS_CONFIGURATIONS: tuple[tuple[str, dict[str, object]], ...] = (
    ("ANN", {"trend": None, "seasonal": None}),
    ("AAdN", {"trend": "add", "damped_trend": True, "seasonal": None}),
    ("ANA", {"trend": None, "seasonal": "add", "seasonal_periods": SEASONAL_PERIOD}),
    (
        "AAdA",
        {
            "trend": "add",
            "damped_trend": True,
            "seasonal": "add",
            "seasonal_periods": SEASONAL_PERIOD,
        },
    ),
)


@dataclass(frozen=True)
class EtsFit:
    path: Values
    configuration: str
    aicc: float
    observations: int
    convergence_warning: bool
    failed_configurations: tuple[str, ...]


def prepared_log_series(values: Values) -> Values:
    """Use up to 120 recent days on the log1p scale. Fill sparse gaps by linear interpolation."""
    window = values[-ETS_HISTORY_DAYS:]
    finite = np.flatnonzero(np.isfinite(window))
    if not len(finite):
        raise ModelFailure("no_valid_observations")
    window = window[finite[0] :]
    if len(window) < ETS_MINIMUM_DAYS:
        raise ModelFailure("insufficient_history")
    missing = ~np.isfinite(window)
    if missing.mean() > ETS_MAXIMUM_MISSING_FRACTION:
        raise ModelFailure("too_many_missing_observations")
    if not np.isfinite(window[-1]):
        raise ModelFailure("latest_observation_missing")
    logs = np.log1p(window)
    if missing.any():
        positions = np.arange(len(logs))
        logs[missing] = np.interp(positions[missing], positions[~missing], logs[~missing])
    if float(np.ptp(logs)) < 1e-9:
        raise ModelFailure("constant_series")
    return logs


def fit_ets(values: Values, steps: int) -> EtsFit:
    """Fit the fixed ETS configurations by maximum likelihood and keep the lowest finite AICc."""
    logs = prepared_log_series(values)
    ceiling = float(np.log1p(ETS_MAXIMUM_GROWTH * np.expm1(logs.max())))
    best: EtsFit | None = None
    failed = []
    for name, options in ETS_CONFIGURATIONS:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                result = ETSModel(logs, error="add", **options).fit(disp=False, maxiter=200)
                forecast = np.asarray(result.forecast(steps), dtype=float)
                aicc = float(result.aicc)
            except Exception:  # noqa: BLE001 - any optimizer failure triggers the fallback chain
                failed.append(name)
                continue
        if not isfinite(aicc) or not np.all(np.isfinite(forecast)) or forecast.max() > ceiling:
            failed.append(name)
            continue
        candidate = EtsFit(
            path=validated(np.expm1(forecast)),
            configuration=name,
            aicc=aicc,
            observations=len(logs),
            convergence_warning=any(
                issubclass(item.category, ConvergenceWarning) for item in caught
            ),
            failed_configurations=(),
        )
        if best is None or candidate.aicc < best.aicc:
            best = candidate
    if best is None:
        raise ModelFailure("ets_fit_failed")
    return EtsFit(
        best.path,
        best.configuration,
        best.aicc,
        best.observations,
        best.convergence_warning,
        tuple(failed),
    )
