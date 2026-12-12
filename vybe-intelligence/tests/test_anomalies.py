from datetime import date, timedelta

import numpy as np

from app.intelligence.features.anomalies import detect_anomalies
from app.schemas.artists import Provenance

AS_OF = date(2025, 2, 1)
SOURCE = Provenance(dataset_id="independent-test", generator_version="0", description="Test data")


def test_prior_baselines_and_signed_events() -> None:
    values = np.full(32, 100.0)
    values[-3:] = [150, 0, 100]
    events, eligible = detect_anomalies(values, AS_OF, 7, "vybe-001", SOURCE)
    assert eligible == 7
    assert [(event.date, event.direction, event.robust_z) for event in events] == [
        (AS_OF - timedelta(days=2), "positive", 10.0),
        (AS_OF - timedelta(days=1), "negative", -20.0),
    ]
    assert all(event.expected_baseline == 100 for event in events)
    assert all(event.provenance == SOURCE for event in events)
    values[-1] = 100_000
    updated, _ = detect_anomalies(values, AS_OF, 7, "vybe-001", SOURCE)
    assert updated[:2] == events


def test_zero_dispersion_and_configurable_threshold() -> None:
    values = np.zeros(32)
    values[-1] = 4
    events, _ = detect_anomalies(values, AS_OF, 7, "vybe-001", SOURCE)
    assert [event.robust_z for event in events] == [4.0]
    strict, _ = detect_anomalies(values, AS_OF, 7, "vybe-001", SOURCE, threshold=5)
    assert strict == []
