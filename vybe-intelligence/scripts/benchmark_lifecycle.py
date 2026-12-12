import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

import httpx

from app.core.telemetry import Telemetry
from app.dataset import load_dataset
from app.intelligence.analysis import AnalysisService
from app.intelligence.lifecycle.service import LifecycleService
from app.schemas.features import AnalysisWindow
from scripts.benchmark_breakout import loopback_api, measure, verify
from scripts.generate_integration_kit import INTEGRATION, LIFECYCLE_EXAMPLES, PREFIX, ROOT

CONTRACTS = {
    "lifecycle.json": "LifecycleProfile",
    "lifecycle_history.json": "LifecycleHistory",
    "lifecycle_transitions.json": "ArtistTransitions",
    "change_points.json": "ArtistChangePoints",
    "regimes.json": "ArtistRegimes",
    "viral_events.json": "ArtistViralEvents",
    "lifecycle_definitions.json": "LifecycleDefinitions",
    "lifecycle_summary.json": "LifecycleSummary",
    "lifecycle_transition_feed.json": "TransitionFeed",
}


def verify_lifecycle(client: httpx.Client, typecheck_dir: Path | None) -> None:
    declarations = ['import type * as API from "./task04_types.js";']
    for index, (filename, route) in enumerate(LIFECYCLE_EXAMPLES.items()):
        actual = client.get(route).raise_for_status().json()
        expected = json.loads((INTEGRATION / "examples" / filename).read_bytes())
        if actual != expected:
            raise RuntimeError(f"Lifecycle snapshot does not match live HTTP: {filename}")
        declarations.append(
            f"const response{index}: API.{CONTRACTS[filename]} = "
            f"{json.dumps(actual, allow_nan=False)};"
        )
        print(f"200 {route}")
    telemetry = client.get(f"{PREFIX}/telemetry/summary").raise_for_status().json()
    if (
        not telemetry["caches"]["lifecycle"]["misses"]
        or not telemetry["caches"]["lifecycle"]["hits"]
    ):
        raise RuntimeError("Lifecycle cache telemetry did not record hits and misses")
    declarations.append(f"const telemetry: API.TelemetrySummary = {json.dumps(telemetry)};")
    if typecheck_dir is not None:
        typecheck_dir.mkdir(parents=True, exist_ok=True)
        (typecheck_dir / "task04_types.ts").write_bytes((INTEGRATION / "types.ts").read_bytes())
        (typecheck_dir / "task04_typecheck.ts").write_text(
            "\n".join(declarations), encoding="utf-8"
        )


def benchmark_http(client: httpx.Client, count: int, cold_count: int) -> None:
    artist = f"{PREFIX}/artists/vybe-003"
    dates = [date(2025, 6, 25) - timedelta(days=offset) for offset in range(count)]
    measure(
        client,
        "Cold individual lifecycle HTTP",
        [f"{artist}/lifecycle?as_of={cutoff}" for cutoff in dates],
    )
    measure(
        client, "Warm individual lifecycle HTTP", [f"{artist}/lifecycle?as_of={dates[-1]}"] * count
    )
    measure(
        client,
        "Full 180-day lifecycle history HTTP (60 points, uncached)",
        [
            f"{PREFIX}/artists/vybe-{artist_index:03}/lifecycle/history?"
            "start_date=2025-01-01&end_date=2025-06-29&interval_days=3&window_days=14"
            for artist_index in range(75, 75 + count)
        ],
    )
    measure(
        client,
        "Retrospective change points HTTP (warm timelines, cold segmentation)",
        [f"{artist}/change-points?analysis_mode=retrospective&as_of={cutoff}" for cutoff in dates],
    )
    measure(
        client,
        "Cold full catalog summary HTTP",
        [
            f"{PREFIX}/lifecycle/summary?window_days=14&as_of={cutoff}&limit=3"
            for cutoff in dates[:cold_count]
        ],
    )
    measure(
        client,
        "Warm full catalog summary HTTP",
        [f"{PREFIX}/lifecycle/summary?window_days=14&as_of={dates[cold_count - 1]}&limit=3"]
        * count,
    )


def benchmark_dataset(count: int) -> None:
    dataset = load_dataset(ROOT / "data/synthetic")
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    timing = []
    detection = []
    for _ in range(count):
        service = LifecycleService(AnalysisService(dataset, telemetry), telemetry)
        start = perf_counter()
        for artist in dataset.artists:
            service.timeline(
                artist.artist_id, AnalysisWindow.DAYS_30, dataset.summary.end_date, "streams"
            )
        timing.append((perf_counter() - start) * 1000)
        from app.intelligence.lifecycle.changes import sequential_changes

        start = perf_counter()
        for artist in dataset.artists:
            timeline = service.timeline(
                artist.artist_id, AnalysisWindow.DAYS_30, dataset.summary.end_date, "streams"
            )
            sequential_changes(timeline.series, artist.artist_id, "streams", service.config)
        detection.append((perf_counter() - start) * 1000)
    for name, samples in (
        ("In-process full dataset lifecycle", timing),
        ("In-process full dataset sequential detector on preprocessed series", detection),
    ):
        p95 = quantiles(samples, n=20, method="inclusive")[18]
        print(f"{name}, n={count} x 120 artists: median {median(samples):.2f} ms, p95 {p95:.2f} ms")


def main() -> None:
    """Verify live contracts and measure deterministic lifecycle workloads."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--samples", type=int, choices=range(3, 11), default=8)
    parser.add_argument("--catalog-samples", type=int, choices=range(2, 4), default=3)
    parser.add_argument("--typecheck-dir", type=Path)
    args = parser.parse_args()
    with loopback_api() as client:
        verify(client, None)
        verify_lifecycle(client, args.typecheck_dir)
        benchmark_http(client, args.samples, args.catalog_samples)
    benchmark_dataset(args.catalog_samples)


if __name__ == "__main__":
    main()
