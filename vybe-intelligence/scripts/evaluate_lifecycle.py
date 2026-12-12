import argparse
import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from statistics import median

import polars as pl

from app.core.telemetry import Telemetry
from app.dataset import load_dataset, validate_dataset
from app.intelligence.analysis import AnalysisService
from app.intelligence.lifecycle.config import VERSION
from app.intelligence.lifecycle.engine import Timeline, build_timeline
from app.intelligence.lifecycle.preprocessing import prepare_series
from app.intelligence.lifecycle.service import LifecycleService
from app.schemas.features import AnalysisWindow

FIXTURE_START = date(2025, 1, 1)


def fixture(values: list[int]) -> Timeline:
    dates = [FIXTURE_START + timedelta(days=index) for index in range(len(values))]
    rows = pl.DataFrame({"date": dates, "streams": values})
    return build_timeline(prepare_series(rows, "streams", dates[-1]), "vybe-001", "streams", 30)


def match(
    examples: list[tuple[list[int], list[tuple[int, int]]]], tolerance: int
) -> dict[str, int | float | None]:
    """Greedy chronological matching to the closest unused expected event."""
    truth_count = sum(len(expected) for expected, _ in examples)
    predicted_count = sum(len(predicted) for _, predicted in examples)
    delays, localization = [], []
    for expected, predicted in examples:
        unmatched = set(expected)
        for onset, detection in sorted(predicted, key=lambda dates: (dates[1], dates[0])):
            matches = [day for day in unmatched if abs(day - onset) <= tolerance]
            if matches:
                nearest = min(matches, key=lambda day: (abs(day - onset), day))
                unmatched.remove(nearest)
                delays.append(detection - nearest)
                localization.append(abs(onset - nearest))
    count = len(delays)
    return {
        "expected": truth_count,
        "predicted": predicted_count,
        "matched": count,
        "false_positives": predicted_count - count,
        "false_negatives": truth_count - count,
        "precision": count / predicted_count if predicted_count else None,
        "recall": count / truth_count if truth_count else None,
        "f1": 2 * count / (predicted_count + truth_count)
        if predicted_count + truth_count
        else None,
        "median_detection_delay_days": median(delays) if delays else None,
        "median_boundary_error_days": median(localization) if localization else None,
        "onset_matching_tolerance_days": tolerance,
    }


def constructed() -> dict:
    scenarios = [
        ("constant", [1000] * 110, [], []),
        ("linear", [500 + 25 * index for index in range(110)], [], []),
        ("volatile", [1600 if index % 2 else 400 for index in range(110)], [], []),
        ("step_up", [1000] * 65 + [2400] * 45, [65], [65]),
        ("step_down", [1400] * 65 + [450] * 45, [65], []),
        ("two_spikes", [1000] * 58 + [3900] + [1000] * 20 + [3700] + [1000] * 30, [], [58, 79]),
        (
            "decay",
            [1000] * 70 + [round(1000 + 4200 * 0.67**k) for k in range(15)] + [1000] * 25,
            [],
            [70],
        ),
        (
            "recovery",
            [1700] * 40 + [1700 - 20 * k for k in range(55)] + [600 + 32 * k for k in range(46)],
            [],
            [],
        ),
    ]
    changes, viral, details = [], [], []
    for name, series, structural, spike in scenarios:
        trace = fixture(series)
        change_dates = [
            (
                (event.estimated_change_date - FIXTURE_START).days,
                (event.detection_date - FIXTURE_START).days,
            )
            for event in trace.changes
        ]
        viral_dates = [
            ((event.onset_date - FIXTURE_START).days, (event.detection_date - FIXTURE_START).days)
            for event in trace.events
        ]
        changes.append((structural, change_dates))
        viral.append((spike, viral_dates))
        details.append(
            {
                "scenario": name,
                "final_state": trace.points[-1].current_state,
                "expected_change_days": structural,
                "expected_viral_days": spike,
                "change_onset_detection_days": change_dates,
                "viral_onset_detection_days": viral_dates,
                "confirmed_peak_count": len(trace.peaks),
                "confirmed_recovery": trace.recovery is not None
                and trace.recovery.status == "confirmed",
            }
        )
    return {
        "sequential_change_points": match(changes, 3),
        "viral_bursts_or_elevation_onsets": match(viral, 2),
        "cases": details,
    }


def evaluate(directory: Path) -> dict:
    dataset = load_dataset(directory)
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    analysis = LifecycleService(AnalysisService(dataset, telemetry), telemetry)
    cutoff = dataset.summary.end_date
    traces = {
        artist.artist_id: analysis.timeline(
            artist.artist_id, AnalysisWindow.DAYS_30, cutoff, "streams"
        )
        for artist in dataset.artists
    }
    validate_dataset(directory)
    groups = {}
    for artist_id, profile in pl.read_parquet(directory / "evaluation.parquet").iter_rows():
        groups.setdefault(profile, []).append(traces[artist_id])
    by_profile = {}
    for profile, timelines in sorted(groups.items()):
        observed = [
            point
            for trace in timelines
            for point in trace.points
            if point.current_state != "insufficient_data"
        ]
        by_profile[profile] = {
            "artists": len(timelines),
            "classifiable_artist_days": len(observed),
            "positive_direction_days": sum(
                point.trend_direction == "positive" for point in observed
            ),
            "negative_direction_days": sum(
                point.trend_direction == "negative" for point in observed
            ),
            "state_days": dict(Counter(point.current_state for point in observed)),
            "median_transitions_per_artist": median(len(trace.transitions) for trace in timelines),
            "artists_with_confirmed_recovery_transition": sum(
                any(event.new_state == "recovery" for event in trace.transitions)
                for trace in timelines
            ),
            "artists_with_positive_event": sum(bool(trace.events) for trace in timelines),
            "sequential_change_count": sum(len(trace.changes) for trace in timelines),
        }
    return {
        "dataset_id": dataset.summary.provenance.dataset_id,
        "source": "synthetic",
        "lifecycle_version": VERSION,
        "as_of": cutoff.isoformat(),
        "window_days": 30,
        "final_distribution": dict(
            Counter(trace.points[-1].current_state for trace in traces.values())
        ),
        "total_confirmed_transitions": sum(len(trace.transitions) for trace in traces.values()),
        "daily_accuracy_by_artist_label": None,
        "catalog_event_precision_recall": None,
        "limitation": "Catalog labels describe artist-level generators without dated event truth.",
        "offline_grouped_description": by_profile,
        "independent_constructed_evaluation": constructed(),
    }


def main() -> None:
    """Evaluate synthetic trajectories and export a stable JSON report."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.dumps(evaluate(args.data_dir), indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8", newline="\n")
    print(payload, end="")


if __name__ == "__main__":
    main()
