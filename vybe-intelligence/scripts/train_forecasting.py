"""Development backtest, frozen selection and calibration, then serving model fits."""

import argparse
import os
import shutil
import sys
from pathlib import Path
from time import perf_counter

from app.core.telemetry import Telemetry
from app.dataset import load_dataset, sha256
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.artifacts import (
    DEFAULT_ARTIFACT_DIR,
    ForecastingManifest,
    GlobalArtifact,
    artifact_file,
    dependency_versions,
    save_global,
    write_json,
)
from app.intelligence.forecasting.backtest import (
    Forecasts,
    add_ensembles,
    as_index,
    calibration_table,
    evaluate,
    parallel_store,
    run_global,
    run_local,
    train_global,
)
from app.intelligence.forecasting.candidates import LOCAL_MODELS
from app.intelligence.forecasting.config import (
    CALIBRATION_VERSION,
    DEFAULT_THREADS,
    FEATURE_SCHEMA_VERSION,
    FORECASTING_VERSION,
    HORIZONS,
    INTERVAL_LEVELS,
    MODELS,
    SEED,
    SELECTION_RULE_VERSION,
    SELECTION_TOLERANCE,
    XGBOOST_BASE,
    XGBOOST_SEARCH,
    ForecastMetric,
    SplitPlan,
    split_plan,
)
from app.intelligence.forecasting.features import FEATURE_NAMES
from app.intelligence.forecasting.selection import select_model
from app.intelligence.forecasting.service import ForecastService
from app.intelligence.forecasting.snapshot import (
    SNAPSHOT_FORMAT,
    ServingSnapshot,
    SnapshotEntry,
    bound_artifacts,
    encode_paths,
)
from app.intelligence.forecasting.store import FeatureStore, TrainingDesign, training_design

ROOT = Path(__file__).resolve().parents[1]
ALL_MODELS = tuple(MODELS)


def log(message: str) -> None:
    print(message, flush=True)


def development_stage(
    store: FeatureStore,
    designs: dict[ForecastMetric, TrainingDesign],
    plan: SplitPlan,
    metrics: tuple[ForecastMetric, ...],
    threads: int,
    seed: int,
    workers: int,
    timings: dict[str, float],
) -> tuple[Forecasts, dict, dict]:
    """Rolling-origin development forecasts. Every global model is refit at each origin."""
    origins = as_index(store, plan.development_origins)
    forecasts = Forecasts()
    start = perf_counter()
    run_local(store, [(m, o) for m in metrics for o in origins], LOCAL_MODELS, forecasts, workers)
    timings["development_local_models_s"] = perf_counter() - start
    log(f"Local development forecasts: {timings['development_local_models_s']:.1f} s")
    search: dict[str, list[dict]] = {metric: [] for metric in metrics}
    candidates = []
    start = perf_counter()
    for index, configuration in enumerate(XGBOOST_SEARCH):
        trial = Forecasts()
        for metric in metrics:
            for origin in origins:
                models = train_global(designs[metric], store, origin, configuration, threads, seed)
                run_global(store, metric, origin, models, trial)
            scores = {}
            for horizon in HORIZONS:
                result = evaluate(
                    store,
                    trial,
                    metric,
                    as_index(store, plan.development_for(horizon)),
                    horizon,
                    ("xgboost_global",),
                )
                scores[str(horizon)] = result["models"]["xgboost_global"]["mase"]
            search[metric].append(
                {
                    "configuration": configuration,
                    "development_macro_mase": scores,
                    "mean_development_macro_mase": sum(scores.values()) / len(scores),
                }
            )
            log(f"XGBoost search {index} {metric}: {scores}")
        candidates.append(trial)
    timings["development_global_models_s"] = perf_counter() - start
    chosen = {}
    for metric in metrics:
        best = min(
            range(len(XGBOOST_SEARCH)),
            key=lambda index, metric=metric: (
                search[metric][index]["mean_development_macro_mase"],
                index,
            ),
        )
        chosen[metric] = best
        for key, path in candidates[best].paths.items():
            if key[0] == metric:
                forecasts.paths[key] = path
        for key, reason in candidates[best].failures.items():
            if key[0] == metric:
                forecasts.failures[key] = reason
        add_ensembles(store, metric, origins, forecasts)
    return forecasts, search, chosen


def write_snapshot(data_dir: Path, output: Path) -> None:
    """Store the runtime service's own dataset-end paths so latest-cutoff requests skip refits."""
    start = perf_counter()
    dataset = load_dataset(data_dir)
    telemetry = Telemetry(enabled=False, dataset_load_ms=None)
    service = ForecastService(
        AnalysisService(dataset, telemetry), telemetry, output, data_dir, use_snapshot=False
    )
    manifest = service.bundle.manifest
    if manifest is None:
        raise SystemExit(f"Artifacts in {output} are unusable: {service.bundle.issues}")
    cutoff = dataset.summary.end_date
    artists: dict[str, dict[str, SnapshotEntry]] = {}
    for metric in manifest.metrics:
        artists[metric] = {}
        for artist in dataset.artists:
            computation = service.computation(artist.artist_id, metric, cutoff)
            if computation.unavailable_reason is not None:
                continue
            artists[metric][artist.artist_id] = SnapshotEntry(
                paths=encode_paths(computation.paths),
                global_cutoff=computation.global_cutoff,
                scale=computation.scale,
                ets_configuration=computation.ets_configuration,
                ets_convergence_warning=computation.ets_convergence_warning,
            )
    snapshot = ServingSnapshot(
        snapshot_format=SNAPSHOT_FORMAT,
        forecasting_version=FORECASTING_VERSION,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        calibration_version=CALIBRATION_VERSION,
        dataset_id=manifest.dataset_id,
        dataset_metrics_sha256=manifest.dataset_metrics_sha256,
        as_of=cutoff,
        bound_artifacts=bound_artifacts(manifest),
        artists=artists,
    )
    path = output / "serving" / "snapshot.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(snapshot.model_dump_json() + "\n", encoding="utf-8", newline="\n")
    manifest = manifest.model_copy(update={"serving_snapshot": artifact_file(output, path)})
    write_json(output / "manifest.json", manifest.model_dump(mode="json"))
    count = sum(len(items) for items in artists.values())
    elapsed = perf_counter() - start
    log(f"Serving snapshot: {count} artist-metric entries at {cutoff} in {elapsed:.1f} s")


def main() -> int:
    """Run development model selection, calibration and serving fits."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/synthetic")
    parser.add_argument("--output", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument(
        "--metrics", nargs="+", choices=("streams", "listeners"), default=["streams", "listeners"]
    )
    parser.add_argument("--threads", type=int, choices=range(1, 17), default=DEFAULT_THREADS)
    parser.add_argument(
        "--workers", type=int, choices=range(1, 17), default=min(4, os.cpu_count() or 1)
    )
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--skip-holdout", action="store_true")
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Development smoke run on the first 16 artists. Requires a non-default --output.",
    )
    parser.add_argument(
        "--docs-report",
        action="store_true",
        help="Also write docs/forecasting_evaluation.json (canonical run only)",
    )
    parser.add_argument(
        "--snapshot-only",
        action="store_true",
        help="Only rebuild the dataset-end serving snapshot from the existing artifacts",
    )
    args = parser.parse_args()
    if args.snapshot_only:
        write_snapshot(args.data_dir, args.output)
        return 0
    if args.fast and args.output.resolve() == DEFAULT_ARTIFACT_DIR.resolve():
        parser.error("--fast must write to a non-default --output")
    if args.fast and args.docs_report:
        parser.error("--fast cannot write the documentation report")
    limit = 16 if args.fast else None
    metrics: tuple[ForecastMetric, ...] = tuple(args.metrics)
    timings: dict[str, float] = {}
    total = perf_counter()
    dataset = load_dataset(args.data_dir)
    plan = split_plan(dataset.summary.start_date, dataset.summary.end_date)
    log(f"Development origins: {[d.isoformat() for d in plan.development_origins]}")
    log(f"Holdout origin: {plan.holdout_origin}")

    start = perf_counter()
    store = parallel_store(args.data_dir, metrics, args.workers, limit)
    timings["feature_store_s"] = perf_counter() - start
    log(f"Feature store: {timings['feature_store_s']:.1f} s")
    designs = {metric: training_design(store, metric) for metric in metrics}

    forecasts, search, chosen = development_stage(
        store, designs, plan, metrics, args.threads, args.seed, args.workers, timings
    )
    development: dict[str, dict] = {}
    selection: dict[str, dict] = {}
    calibration: dict[str, dict] = {}
    holdout_index = store.index(plan.holdout_origin)
    development_indices = as_index(store, plan.development_origins)
    for metric in metrics:
        development[metric] = {}
        selection[metric] = {}
        for horizon in HORIZONS:
            result = evaluate(
                store,
                forecasts,
                metric,
                as_index(store, plan.development_for(horizon)),
                horizon,
                ALL_MODELS,
            )
            development[metric][str(horizon)] = result
            scores = {model: result["models"][model]["mase"] for model in ALL_MODELS}
            coverage = {model: result["models"][model]["coverage"] for model in ALL_MODELS}
            selected, near, reason = select_model(scores, coverage)
            selection[metric][str(horizon)] = {
                "selected_model": selected,
                "selection_reason": reason,
                "validation_metric": "development_macro_mase",
                "tolerance": SELECTION_TOLERANCE,
                "near_best_models": near,
                "candidate_scores": scores,
                "candidate_coverage": coverage,
                "evaluation_cells": result["common_cells"],
                "development_origins": result["origins"],
                "selection_scope": "global_per_metric_and_horizon",
                "selection_cutoff": plan.holdout_origin.isoformat(),
            }
            log(f"Selected {metric} {horizon}d: {selected} ({reason})")
        calibration[metric] = {
            model: calibration_table(
                store, forecasts, metric, model, development_indices, holdout_index, HORIZONS
            )
            for model in ALL_MODELS
        }

    output: Path = args.output
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    write_json(output / "selection.json", selection)
    write_json(output / "calibration.json", calibration)
    write_json(
        output / "evaluation" / "development.json",
        {
            "development": development,
            "xgboost_search": search,
            "ets_configurations": {
                metric: {
                    name: sum(
                        1
                        for (item_metric, _, _), value in forecasts.ets_configurations.items()
                        if item_metric == metric and value == name
                    )
                    for name in ("ANN", "AAdN", "ANA", "AAdA")
                }
                for metric in metrics
            },
        },
    )

    start = perf_counter()
    records = []
    for metric in metrics:
        configuration = XGBOOST_SEARCH[chosen[metric]]
        for cutoff in (holdout_index, store.index(plan.end_date)):
            models = train_global(
                designs[metric], store, cutoff, configuration, args.threads, args.seed
            )
            booster, ridge = save_global(output, metric, models)
            features, _ = designs[metric].through(cutoff)
            records.append(
                GlobalArtifact(
                    metric=metric,
                    training_start=store.start_date,
                    training_cutoff=store.day(cutoff),
                    training_rows=len(features),
                    xgboost_configuration={
                        **XGBOOST_BASE,
                        **configuration,
                        "nthread": args.threads,
                        "seed": args.seed,
                    },
                    xgboost=booster,
                    ridge=ridge,
                )
            )
            log(f"Serving models {metric} cutoff {store.day(cutoff)}: {len(features)} rows")
    timings["serving_fit_s"] = perf_counter() - start
    timings["training_total_s"] = perf_counter() - total
    write_json(output / "evaluation" / "training_timings.json", timings)
    manifest = ForecastingManifest(
        forecasting_version=FORECASTING_VERSION,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        calibration_version=CALIBRATION_VERSION,
        selection_rule_version=SELECTION_RULE_VERSION,
        dataset_id=dataset.summary.provenance.dataset_id,
        dataset_metrics_sha256=sha256(args.data_dir / "metrics.parquet"),
        dataset_start=dataset.summary.start_date,
        dataset_end=dataset.summary.end_date,
        metrics=list(metrics),
        horizons=list(HORIZONS),
        interval_levels=list(INTERVAL_LEVELS),
        development_origins=list(plan.development_origins),
        holdout_origin=plan.holdout_origin,
        holdout_origins={str(h): list(days) for h, days in plan.holdout_origins.items()},
        selection_cutoff=plan.holdout_origin,
        feature_names=list(FEATURE_NAMES),
        seed=args.seed,
        threads=args.threads,
        xgboost_search=list(XGBOOST_SEARCH),
        global_models=records,
        selection=artifact_file(output, output / "selection.json"),
        calibration=artifact_file(output, output / "calibration.json"),
        evaluation=None,
        holdout_predictions=None,
        dependencies=dependency_versions(),
        generated_by="scripts/train_forecasting.py",
        committed=output.resolve() == DEFAULT_ARTIFACT_DIR.resolve(),
        artist_limit=limit,
    )
    write_json(output / "manifest.json", manifest.model_dump(mode="json"))
    log(f"Training complete in {timings['training_total_s']:.1f} s")
    if not args.skip_holdout:
        from scripts.evaluate_forecasting import run_holdout

        run_holdout(store, dataset, args.data_dir, output, args.workers, args.docs_report)
    write_snapshot(args.data_dir, output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
