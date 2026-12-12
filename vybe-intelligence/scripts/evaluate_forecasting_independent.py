"""Offline transfer evaluation of the frozen forecasting artifacts on an independent synthetic seed.

The canonical bundle is verified against the canonical dataset exactly as the service does. Its
2025-05-30 pooled models, frozen selection and frozen calibration are then applied, unchanged, to
features computed from a separately generated dataset. Nothing is refitted except per-series
local models (ETS and baselines), which always fit each series up to its own origin. The
production service never sees the independent dataset: it would reject the bundle for it.
"""

import argparse
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path
from time import perf_counter

import numpy as np
import polars as pl

from app.dataset import Dataset, load_dataset, sha256, validate_dataset
from app.intelligence.forecasting.artifacts import (
    DEFAULT_ARTIFACT_DIR,
    ForecastingManifest,
    GlobalArtifact,
    compatibility_issues,
    load_global,
    load_json,
    verified,
    write_json,
)
from app.intelligence.forecasting.backtest import (
    Forecasts,
    add_ensembles,
    as_index,
    evaluate,
    interval_evaluation,
    origin_scale,
    parallel_store,
    run_global,
    run_local,
)
from app.intelligence.forecasting.baselines import Values
from app.intelligence.forecasting.candidates import LOCAL_MODELS
from app.intelligence.forecasting.config import (
    BREAKOUT_EVENT_GROWTH,
    FEATURE_SCHEMA_VERSION,
    FLAT_BAND,
    HORIZONS,
    INTERVAL_LEVELS,
    MINIMUM_ACTIVITY,
    MODELS,
    ForecastMetric,
    ModelId,
    split_plan,
)
from app.intelligence.forecasting.features import FEATURE_NAMES, series_features
from app.intelligence.forecasting.intervals import (
    SCALE_FEATURE,
    interval_bounds,
    interval_score,
    residual_scale,
)
from app.intelligence.forecasting.store import FeatureStore, aligned_values
from scripts.evaluate_forecasting import profile_breakdown, ranking_evaluation
from scripts.generate_dataset import generate_dataset

ROOT = Path(__file__).resolve().parents[1]
CANONICAL_DATA = ROOT / "data" / "synthetic"
PROTOCOL_VERSION = "independent-synthetic-transfer-1.0.0"
INDEPENDENT_SEED = 20261213
# Same calendar span and weekday alignment as the canonical data: the generator's weekly cycle and
# profile curves are anchored to the day index, and the frozen models use target weekday features.
INDEPENDENT_START = date(2025, 1, 1)
DEFAULT_WORKSPACE = ROOT / ".evaluation" / f"independent-{INDEPENDENT_SEED}"
REPORT = ROOT / "docs" / "forecasting_independent_evaluation.json"
ALL_MODELS = tuple(MODELS)
SELECTED_MEMBERS = ("ensemble_ets_xgboost", "ets", "xgboost_global", "naive", "moving_average_7")
PROTECTED = (CANONICAL_DATA.resolve(), (ROOT / "artifacts").resolve())

LIMITATIONS = [
    "Both datasets come from the same generator. A new seed changes profile assignment, "
    "baselines, noise, listener and save ratios, genres and countries, but the eight profile "
    "curve shapes are fixed functions of the day index, so regime timing repeats across seeds. "
    "This tests transfer to unseen trajectories from the same process, not to a different "
    "process and not to real-world data.",
    "Evaluation origins equal the canonical final-holdout origins, so the 30-day horizon still "
    "has one origin. Per-artist forecasts from one origin share a calendar period and are "
    "correlated samples, not independent observations.",
    "The pooled models were trained on canonical targets dated on or before 2025-05-30. Because "
    "curve shapes repeat, the canonical training data contained the same regime shapes up to the "
    "equivalent day index, but never the shapes after it; the independent targets all lie after "
    "it.",
    "Selection, calibration, ensemble weights, features and event thresholds are frozen from "
    "Task 05. Nothing was tuned on these results.",
    "Behavior profiles of the independent dataset are used only for the offline breakdown "
    "after forecasting and are never model inputs or API outputs.",
]


def log(message: str) -> None:
    print(message, flush=True)


def isolated(path: Path) -> Path:
    resolved = path.resolve()
    for protected in PROTECTED:
        if resolved == protected or protected in resolved.parents:
            raise ValueError(f"Independent workspace must be outside {protected}")
    return resolved


def frozen_protocol(manifest: ForecastingManifest, seed: int) -> dict[str, object]:
    plan = split_plan(manifest.dataset_start, manifest.dataset_end)
    return {
        "protocol_version": PROTOCOL_VERSION,
        "independent_seed": seed,
        "independent_start": INDEPENDENT_START.isoformat(),
        "generator": "scripts/generate_dataset.py (unchanged), 120 artists x 180 days",
        "frozen_artifacts": {
            "forecasting_version": manifest.forecasting_version,
            "feature_schema_version": manifest.feature_schema_version,
            "calibration_version": manifest.calibration_version,
            "selection_rule_version": manifest.selection_rule_version,
            "pooled_model_training_cutoff": plan.holdout_origin.isoformat(),
            "selection_sha256": manifest.selection.sha256,
            "calibration_sha256": manifest.calibration.sha256,
        },
        "origins_by_horizon": {
            str(h): [d.isoformat() for d in plan.holdout_origins[h]] for h in HORIZONS
        },
        "metrics": list(manifest.metrics),
        "models": list(ALL_MODELS),
        "local_refits": "Per-series naive, seasonal naive, moving average, robust trend and ETS "
        "(AICc over the frozen ANN/AAdN/ANA/AAdA set) fitted on each series up to its origin.",
        "targets": {
            "point": "Daily values at origin + 1..h",
            "growth": "Mean of the last 7 forecast days / mean of the 7 days ending at the origin",
            "directional_classes": f"up/flat/down, flat within +/-{FLAT_BAND:.0%} on log1p",
            "breakout_event": f"Realised end-block growth >= {BREAKOUT_EVENT_GROWTH:.0%} with a "
            f"7-day baseline >= {MINIMUM_ACTIVITY:.0f} per day",
        },
        "interval_score": "Winkler score per daily point, mean over points, and relative to the "
        "mean actual value of the same points",
        "runs": "Executed once. Results are not used to change any model, threshold or rule.",
    }


def verify_canonical(artifact_dir: Path) -> tuple[ForecastingManifest, dict, dict, dict]:
    """Verify the bundle exactly as the service does, against the canonical dataset."""
    canonical = load_dataset(CANONICAL_DATA)
    manifest = ForecastingManifest.model_validate_json(
        (artifact_dir / "manifest.json").read_bytes()
    )
    issues = compatibility_issues(
        manifest,
        canonical.summary.provenance.dataset_id,
        sha256(CANONICAL_DATA / "metrics.parquet"),
    )
    if issues:
        raise RuntimeError(f"Canonical artifacts are not intact: {issues}")
    if manifest.feature_names != list(FEATURE_NAMES):
        raise RuntimeError("Feature schema mismatch")
    if any("profile" in name for name in FEATURE_NAMES):
        raise RuntimeError("Behavior labels must not be features")
    if manifest.evaluation is None or manifest.holdout_predictions is None:
        raise RuntimeError("Frozen holdout evaluation is missing")
    report = load_json(artifact_dir, manifest.evaluation)
    return (
        manifest,
        load_json(artifact_dir, manifest.selection),
        load_json(artifact_dir, manifest.calibration),
        report,
    )


def frozen_record(
    manifest: ForecastingManifest, metric: str, cutoff: date, first_origin: date
) -> GlobalArtifact:
    """The pooled model trained at the canonical holdout cutoff, never one trained later."""
    record = next(
        item
        for item in manifest.global_models
        if item.metric == metric and item.training_cutoff == cutoff
    )
    if record.training_cutoff > first_origin:
        raise ValueError("Pooled model training cutoff is after the first evaluation origin")
    return record


def independent_dataset(workspace: Path, seed: int) -> Dataset:
    directory = workspace / "dataset"
    if not directory.exists():
        generate_dataset(directory, seed, INDEPENDENT_START)
    validate_dataset(directory)
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if manifest["seed"] != seed:
        raise RuntimeError("Workspace holds a dataset from a different seed")
    return load_dataset(directory)


def difference_audit(
    canonical: Dataset, independent: Dataset, data_dirs: tuple[Path, Path]
) -> dict:
    """Show how far the seeds diverge, and where the generator repeats itself."""
    result: dict[str, object] = {}
    left = canonical.metrics.sort("artist_id", "date")
    right = independent.metrics.sort("artist_id", "date")
    a = np.log1p(left["streams"].to_numpy().reshape(-1, 180).astype(float))
    b = np.log1p(right["streams"].to_numpy().reshape(-1, 180).astype(float))
    correlations = [float(np.corrcoef(x, y)[0, 1]) for x, y in zip(a, b, strict=True)]
    result["identical_streams_value_share"] = float((left["streams"] == right["streams"]).mean())
    result["streams_same_artist_id_log_correlation_median"] = float(np.median(correlations))
    result["streams_same_artist_id_mean_abs_log_difference"] = float(np.mean(np.abs(a - b)))
    result["artist_mean_streams_rank_correlation"] = float(
        np.corrcoef(np.argsort(np.argsort(a.mean(axis=1))), np.argsort(np.argsort(b.mean(axis=1))))[
            0, 1
        ]
    )
    labels = [dict(pl.read_parquet(d / "evaluation.parquet").iter_rows()) for d in data_dirs]
    same = sum(labels[0][artist] == labels[1][artist] for artist in labels[0])
    result["same_profile_by_artist_id_share"] = same / len(labels[0])
    shapes = {}
    for profile in sorted(set(labels[0].values())):
        curves = []
        for side, matrix in ((0, a), (1, b)):
            ids = sorted(artist for artist, label in labels[side].items() if label == profile)
            rows = [int(artist.split("-")[1]) - 1 for artist in ids]
            normalized = np.expm1(matrix[rows]) / np.expm1(matrix[rows]).mean(axis=1, keepdims=True)
            curves.append(normalized.mean(axis=0))
        shapes[profile] = float(np.corrcoef(curves[0], curves[1])[0, 1])
    result["profile_mean_shape_correlation_offline"] = shapes
    result["interpretation"] = (
        "Trajectories differ per artist, but each profile's mean normalized shape is nearly "
        "identical across seeds because the generator's curves are fixed functions of time."
    )
    return result


def score_intervals(
    cells: list[tuple[Values, Values, float]], calibration: dict, horizon: int
) -> dict[str, object]:
    """Coverage and Winkler score for frozen bands over (point, actual, scale) cells."""
    result: dict[str, object] = {}
    for level in INTERVAL_LEVELS:
        quantiles = np.array(
            [
                np.nan if row[f"q{level}"] is None else row[f"q{level}"]
                for row in calibration["steps"][:horizon]
            ]
        )
        if not cells or not np.all(np.isfinite(quantiles)):
            result[str(level)] = {"available": False}
            continue
        lowers, uppers, actuals, points = [], [], [], []
        for point, actual, scale in cells:
            lower, upper = interval_bounds(point, quantiles * scale)
            lowers.append(lower)
            uppers.append(upper)
            actuals.append(actual)
            points.append(point)
        lower, upper, actual, point = (
            np.concatenate(item) for item in (lowers, uppers, actuals, points)
        )
        scores = interval_score(lower, upper, actual, 1 - level / 100)
        result[str(level)] = {
            "available": True,
            "nominal_coverage": level / 100,
            "daily_points": int(len(actual)),
            "daily_empirical_coverage": float(np.mean((actual >= lower) & (actual <= upper))),
            "below_lower_share": float(np.mean(actual < lower)),
            "above_upper_share": float(np.mean(actual > upper)),
            "mean_width": float(np.mean(upper - lower)),
            "mean_relative_width": float(np.mean((upper - lower) / np.maximum(point, 1.0))),
            "mean_interval_score": float(np.mean(scores)),
            "relative_interval_score": float(np.mean(scores) / np.mean(actual)),
        }
    return result


def store_cells(
    store: FeatureStore,
    forecasts: Forecasts,
    metric: ForecastMetric,
    model: ModelId,
    origins: tuple[int, ...],
    horizon: int,
) -> list[tuple[Values, Values, float]]:
    cells = []
    for origin in origins:
        for position, artist in enumerate(store.artists):
            path = forecasts.get((metric, model, position, origin))
            actual = artist.values[metric][origin + 1 : origin + 1 + horizon]
            scale = origin_scale(store, metric, position, origin)
            if path is None or scale is None or len(actual) < horizon:
                continue
            if np.all(np.isfinite(actual)):
                cells.append((path[:horizon], actual, scale))
    return cells


def canonical_interval_scores(
    artifact_dir: Path,
    manifest: ForecastingManifest,
    calibration: dict,
    selection: dict,
    report: dict,
) -> dict[str, object]:
    """Winkler scores on the frozen canonical holdout predictions. No model is re-run."""
    predictions = pl.read_parquet(verified(artifact_dir, manifest.holdout_predictions))
    canonical = load_dataset(CANONICAL_DATA)
    start, end = canonical.summary.start_date, canonical.summary.end_date
    rows = canonical.metrics.partition_by("artist_id", as_dict=True)
    plan = split_plan(start, end)
    result: dict[str, dict] = {}
    for metric in manifest.metrics:
        scales = {
            artist_id: series_features(aligned_values(frame, metric, start, end))[SCALE_FEATURE]
            for (artist_id,), frame in rows.items()
        }
        result[metric] = {}
        for horizon in HORIZONS:
            result[metric][str(horizon)] = {}
            models = dict.fromkeys(
                (selection[metric][str(horizon)]["selected_model"], *SELECTED_MEMBERS)
            )
            for model in models:
                cells = []
                subset = predictions.filter(
                    (pl.col("metric") == metric)
                    & (pl.col("model_id") == model)
                    & (pl.col("step") <= horizon)
                    & pl.col("origin").is_in(plan.holdout_origins[horizon])
                ).sort("artist_id", "origin", "step")
                for (artist_id, origin), group in subset.group_by(
                    "artist_id", "origin", maintain_order=True
                ):
                    index = (origin - start).days
                    scale = residual_scale(float(scales[artist_id][index]))
                    if scale is None or group.height < horizon:
                        continue
                    cells.append((group["predicted"].to_numpy(), group["actual"].to_numpy(), scale))
                scored = score_intervals(cells, calibration[metric][model], horizon)
                frozen = report["holdout_intervals"][metric][str(horizon)][model]
                for level, item in scored.items():
                    if item.get("available") and frozen[level].get("available"):
                        item["matches_frozen_report_coverage"] = bool(
                            abs(
                                item["daily_empirical_coverage"]
                                - frozen[level]["daily_empirical_coverage"]
                            )
                            < 1e-12
                        )
                result[metric][str(horizon)][model] = scored
    return result


def compare(independent: dict, canonical: dict, model: str) -> dict[str, object]:
    def skill(scores: dict, reference: str) -> float | None:
        base = scores[reference]["mase"]
        return None if not base else 1 - scores[model]["mase"] / base

    ind, can = independent["models"], canonical["models"]
    return {
        "model": model,
        "canonical_holdout_mase": can[model]["mase"],
        "independent_mase": ind[model]["mase"],
        "canonical_holdout_wape": can[model]["wape"],
        "independent_wape": ind[model]["wape"],
        "canonical_holdout_directional_accuracy": can[model]["directional_accuracy"],
        "independent_directional_accuracy": ind[model]["directional_accuracy"],
        "canonical_skill_vs_naive": skill(can, "naive"),
        "independent_skill_vs_naive": skill(ind, "naive"),
        "canonical_skill_vs_seasonal_naive": skill(can, "seasonal_naive"),
        "independent_skill_vs_seasonal_naive": skill(ind, "seasonal_naive"),
        "canonical_skill_vs_moving_average_7": skill(can, "moving_average_7"),
        "independent_skill_vs_moving_average_7": skill(ind, "moving_average_7"),
        "independent_worse_than_naive": ind[model]["mase"] > ind["naive"]["mase"],
        "skill_definition": "1 - model macro MASE / reference macro MASE on identical cells",
    }


def main() -> int:
    """Run the frozen independent-seed transfer evaluation once and write the report."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE)
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument("--seed", type=int, default=INDEPENDENT_SEED)
    parser.add_argument(
        "--workers", type=int, choices=range(1, 9), default=min(4, os.cpu_count() or 1)
    )
    parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    timings: dict[str, float] = {}
    total = perf_counter()
    workspace = isolated(args.workspace)
    workspace.mkdir(parents=True, exist_ok=True)

    manifest, selection, calibration, canonical_report = verify_canonical(args.artifacts)
    protocol = frozen_protocol(manifest, args.seed)
    protocol_path = workspace / "protocol.json"
    if protocol_path.exists():
        if json.loads(protocol_path.read_bytes()) != protocol:
            raise RuntimeError("Workspace protocol differs from the frozen protocol")
    else:
        write_json(protocol_path, protocol)
    log(f"Protocol {PROTOCOL_VERSION} frozen at {protocol_path}")

    start = perf_counter()
    dataset = independent_dataset(workspace, args.seed)
    timings["generate_and_validate_s"] = perf_counter() - start
    data_dir = workspace / "dataset"
    canonical = load_dataset(CANONICAL_DATA)
    if dataset.summary.provenance.dataset_id == canonical.summary.provenance.dataset_id:
        raise RuntimeError("Independent dataset must have its own identity")
    if sha256(data_dir / "metrics.parquet") == sha256(CANONICAL_DATA / "metrics.parquet"):
        raise RuntimeError("Independent metrics are byte-identical to the canonical metrics")
    plan = split_plan(dataset.summary.start_date, dataset.summary.end_date)
    if plan.holdout_origin != manifest.holdout_origin:
        raise RuntimeError("Independent calendar does not match the frozen split")
    audit = difference_audit(canonical, dataset, (CANONICAL_DATA, data_dir))
    log(f"Independent dataset {dataset.summary.provenance.dataset_id} validated")

    metrics: tuple[ForecastMetric, ...] = tuple(manifest.metrics)
    start = perf_counter()
    store = parallel_store(data_dir, metrics, args.workers)
    timings["feature_store_s"] = perf_counter() - start
    origins = {h: as_index(store, plan.holdout_origins[h]) for h in HORIZONS}
    union = sorted({origin for values in origins.values() for origin in values})
    forecasts = Forecasts()
    start = perf_counter()
    run_local(
        store, [(m, o) for m in metrics for o in union], LOCAL_MODELS, forecasts, args.workers
    )
    timings["local_models_s"] = perf_counter() - start
    start = perf_counter()
    for metric in metrics:
        record = frozen_record(manifest, metric, plan.holdout_origin, store.day(union[0]))
        models = load_global(args.artifacts, record)
        for origin in union:
            run_global(store, metric, origin, models, forecasts)
        add_ensembles(store, metric, union, forecasts)
    timings["frozen_global_models_s"] = perf_counter() - start
    log("Forecasts computed from frozen artifacts")

    start = perf_counter()
    results: dict[str, dict] = {}
    for metric in metrics:
        results[metric] = {}
        for horizon in HORIZONS:
            key = str(horizon)
            selected = selection[metric][key]["selected_model"]
            overall = evaluate(store, forecasts, metric, origins[horizon], horizon, ALL_MODELS)
            per_origin = {
                store.day(origin).isoformat(): {
                    model: {
                        name: item["models"][model].get(name)
                        for name in ("series", "mase", "wape", "directional_accuracy")
                    }
                    for model in dict.fromkeys((selected, *SELECTED_MEMBERS))
                }
                for origin in origins[horizon]
                if (item := evaluate(store, forecasts, metric, (origin,), horizon, ALL_MODELS))
            }
            intervals = {
                model: interval_evaluation(
                    store,
                    forecasts,
                    metric,
                    model,
                    origins[horizon],
                    horizon,
                    calibration[metric][model],
                )
                for model in dict.fromkeys((selected, *SELECTED_MEMBERS))
            }
            scores = {
                model: score_intervals(
                    store_cells(store, forecasts, metric, model, origins[horizon], horizon),
                    calibration[metric][model],
                    horizon,
                )
                for model in dict.fromkeys((selected, *SELECTED_MEMBERS))
            }
            results[metric][key] = {
                "selected_model": selected,
                "origins": [store.day(o).isoformat() for o in origins[horizon]],
                "forecast_paths_per_model": overall["eligible_cells"],
                "evaluated_daily_points_per_model": overall["models"][selected].get("points"),
                "excluded_cells": {
                    model: overall["eligible_cells"] - overall["models"][model]["produced_cells"]
                    for model in ALL_MODELS
                },
                "overall": overall,
                "per_origin": per_origin,
                "comparison_with_canonical_holdout": compare(
                    overall, canonical_report["holdout"][metric][key], selected
                ),
                "intervals": intervals,
                "interval_scores": scores,
            }
            ind = overall["models"][selected]["mase"]
            log(
                f"Independent {metric} {horizon}d: {selected} MASE {ind:.3f}, naive "
                f"{overall['models']['naive']['mase']:.3f} (canonical "
                f"{canonical_report['holdout'][metric][key]['models'][selected]['mase']:.3f})"
            )
    timings["forecast_and_interval_metrics_s"] = perf_counter() - start

    start = perf_counter()
    rankings = {
        metric: ranking_evaluation(
            store, dataset, forecasts, selection, calibration, metric, origins
        )
        for metric in metrics
    }
    timings["ranking_evaluation_s"] = perf_counter() - start
    profiles = {
        metric: {
            str(horizon): profile_breakdown(
                store,
                forecasts,
                data_dir,
                metric,
                origins[horizon],
                horizon,
                tuple(dict.fromkeys(("ensemble_ets_xgboost", "naive", "ets", "xgboost_global"))),
            )
            for horizon in HORIZONS
        }
        for metric in metrics
    }
    start = perf_counter()
    canonical_scores = canonical_interval_scores(
        args.artifacts, manifest, calibration, selection, canonical_report
    )
    timings["canonical_interval_scores_s"] = perf_counter() - start
    timings["total_s"] = perf_counter() - total

    report = {
        "report_type": "independent_synthetic_transfer_evaluation",
        "completion_status": "complete",
        "protocol": protocol,
        "protocol_sha256": sha256(protocol_path),
        "evaluated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "data_source": "synthetic",
        "canonical": {
            "dataset_id": canonical.summary.provenance.dataset_id,
            "dataset_sha256": {
                name: sha256(CANONICAL_DATA / name)
                for name in (
                    "artists.json",
                    "metrics.parquet",
                    "evaluation.parquet",
                    "manifest.json",
                )
            },
            "artifact_sha256": {
                "manifest.json": sha256(args.artifacts / "manifest.json"),
                **{
                    file.path: file.sha256
                    for record in manifest.global_models
                    if record.training_cutoff == plan.holdout_origin
                    for file in (record.xgboost, record.ridge)
                },
                manifest.selection.path: manifest.selection.sha256,
                manifest.calibration.path: manifest.calibration.sha256,
                manifest.evaluation.path: manifest.evaluation.sha256,
            },
        },
        "independent": {
            "dataset_id": dataset.summary.provenance.dataset_id,
            "seed": args.seed,
            "start_date": dataset.summary.start_date.isoformat(),
            "end_date": dataset.summary.end_date.isoformat(),
            "generated_artists": len(dataset.artists),
            "days_per_artist": dataset.summary.days_per_artist,
            "dataset_sha256": {
                name: sha256(data_dir / name)
                for name in (
                    "artists.json",
                    "metrics.parquet",
                    "evaluation.parquet",
                    "manifest.json",
                )
            },
            "storage": "Regenerable workspace outside data/ and artifacts/ (git-ignored). "
            "Not committed.",
            "difference_audit": audit,
        },
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "sample_independence": "Each origin contributes one forecast per artist. Forecasts from "
        "the same origin share one period and the same generator regime timing, so they are "
        "correlated. Origins 7 days apart have overlapping 14-day target windows.",
        "forecasts": results,
        "predictive_ranking": rankings,
        "canonical_holdout_interval_scores": canonical_scores,
        "profile_breakdown_offline": profiles,
        "timings_seconds": timings,
        "limitations": LIMITATIONS,
    }
    write_json(args.report, report)
    log(f"Independent evaluation complete in {timings['total_s']:.1f} s -> {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
