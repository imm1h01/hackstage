"""Final holdout evaluation with frozen selection, calibration and holdout-cutoff models."""

import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from time import perf_counter

import numpy as np
import polars as pl

from app.core.telemetry import Telemetry
from app.dataset import Dataset, load_dataset
from app.intelligence.analysis import AnalysisService
from app.intelligence.forecasting.artifacts import (
    DEFAULT_ARTIFACT_DIR,
    ForecastingManifest,
    artifact_file,
    load_global,
    load_json,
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
from app.intelligence.forecasting.candidates import LOCAL_MODELS
from app.intelligence.forecasting.config import (
    BREAKOUT_EVENT_GROWTH,
    CONTEXT_WINDOW,
    FLAT_BAND,
    GROWTH_BLOCK_DAYS,
    HORIZONS,
    MINIMUM_ACTIVITY,
    MODELS,
    split_plan,
)
from app.intelligence.forecasting.ranking import is_event, ranking_metrics
from app.intelligence.forecasting.store import FeatureStore

ROOT = Path(__file__).resolve().parents[1]
ALL_MODELS = tuple(MODELS)
DOCS_REPORT = ROOT / "docs" / "forecasting_evaluation.json"
LIMITATIONS = [
    "All observations are synthetic. These results do not estimate real-world forecasting "
    "accuracy for any artist or market.",
    "Tasks 03 and 04 analysed the same synthetic dataset. The final holdout was untouched by "
    "Task 05 selection, calibration and tuning, but it is not pristine with respect to all "
    "earlier project work.",
    "Selection and calibration are global per metric and horizon. Per-artist selection was not "
    "attempted because each artist has at most 11 development origins.",
    "The 30-day holdout has one origin (one forecast per artist), so its metrics have high "
    "sampling variance.",
    "Split-conformal intervals assume exchangeable residuals. Daily series are dependent and "
    "regimes shift, so nominal coverage is not guaranteed.",
    "Point forecasts are on the log1p scale, mapped back without a mean bias correction. They "
    "approximate a conditional median, so path totals approximate expected totals but are not "
    "unbiased estimates of them.",
    "Behavior profiles are joined only after forecasting for offline breakdowns. They are never "
    "model inputs.",
]


def log(message: str) -> None:
    print(message, flush=True)


def predictive_growth(path: np.ndarray, baseline: float, horizon: int) -> float | None:
    if baseline < 1:
        return None
    return float(np.mean(path[horizon - GROWTH_BLOCK_DAYS : horizon]) / baseline - 1)


def ranking_evaluation(
    store: FeatureStore,
    dataset: Dataset,
    forecasts: Forecasts,
    selection: dict,
    calibration: dict,
    metric: str,
    origins_by_horizon: dict[int, tuple[int, ...]],
) -> dict[str, object]:
    """Compare predictive and descriptive orderings against realized end-block growth."""
    analysis = AnalysisService(dataset, Telemetry(enabled=False, dataset_load_ms=None))
    result: dict[str, object] = {}
    for horizon, origins in origins_by_horizon.items():
        model = selection[metric][str(horizon)]["selected_model"]
        block_q = calibration[metric][model]["end_block"][str(horizon)]["q80"]
        per_origin = []
        for origin in origins:
            day = store.day(origin)
            realized, events, cohort = {}, set(), []
            orderings: dict[str, dict[str, float]] = {
                name: {}
                for name in (
                    "predictive_expected_growth",
                    "predictive_conservative_growth",
                    "heuristic_breakout_score",
                    "momentum_feature",
                    "recent_relative_growth",
                    "absolute_popularity",
                )
            }
            for position, artist in enumerate(store.artists):
                values = artist.values[metric]
                history = values[: origin + 1]
                baseline = float(np.mean(history[-GROWTH_BLOCK_DAYS:]))
                future = values[origin + horizon - GROWTH_BLOCK_DAYS + 1 : origin + horizon + 1]
                if baseline < MINIMUM_ACTIVITY or len(future) < GROWTH_BLOCK_DAYS:
                    continue
                artist_id = artist.artist_id
                cohort.append(artist_id)
                realized[artist_id] = float(np.mean(future)) / baseline - 1
                if is_event(baseline, realized[artist_id]):
                    events.add(artist_id)
                path = forecasts.get((metric, model, position, origin))
                growth = None if path is None else predictive_growth(path, baseline, horizon)
                if growth is not None:
                    orderings["predictive_expected_growth"][artist_id] = growth
                    scale = origin_scale(store, metric, position, origin)
                    if block_q is not None and scale is not None:
                        block = float(np.mean(path[horizon - GROWTH_BLOCK_DAYS : horizon]))
                        lower = float(np.expm1(np.log1p(block) - block_q * scale))
                        orderings["predictive_conservative_growth"][artist_id] = (
                            lower / baseline - 1
                        )
                breakout = analysis.breakout(artist_id, CONTEXT_WINDOW, day)
                if breakout.final_score is not None:
                    orderings["heuristic_breakout_score"][artist_id] = breakout.final_score
                trend, _ = analysis.feature_profile(artist_id, CONTEXT_WINDOW, day)
                momentum = next(f.raw_value for f in trend.features if f.name == "momentum")
                if momentum is not None:
                    orderings["momentum_feature"][artist_id] = momentum
                previous = history[-2 * GROWTH_BLOCK_DAYS : -GROWTH_BLOCK_DAYS]
                orderings["recent_relative_growth"][artist_id] = (
                    baseline / float(np.mean(previous)) - 1
                )
                orderings["absolute_popularity"][artist_id] = baseline
            per_origin.append(
                {
                    "origin": day.isoformat(),
                    "eligible_cohort": len(cohort),
                    "events": len(events),
                    "orderings": {
                        name: ranking_metrics(scores, realized, events, cohort)
                        for name, scores in orderings.items()
                    },
                }
            )
        names = per_origin[0]["orderings"].keys() if per_origin else ()
        averages = {}
        for name in names:
            averages[name] = {}
            for key in (
                "spearman",
                "kendall_tau_b",
                "precision_at_5",
                "precision_at_10",
                "recall_at_10",
                "top_10_mean_growth",
                "enrichment_at_10",
            ):
                values = [
                    item["orderings"][name].get(key)
                    for item in per_origin
                    if item["orderings"][name].get(key) is not None
                ]
                averages[name][key] = float(np.mean(values)) if values else None
        result[str(horizon)] = {
            "selected_model": model,
            "origins": per_origin,
            "mean_over_origins": averages,
        }
    return result


def holdout_frame(
    store: FeatureStore,
    forecasts: Forecasts,
    metrics: tuple[str, ...],
    plan_origins: dict[int, tuple[int, ...]],
) -> pl.DataFrame:
    longest = {}
    for horizon, origins in plan_origins.items():
        for origin in origins:
            longest[origin] = max(longest.get(origin, 0), horizon)
    rows = []
    for (metric, model, position, origin), path in sorted(forecasts.paths.items()):
        if metric not in metrics or origin not in longest:
            continue
        values = store.artists[position].values[metric]
        for step in range(1, longest[origin] + 1):
            rows.append(
                (
                    metric,
                    model,
                    store.artists[position].artist_id,
                    store.day(origin),
                    step,
                    store.day(origin + step),
                    float(path[step - 1]),
                    float(values[origin + step]),
                )
            )
    return pl.DataFrame(
        rows,
        schema={
            "metric": pl.String,
            "model_id": pl.String,
            "artist_id": pl.String,
            "origin": pl.Date,
            "step": pl.Int64,
            "date": pl.Date,
            "predicted": pl.Float64,
            "actual": pl.Float64,
        },
        orient="row",
    )


def profile_breakdown(
    store: FeatureStore,
    forecasts: Forecasts,
    data_dir: Path,
    metric: str,
    origins: tuple[int, ...],
    horizon: int,
    models: tuple[str, ...],
) -> dict[str, object]:
    """Offline only: join private behavior labels after forecasting to group the errors."""
    labels = pl.read_parquet(data_dir / "evaluation.parquet")
    profile_of = dict(labels.iter_rows())
    groups: dict[str, set[int]] = {}
    for position, artist in enumerate(store.artists):
        groups.setdefault(profile_of[artist.artist_id], set()).add(position)
    return {
        profile: {
            model: {
                key: summary["models"][model].get(key)
                for key in ("series", "mase", "wape", "macro_wape", "directional_accuracy")
            }
            for model in models
        }
        for profile, positions in sorted(groups.items())
        if (summary := evaluate(store, forecasts, metric, origins, horizon, models, positions))
    }


def run_holdout(
    store: FeatureStore,
    dataset: Dataset,
    data_dir: Path,
    output: Path,
    workers: int,
    docs_report: bool,
) -> dict[str, object]:
    timings: dict[str, float] = {}
    total = perf_counter()
    manifest = ForecastingManifest.model_validate_json((output / "manifest.json").read_bytes())
    selection = load_json(output, manifest.selection)
    calibration = load_json(output, manifest.calibration)
    plan = split_plan(dataset.summary.start_date, dataset.summary.end_date)
    if plan.holdout_origin != manifest.holdout_origin:
        raise RuntimeError("Artifact split does not match the dataset")
    metrics = tuple(manifest.metrics)
    origins = {h: as_index(store, plan.holdout_origins[h]) for h in HORIZONS}
    union = sorted({origin for values in origins.values() for origin in values})
    forecasts = Forecasts()
    start = perf_counter()
    run_local(store, [(m, o) for m in metrics for o in union], LOCAL_MODELS, forecasts, workers)
    timings["holdout_local_models_s"] = perf_counter() - start
    start = perf_counter()
    for metric in metrics:
        record = next(
            item
            for item in manifest.global_models
            if item.metric == metric and item.training_cutoff == plan.holdout_origin
        )
        models = load_global(output, record)
        for origin in union:
            run_global(store, metric, origin, models, forecasts)
        add_ensembles(store, metric, union, forecasts)
    timings["holdout_global_models_s"] = perf_counter() - start

    holdout: dict[str, dict] = {}
    intervals: dict[str, dict] = {}
    comparison: dict[str, dict] = {}
    rankings: dict[str, object] = {}
    profiles: dict[str, object] = {}
    for metric in metrics:
        holdout[metric], intervals[metric], comparison[metric] = {}, {}, {}
        for horizon in HORIZONS:
            result = evaluate(store, forecasts, metric, origins[horizon], horizon, ALL_MODELS)
            holdout[metric][str(horizon)] = result
            intervals[metric][str(horizon)] = {
                model: interval_evaluation(
                    store,
                    forecasts,
                    metric,
                    model,
                    origins[horizon],
                    horizon,
                    calibration[metric][model],
                )
                for model in ALL_MODELS
            }
            selected = selection[metric][str(horizon)]["selected_model"]
            scores = result["models"]
            best = min(
                ALL_MODELS, key=lambda model: (scores[model]["mase"], MODELS[model].complexity)
            )
            comparison[metric][str(horizon)] = {
                "selected_model": selected,
                "selected_holdout_mase": scores[selected]["mase"],
                "naive_holdout_mase": scores["naive"]["mase"],
                "seasonal_naive_holdout_mase": scores["seasonal_naive"]["mase"],
                "skill_vs_naive": 1 - scores[selected]["mase"] / scores["naive"]["mase"],
                "skill_vs_seasonal_naive": 1
                - scores[selected]["mase"] / scores["seasonal_naive"]["mase"],
                "best_holdout_model_in_hindsight": best,
                "best_holdout_mase_in_hindsight": scores[best]["mase"],
                "note": "The hindsight best model is reported for transparency and was not used "
                "for selection.",
            }
            log(
                f"Holdout {metric} {horizon}d: selected {selected} MASE "
                f"{scores[selected]['mase']:.3f}, naive {scores['naive']['mase']:.3f}, "
                f"hindsight best {best} {scores[best]['mase']:.3f}"
            )
        start = perf_counter()
        rankings[metric] = ranking_evaluation(
            store, dataset, forecasts, selection, calibration, metric, origins
        )
        timings[f"ranking_evaluation_{metric}_s"] = perf_counter() - start
        if not docs_report:
            continue
        selected_30 = selection[metric]["30"]["selected_model"]
        profiles[metric] = {
            str(horizon): profile_breakdown(
                store,
                forecasts,
                data_dir,
                metric,
                origins[horizon],
                horizon,
                tuple(
                    dict.fromkeys(
                        (
                            selected_30,
                            selection[metric][str(horizon)]["selected_model"],
                            "naive",
                            "seasonal_naive",
                            "ets",
                            "xgboost_global",
                        )
                    )
                ),
            )
            for horizon in HORIZONS
        }

    frame = holdout_frame(store, forecasts, metrics, origins)
    predictions_path = output / "evaluation" / "holdout_predictions.parquet"
    frame.write_parquet(predictions_path)
    development = json.loads((output / "evaluation" / "development.json").read_bytes())
    training_timings = json.loads((output / "evaluation" / "training_timings.json").read_bytes())
    timings["holdout_total_s"] = perf_counter() - total
    report = {
        "report_type": "synthetic_forecasting_evaluation",
        "forecasting_version": manifest.forecasting_version,
        "feature_schema_version": manifest.feature_schema_version,
        "calibration_version": manifest.calibration_version,
        "selection_rule_version": manifest.selection_rule_version,
        "dataset_id": manifest.dataset_id,
        "dataset_metrics_sha256": manifest.dataset_metrics_sha256,
        "data_source": "synthetic",
        "split": {
            "dataset_start": manifest.dataset_start.isoformat(),
            "dataset_end": manifest.dataset_end.isoformat(),
            "development_origins": [d.isoformat() for d in manifest.development_origins],
            "development_origins_by_horizon": {
                str(h): [d.isoformat() for d in plan.development_for(h)] for h in HORIZONS
            },
            "development_target_end": plan.holdout_origin.isoformat(),
            "holdout_origins_by_horizon": {
                str(h): [d.isoformat() for d in plan.holdout_origins[h]] for h in HORIZONS
            },
            "holdout_first_target": (plan.holdout_origin + timedelta(days=1)).isoformat(),
            "holdout_last_target": plan.end_date.isoformat(),
            "global_model_training_cutoff_for_holdout": plan.holdout_origin.isoformat(),
        },
        "definitions": {
            "mase_scale": "Mean absolute lag-1 change of the artist series up to the origin",
            "macro": "Mean over artist-origin forecasts",
            "wape": "Sum of absolute errors divided by the sum of actual values, pooled",
            "directional_classes": f"End-block 7-day mean vs the 7 days ending at the origin; "
            f"flat within +/-{FLAT_BAND:.0%} on the log1p scale",
            "breakout_event": f"End-block mean growth >= {BREAKOUT_EVENT_GROWTH:.0%} with a 7-day "
            f"baseline >= {MINIMUM_ACTIVITY:.0f} per day, fixed before evaluation",
        },
        "development": development["development"],
        "xgboost_search": development["xgboost_search"],
        "ets_configurations": development["ets_configurations"],
        "selection": selection,
        "holdout": holdout,
        "holdout_selected_vs_baselines": comparison,
        "holdout_intervals": intervals,
        "predictive_ranking": rankings,
        "timings_seconds": {**training_timings, **timings},
        "limitations": LIMITATIONS,
    }
    report_path = output / "evaluation" / "report.json"
    write_json(report_path, report)
    manifest = manifest.model_copy(
        update={
            "evaluation": artifact_file(output, report_path),
            "holdout_predictions": artifact_file(output, predictions_path),
        }
    )
    write_json(output / "manifest.json", manifest.model_dump(mode="json"))
    if docs_report:
        # Behavior profiles come from the private labels. They stay in this offline document and
        # out of the artifact report that the runtime service loads.
        write_json(DOCS_REPORT, report | {"profile_breakdown_offline": profiles})
    log(f"Holdout evaluation complete in {timings['holdout_total_s']:.1f} s")
    return report


def main() -> int:
    """Re-run the final holdout evaluation from frozen artifacts."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/synthetic")
    parser.add_argument("--output", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument(
        "--workers", type=int, choices=range(1, 17), default=min(4, os.cpu_count() or 1)
    )
    parser.add_argument("--docs-report", action="store_true")
    args = parser.parse_args()
    dataset = load_dataset(args.data_dir)
    manifest = ForecastingManifest.model_validate_json((args.output / "manifest.json").read_bytes())
    limit = manifest.artist_limit
    store = parallel_store(args.data_dir, tuple(manifest.metrics), args.workers, limit)
    run_holdout(store, dataset, args.data_dir, args.output, args.workers, args.docs_report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
