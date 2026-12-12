from dataclasses import dataclass
from datetime import date
from math import expm1

import numpy as np

from app.intelligence.features.statistics import robust_sigma
from app.intelligence.features.windows import BASELINE_DAYS, Values
from app.schemas.artists import Provenance
from app.schemas.features import AnomalyEvent

METHOD = "trailing_median_mad_v1"
MIN_BASELINE = 7
DEFAULT_THRESHOLD = 4.0


def anomaly_severity(magnitude: float) -> float:
    return -100.0 * expm1(-magnitude / 8.0)


@dataclass(frozen=True)
class AnomalyMeasurement:
    date: date
    observed: float
    expected: float
    deviation: float
    robust_z: float


def anomaly_measurements(
    series: Values,
    as_of: date,
    window_days: int,
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[list[AnomalyMeasurement], int]:
    """Use only the preceding 28 calendar days for each candidate observation."""
    events = []
    eligible = 0
    for index in range(len(series) - window_days, len(series)):
        observed = float(series[index])
        if not np.isfinite(observed):
            continue
        history = series[max(0, index - BASELINE_DAYS) : index]
        baseline = history[np.isfinite(history)]
        if len(baseline) < MIN_BASELINE:
            continue
        eligible += 1
        expected = float(np.median(baseline))
        scale = max(robust_sigma(baseline), 1.0, 0.05 * expected)
        deviation = observed - expected
        z = deviation / scale
        if abs(z) >= threshold:
            events.append(
                AnomalyMeasurement(
                    date=date.fromordinal(as_of.toordinal() - len(series) + 1 + index),
                    observed=observed,
                    expected=expected,
                    deviation=deviation,
                    robust_z=z,
                )
            )
    return events, eligible


def detect_anomalies(
    series: Values,
    as_of: date,
    window_days: int,
    artist_id: str,
    provenance: Provenance,
    threshold: float = DEFAULT_THRESHOLD,
) -> tuple[list[AnomalyEvent], int]:
    measurements, eligible = anomaly_measurements(series, as_of, window_days, threshold)
    return [
        AnomalyEvent(
            artist_id=artist_id,
            date=item.date,
            metric="streams",
            observed_value=item.observed,
            expected_baseline=item.expected,
            deviation=item.deviation,
            robust_z=round(item.robust_z, 10),
            severity=round(anomaly_severity(abs(item.robust_z)), 10),
            direction="positive" if item.robust_z > 0 else "negative",
            detection_method=METHOD,
            provenance=provenance,
        )
        for item in measurements
    ], eligible
