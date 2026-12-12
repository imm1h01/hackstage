from dataclasses import replace
from datetime import date, timedelta
from math import exp

import numpy as np
import polars as pl
import pytest

from app.intelligence.lifecycle.changes import regimes_and_changes
from app.intelligence.lifecycle.config import DEFAULT
from app.intelligence.lifecycle.engine import Timeline, build_timeline
from app.intelligence.lifecycle.preprocessing import prepare_series
from app.intelligence.lifecycle.recovery import DrawdownTracker
from app.intelligence.lifecycle.states import StateTracker
from app.schemas.lifecycle import LifecycleState

START = date(2025, 1, 1)


def day(index: int) -> date:
    return START + timedelta(days=index)


def rows(values: list[float | None]) -> pl.DataFrame:
    return pl.DataFrame(
        {"date": [day(index) for index in range(len(values))], "streams": values},
        schema_overrides={"streams": pl.Float64},
    )


def run(values: list[float | None], cutoff: int | None = None) -> Timeline:
    current = len(values) - 1 if cutoff is None else cutoff
    return build_timeline(
        prepare_series(rows(values), "streams", day(current)), "vybe-001", "streams", 30
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"confirmation_days": 0},
        {"coverage_fraction": 1.1},
        {"viral_override_z": 4},
        {"recovery_fraction": -1},
        {"regime_penalty": float("inf")},
        {"viral_state_days": 31},
    ],
)
def test_invalid_configuration(changes: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        replace(DEFAULT, **changes)


def test_preprocessing_is_causal_and_reports_bad_days() -> None:
    data = pl.concat(
        [
            rows([100.0, 110.0, 120.0, 130.0, 140.0, 1000.0, 160.0, -1.0, float("inf"), None]),
            pl.DataFrame({"date": [day(2)], "streams": [900.0]}),
        ]
    ).reverse()
    series = prepare_series(data, "streams", day(9))
    assert series.dates[0] == day(0)
    assert np.isnan(series.raw[2])
    assert series.duplicates.sum() == 1
    assert series.invalid.sum() == 2
    assert series.coverage(9, 10, 0.75).missing == 1
    assert series.activity(5).trailing_mean_7 == 296
    assert series.activity(5).trailing_median_7 == 130
    assert series.activity(1).ewma_7 == 102.5
    before = prepare_series(data, "streams", day(4))
    assert before.activity(4) == series.activity(4)
    gap = prepare_series(data.filter(pl.col("date") != day(3)), "streams", day(5))
    assert gap.activity(3).observed_value is None
    assert gap.activity(4).ewma_7 == 140


@pytest.mark.parametrize(
    ("level", "expected"), [(0, "dormant"), (5, "dormant"), (100, "stable"), (100000, "stable")]
)
def test_constant_activity(level: int, expected: str) -> None:
    timeline = run([level] * 100)
    final = timeline.points[-1]
    assert final.current_state == expected
    assert final.trend_velocity == 0
    assert final.left_censored and final.state_entry_date is None
    assert final.days_in_current_state < 100
    assert timeline.transitions == []
    assert timeline.drawdown.current_fraction == (0 if level else None)


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        ([1000 + 2 * t for t in range(120)], "stable"),
        ([500 + 35 * t for t in range(120)], "rising"),
        ([1000 * exp(0.002 * t + 0.00035 * t**2) for t in range(120)], "accelerating"),
        ([10000 * exp(-0.02 * t) for t in range(120)], "declining"),
        ([200 if t % 2 else 1800 for t in range(120)], "uncertain"),
    ],
)
def test_direction_and_volatility_series(values: list[float], expected: str) -> None:
    result = run(values)
    final = result.points[-1]
    assert final.current_state == expected
    if expected == "accelerating":
        assert final.trend_acceleration > 0
        assert final.evidence.short_slope > final.evidence.medium_slope
    if expected == "declining":
        assert final.evidence.negative_persistence >= 0.60
    if expected == "uncertain":
        assert final.evidence.consistency < 30


@pytest.mark.parametrize(("level", "direction"), [(2200, "increase"), (350, "decrease")])
def test_step_break_detected_causally(level: int, direction: str) -> None:
    values = [1000] * 70 + [level] * 50
    assert run(values, 69).changes == []
    result = run(values)
    assert len(result.changes) == 1
    event = result.changes[0]
    assert day(69) <= event.estimated_change_date <= day(71)
    assert day(74) <= event.detection_date <= day(77)
    assert event.direction == direction
    assert event.previous_baseline == 1000 and event.subsequent_baseline == level
    assert not run(values, (event.detection_date - START).days - 1).changes
    regimes, points = regimes_and_changes(
        result.series,
        result.changes,
        "vybe-001",
        "streams",
        day(119),
        "retrospective",
        DEFAULT,
    )
    assert len(regimes) == 2
    assert abs((points[0].estimated_change_date - day(70)).days) <= 4
    assert points[0].detection_date == day(119)
    assert regimes[0].end_date + timedelta(days=1) == regimes[1].start_date
    assert all(segment.duration_days >= 14 for segment in regimes)
    assert result.points[-1].current_state != "viral"


def test_spikes_and_peaks_are_separate_from_regime_changes() -> None:
    data = [1000] * 110
    data[60] = 4000
    data[83] = 3500
    prefix = run(data, 60)
    assert prefix.peaks == [] and prefix.candidate_peak.peak_date == day(60)
    assert prefix.events[0].status == "ongoing"
    assert prefix.points[-1].current_state == "viral"
    result = run(data)
    assert len(result.events) == 2
    assert all(
        event.kind == "isolated_spike" and event.status == "closed" for event in result.events
    )
    assert result.events[0].excess_activity == 3000
    assert result.peaks[0].confirmation_date == day(63)
    assert result.peaks[0].subsequent_decline_fraction == 0.75
    assert not result.changes
    stable_regimes, boundaries = regimes_and_changes(
        result.series,
        [],
        "vybe-001",
        "streams",
        day(109),
        "retrospective",
        DEFAULT,
    )
    assert len(stable_regimes) == 1 and not boundaries
    assert result.drawdown.maximum_fraction == 0


def test_decay_requires_observed_exponential_evidence() -> None:
    fixture = [1000] * 60 + [1000 + 4000 * 0.65**t for t in range(15)] + [1000] * 20
    early = run(fixture, 62).events[0]
    assert early.observed_half_life_days is None
    event = run(fixture).events[0]
    assert event.observed_decay_slope == pytest.approx(np.log(0.65))
    assert event.observed_half_life_days == pytest.approx(np.log(2) / -np.log(0.65))
    assert event.observed_peak_decline_fraction > 0.6
    sustained = run([1000] * 60 + [3800] * 50).events[0]
    assert sustained.kind == "structural_growth"
    assert sustained.status == "ongoing"
    assert sustained.observed_half_life_days is None


def test_drawdown_and_recovery() -> None:
    tracker = DrawdownTracker()
    for index, value in enumerate([100, 120, 60, 75]):
        drawdown = tracker.update(day(index), value, None)
    assert drawdown.maximum_fraction == 0.5
    assert drawdown.maximum_date == day(2)
    assert drawdown.current_fraction == 0.375 and drawdown.days_below_peak == 2
    values = [1500] * 50 + [1500 - 20 * t for t in range(50)] + [520 + 30 * t for t in range(45)]
    result = run(values)
    recovery = result.recovery
    assert recovery.status == "confirmed"
    assert recovery.confirmation_date > recovery.onset_date
    assert recovery.recovered_activity == recovery.current_activity - recovery.previous_trough
    assert recovery.recovered_fraction > 1
    spike = values[:100] + [9000] + [520] * 12
    assert not any(point.current_state == "recovery" for point in run(spike).points)


def test_prefix_isolation_and_state_duration() -> None:
    series = [1000] * 60 + [2300] * 25 + [1300] * 30 + [1000] * 5
    cutoff = 76
    independent = run(series[: cutoff + 1])
    poisoned = run(series[: cutoff + 1] + [1e12, None, -1, 1e9], cutoff)
    complete = run(series)
    assert independent.points == poisoned.points == complete.points[: cutoff + 1]
    assert independent.changes == poisoned.changes
    assert independent.transitions == [
        row for row in complete.transitions if row.confirmation_date <= day(cutoff)
    ]
    assert all(row.onset_date <= row.confirmation_date for row in complete.transitions)
    final = complete.points[-1]
    assert final.days_in_current_state == (final.date - final.state_entry_date).days + 1
    assert run([100] * 12).points[-1].current_state == "insufficient_data"


def test_transition_confirmation_rejects_short_candidate_runs() -> None:
    observation = run([100] * 40).points[-1]
    tracker = StateTracker()
    candidates: list[LifecycleState] = [
        "stable",
        "stable",
        "stable",
        "rising",
        "rising",
        "stable",
        "uncertain",
        "uncertain",
        "uncertain",
        "uncertain",
        "uncertain",
    ]
    points = [
        tracker.update(
            day(index),
            candidate,
            observation.evidence,
            observation.data_quality,
            observation.activity,
            "streams",
            DEFAULT,
            strong_event=False,
        )
        for index, candidate in enumerate(candidates)
    ]
    assert points[2].left_censored and points[2].state_entry_date is None
    assert points[4].current_state == "stable" and points[4].candidate_state == "rising"
    assert points[9].current_state == "stable"
    assert points[10].current_state == "uncertain"
    (transition,) = tracker.transitions
    assert (transition.onset_date, transition.confirmation_date) == (day(6), day(10))
