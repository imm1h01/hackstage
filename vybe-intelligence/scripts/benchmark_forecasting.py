"""Verify forecasting contracts over loopback HTTP and measure bounded forecasting workloads."""

import argparse
import json
import math
import os
import platform
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

import httpx

from app.core.telemetry import Telemetry
from app.dataset import load_dataset, sha256
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.artifacts import DEFAULT_ARTIFACT_DIR, dependency_versions
from app.intelligence.forecasting.config import FORECASTING_VERSION
from app.intelligence.forecasting.responses import predictive_ranking
from app.intelligence.forecasting.service import ArtifactBundle, ForecastService
from scripts.benchmark_breakout import loopback_api, verify
from scripts.benchmark_lifecycle import verify_lifecycle
from scripts.generate_integration_kit import FORECAST_EXAMPLES, INTEGRATION, PREFIX, ROOT

CONTRACTS = {
    "forecast_7d.json": "ArtistForecast",
    "forecast_14d.json": "ArtistForecast",
    "forecast_30d.json": "ArtistForecast",
    "forecast_listeners.json": "ArtistForecast",
    "forecast_point_in_time.json": "ArtistForecast",
    "forecast_evaluation.json": "ArtistForecastEvaluation",
    "forecasting_models.json": "ForecastingModels",
    "forecasting_leaderboard.json": "ForecastLeaderboard",
    "forecasting_definitions.json": "ForecastingDefinitions",
    "forecasting_summary.json": "ForecastingSummary",
    "predictive_breakout_rankings.json": "PredictiveRanking",
}
DATA = ROOT / "data/synthetic"
END = date(2025, 6, 29)
RANKING = f"{PREFIX}/rankings/predictive-breakout"


def forecast_tolerances(where: str, *, live: bool) -> tuple[float, float]:
    """Allow cross-platform optimizer drift only on live model outputs."""
    parent, _, field = where.rpartition(".")
    if live:
        if parent.startswith("$.forecast_points[") and field in {
            "predicted_value",
            "lower_bound",
            "upper_bound",
        }:
            return 3e-5, 1e-4
        if parent == "$.forecast_summary":
            if field in {"expected_growth_pct", "growth_lower_pct", "growth_upper_pct"}:
                # Growth subtracts the baseline, so relative error grows near zero.
                return 3e-5, 5e-3
            if field in {
                "end_of_horizon_value",
                "mean_predicted_daily_value",
                "total_predicted_value",
                "end_block_mean",
                "end_block_lower",
                "end_block_upper",
            }:
                return 3e-5, 1e-4
        if where == "$.prediction_intervals.average_width":
            return 3e-5, 1e-4
        if where == "$.reliability.interval_calibration.forecast_interval_relative_width":
            return 3e-5, 1e-5
    return 1e-9, 1e-9


def close(actual: object, expected: object, *, live: bool = False, where: str = "$") -> bool:
    """Compare response structures with an opt-in tolerance for live forecasts."""
    if isinstance(expected, float) or isinstance(actual, float):
        rel_tol, abs_tol = forecast_tolerances(where, live=live)
        return (
            isinstance(actual, int | float)
            and isinstance(expected, int | float)
            and math.isclose(
                actual,
                expected,
                rel_tol=rel_tol,
                abs_tol=abs_tol,
            )
        )
    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and actual.keys() == expected.keys()
            and all(
                close(actual[key], expected[key], live=live, where=f"{where}.{key}")
                for key in expected
            )
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(
                close(a, b, live=live, where=f"{where}[{i}]")
                for i, (a, b) in enumerate(zip(actual, expected, strict=True))
            )
        )
    return actual == expected


def verify_forecasting(client: httpx.Client, typecheck_dir: Path | None) -> dict[str, object]:
    declarations = ['import type * as API from "./task05_types.js";']
    exact = 0
    for index, (filename, route) in enumerate(FORECAST_EXAMPLES.items()):
        actual = client.get(route).raise_for_status().json()
        expected = json.loads((INTEGRATION / "examples" / filename).read_bytes())
        if not close(actual, expected, live=filename == "forecast_point_in_time.json"):
            raise RuntimeError(f"Forecasting example does not match live HTTP: {filename}")
        exact += actual == expected
        declarations.append(
            f"const response{index}: API.{CONTRACTS[filename]} = "
            f"{json.dumps(actual, allow_nan=False)};"
        )
        print(f"200 {route}")
    for route, status in (
        (f"{PREFIX}/artists/vybe-001/forecast?horizon_days=10", 422),
        (f"{PREFIX}/artists/vybe-001/forecast?metric=saves", 422),
        (f"{PREFIX}/artists/vybe-999/forecast", 404),
        (f"{RANKING}?limit=51", 422),
    ):
        if client.get(route).status_code != status:
            raise RuntimeError(f"Expected {status} from {route}")
        print(f"{status} {route}")
    telemetry = client.get(f"{PREFIX}/telemetry/summary").raise_for_status().json()
    if telemetry["forecast_artifact_status"] != "available":
        raise RuntimeError("Forecast artifacts are not available to the live server")
    if not telemetry["caches"]["forecast"]["misses"] or not telemetry["caches"]["forecast"]["hits"]:
        raise RuntimeError("Forecast cache telemetry did not record hits and misses")
    if any("vybe-" in route for route in telemetry["requests_by_route"]):
        raise RuntimeError("Telemetry route labels contain artist identifiers")
    declarations.append(f"const telemetry: API.TelemetrySummary = {json.dumps(telemetry)};")
    if typecheck_dir is not None:
        typecheck_dir.mkdir(parents=True, exist_ok=True)
        (typecheck_dir / "task05_types.ts").write_bytes((INTEGRATION / "types.ts").read_bytes())
        (typecheck_dir / "task05_typecheck.ts").write_text(
            "\n".join(declarations), encoding="utf-8"
        )
    return {
        "examples_verified": len(FORECAST_EXAMPLES),
        "examples_bitwise_identical": exact,
        "validation_checks": 4,
        "telemetry_forecast_outcomes": telemetry["forecast_outcomes"],
    }


def summarize(name: str, samples: list[float], note: str | None = None) -> dict[str, object]:
    result: dict[str, object] = {
        "name": name,
        "n": len(samples),
        "median_ms": round(median(samples), 2),
        "p95_ms": round(quantiles(samples, n=20, method="inclusive")[18], 2)
        if len(samples) >= 2
        else None,
        "min_ms": round(min(samples), 2),
        "max_ms": round(max(samples), 2),
    }
    if note:
        result["note"] = note
    p95 = "n/a" if result["p95_ms"] is None else f"{result['p95_ms']:.2f} ms"
    print(f"{name}, n={len(samples)}: median {result['median_ms']:.2f} ms, p95 {p95}")
    return result


def timed(client: httpx.Client, paths: list[str]) -> list[float]:
    samples = []
    for path in paths:
        start = perf_counter()
        client.get(path).raise_for_status()
        samples.append((perf_counter() - start) * 1000)
    return samples


def benchmark_http(client: httpx.Client, count: int, catalog: int) -> list[dict[str, object]]:
    artists = [f"vybe-{index:03}" for index in range(60, 60 + count)]
    forecast = f"{PREFIX}/artists/vybe-090/forecast"
    cutoffs = [END - timedelta(days=offset) for offset in range(1, count + 1)]
    results = [
        summarize(
            "Cold individual forecast at the dataset end (snapshot replay)",
            timed(client, [f"{PREFIX}/artists/{a}/forecast?horizon_days=30" for a in artists]),
        ),
        summarize(
            "Cold individual forecast at a historical cutoff (live ETS + XGBoost)",
            timed(client, [f"{forecast}?horizon_days=30&as_of={day}" for day in cutoffs]),
        ),
        summarize(
            "Cached individual forecast (same artist, metric and cutoff)",
            timed(client, [f"{forecast}?horizon_days=30&as_of={cutoffs[-1]}"] * count),
        ),
        summarize(
            "Cached forecast at another horizon and interval level (shared computation)",
            timed(
                client,
                [f"{forecast}?horizon_days=7&interval_level=95&as_of={cutoffs[-1]}"] * count,
            ),
        ),
        summarize(
            "First listeners predictive ranking at the dataset end (120 snapshot replays)",
            timed(client, [f"{RANKING}?metric=listeners&horizon_days=14"]),
            "Single sample: later requests for this metric and cutoff are cache hits. "
            "See the in-process cold ranking for repeated samples.",
        ),
        summarize(
            "Warm predictive ranking page (offset 20, limit 10)",
            timed(client, [f"{RANKING}?horizon_days=14&offset=20"] * count),
        ),
        summarize(
            "Forecasting summary at the dataset end (warm computations)",
            timed(client, [f"{PREFIX}/forecasting/summary?horizon_days=30"] * count),
        ),
    ]
    historical = [date(2025, 6, 15) - timedelta(days=offset) for offset in range(catalog)]
    results.append(
        summarize(
            "Cold predictive ranking at a historical cutoff (120 live forecasts)",
            timed(client, [f"{RANKING}?horizon_days=14&as_of={day}&limit=5" for day in historical]),
            "Bounded: catalog computations are serialized; each cutoff is cached afterwards.",
        )
    )
    results.append(
        summarize(
            "Warm predictive ranking at the same historical cutoff",
            timed(client, [f"{RANKING}?horizon_days=7&as_of={historical[-1]}"] * count),
        )
    )
    return results


def benchmark_in_process(count: int) -> list[dict[str, object]]:
    dataset = load_dataset(DATA)
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    dataset_id = dataset.summary.provenance.dataset_id
    loads = []
    for _ in range(count):
        start = perf_counter()
        bundle = ArtifactBundle(DEFAULT_ARTIFACT_DIR, dataset_id, sha256(DATA / "metrics.parquet"))
        loads.append((perf_counter() - start) * 1000)
        if bundle.status != "available" or bundle.snapshot is None:
            raise RuntimeError(f"Artifact bundle unavailable: {bundle.issues}")
    rankings = []
    for _ in range(count):
        fresh = AnalysisService(dataset, telemetry)
        service = ForecastService(fresh, telemetry, DEFAULT_ARTIFACT_DIR, DATA)
        start = perf_counter()
        predictive_ranking(
            service, "streams", 14, None, 80, "expected_growth", 100.0, None, None, 10, 0
        )
        rankings.append((perf_counter() - start) * 1000)
    analysis = AnalysisService(dataset, telemetry)
    live = ForecastService(analysis, telemetry, DEFAULT_ARTIFACT_DIR, DATA, use_snapshot=False)
    replay = ForecastService(analysis, telemetry, DEFAULT_ARTIFACT_DIR, DATA)
    catalog_live, catalog_replay = [], []
    start = perf_counter()
    for artist in dataset.artists:
        begin = perf_counter()
        live.computation(artist.artist_id, "streams", None)
        catalog_live.append((perf_counter() - begin) * 1000)
    live_total = (perf_counter() - start) * 1000
    start = perf_counter()
    for artist in dataset.artists:
        begin = perf_counter()
        replay.computation(artist.artist_id, "streams", None)
        catalog_replay.append((perf_counter() - begin) * 1000)
    replay_total = (perf_counter() - start) * 1000
    print(f"Full catalog live forecasting: {live_total / 1000:.1f} s for 120 artists")
    print(f"Full catalog snapshot replay: {replay_total:.1f} ms for 120 artists")
    return [
        summarize("Artifact bundle load with dataset and artifact checksum verification", loads),
        summarize(
            "Cold predictive ranking at the dataset end (fresh services, snapshot replay)",
            rankings,
            "120 artists replayed and ranked, plus descriptive Breakout scores for 10 entries.",
        ),
        summarize(
            "In-process live forecast computation per artist (streams, dataset end)",
            catalog_live,
            f"Full catalog total {live_total / 1000:.2f} s for 120 artists, warm Trend DNA cache "
            "not assumed.",
        ),
        summarize(
            "In-process snapshot replay per artist (streams, dataset end)",
            catalog_replay,
            f"Full catalog total {replay_total:.2f} ms for 120 artists.",
        ),
    ]


def offline_timings() -> dict[str, object]:
    """Timings recorded by the canonical training run. Reported, not re-measured here."""
    training = json.loads((DEFAULT_ARTIFACT_DIR / "evaluation/training_timings.json").read_bytes())
    report = json.loads((DEFAULT_ARTIFACT_DIR / "evaluation/report.json").read_bytes())
    manifest = json.loads((DEFAULT_ARTIFACT_DIR / "manifest.json").read_bytes())
    return {
        "source": "Recorded by scripts/train_forecasting.py and evaluate_forecasting.py "
        "during the canonical artifact build",
        "training_seconds": {key: round(value, 1) for key, value in training.items()},
        "holdout_seconds": {
            key: round(value, 1)
            for key, value in report["timings_seconds"].items()
            if key.startswith(("holdout", "ranking"))
        },
        "workers": 4,
        "xgboost_threads": manifest["threads"],
        "development_origins": len(manifest["development_origins"]),
        "global_model_training_rows": {
            f"{item['metric']}@{item['training_cutoff']}": item["training_rows"]
            for item in manifest["global_models"]
        },
    }


def main() -> None:
    """Verify live forecasting contracts and measure forecasting workloads."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--samples", type=int, choices=range(3, 11), default=6)
    parser.add_argument("--catalog-samples", type=int, choices=range(1, 4), default=2)
    parser.add_argument("--typecheck-dir", type=Path)
    parser.add_argument("--report", type=Path, help="Write measured results to this JSON file")
    parser.add_argument("--environment-note", default=None)
    args = parser.parse_args()
    started = datetime.now(UTC)
    with loopback_api() as client:
        verify(client, None)
        verify_lifecycle(client, None)
        verification = verify_forecasting(client, args.typecheck_dir)
        http = benchmark_http(client, args.samples, args.catalog_samples)
    in_process = benchmark_in_process(args.samples)
    if args.report is not None:
        payload = {
            "report_type": "forecasting_benchmarks",
            "forecasting_version": FORECASTING_VERSION,
            "measured_at": started.isoformat(timespec="seconds"),
            "data_source": "synthetic",
            "environment": {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "processor": platform.processor(),
                "cpu_count": os.cpu_count(),
                "dependencies": dependency_versions(),
                "note": args.environment_note,
            },
            "method": "Wall-clock latency from a local httpx client to a temporary uvicorn "
            "process on loopback, plus in-process service timings. Cold means the bounded "
            "in-process forecast cache had no entry for that artist, metric and cutoff.",
            "contract_verification": verification,
            "http": http,
            "in_process": in_process,
            "offline_pipeline": offline_timings(),
        }
        args.report.write_text(
            json.dumps(payload, indent=1, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
        )
        print(f"Wrote {args.report}")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
