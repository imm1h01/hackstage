"""Offline rolling-origin evaluation. Never imported by the HTTP runtime path."""

from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np

from app.dataset import load_dataset
from app.intelligence.forecasting.baselines import ModelFailure, Values
from app.intelligence.forecasting.candidates import (
    GLOBAL_MODELS,
    LOCAL_MODELS,
    GlobalModels,
    global_ratios,
    local_paths,
    ratio_path,
    with_ensemble,
)
from app.intelligence.forecasting.config import (
    ENSEMBLE_MEMBERS,
    GROWTH_BLOCK_DAYS,
    INTERVAL_LEVELS,
    MAX_HORIZON,
    ForecastMetric,
    ModelId,
)
from app.intelligence.forecasting.evaluation import (
    SeriesForecast,
    block_mean,
    mase_scale,
    summarize,
)
from app.intelligence.forecasting.intervals import (
    SCALE_FEATURE,
    SCALE_FLOOR,
    conformal_quantile,
    empirical_coverage,
    interval_bounds,
    log_residuals,
    monotone_quantiles,
    residual_scale,
)
from app.intelligence.forecasting.machine_learning import fit_ridge, fit_xgboost
from app.intelligence.forecasting.store import FeatureStore, TrainingDesign, build_store

type Key = tuple[ForecastMetric, ModelId, int, int]


@dataclass
class Forecasts:
    """Daily 30-step paths keyed by (metric, model, artist position, origin index)."""

    paths: dict[Key, Values] = field(default_factory=dict)
    failures: dict[Key, str] = field(default_factory=dict)
    ets_configurations: dict[tuple[ForecastMetric, int, int], str] = field(default_factory=dict)

    def add(self, key: Key, path: Values | ModelFailure) -> None:
        if isinstance(path, ModelFailure):
            self.failures[key] = path.reason
        else:
            self.paths[key] = path

    def get(self, key: Key) -> Values | None:
        return self.paths.get(key)


def _store_chunk(
    arguments: tuple[str, tuple[ForecastMetric, ...], tuple[str, ...]],
) -> FeatureStore:
    directory, metrics, artist_ids = arguments
    dataset = load_dataset(Path(directory))
    subset = type(dataset)(
        dataset.summary,
        tuple(artist for artist in dataset.artists if artist.artist_id in artist_ids),
        dataset.metrics,
    )
    return build_store(subset, metrics)


def parallel_store(
    directory: Path,
    metrics: tuple[ForecastMetric, ...],
    workers: int,
    limit: int | None = None,
) -> FeatureStore:
    """Build the feature store across a bounded process pool. Results equal a serial build.

    `limit` keeps only the first artists, for the fast development mode.
    """
    dataset = load_dataset(directory)
    if limit is not None:
        dataset = type(dataset)(dataset.summary, dataset.artists[:limit], dataset.metrics)
    if workers <= 1:
        return build_store(dataset, metrics)
    ids = [artist.artist_id for artist in dataset.artists]
    chunks = [tuple(ids[index::workers]) for index in range(workers)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        parts = list(pool.map(_store_chunk, [(str(directory), metrics, chunk) for chunk in chunks]))
    by_id = {history.artist_id: history for part in parts for history in part.artists}
    return FeatureStore(
        parts[0].dataset_id,
        parts[0].start_date,
        parts[0].end_date,
        metrics,
        tuple(by_id[artist_id] for artist_id in ids),
    )


def _local_job(
    arguments: tuple[ForecastMetric, int, int, Values, tuple[ModelId, ...]],
) -> tuple[ForecastMetric, int, int, dict[ModelId, Values | str], str | None]:
    metric, position, origin, values, models = arguments
    paths, ets = local_paths(values, models)
    payload = {
        model: path.reason if isinstance(path, ModelFailure) else path
        for model, path in paths.items()
    }
    return metric, position, origin, payload, None if ets is None else ets.configuration


def run_local(
    store: FeatureStore,
    jobs: Iterable[tuple[ForecastMetric, int]],
    models: tuple[ModelId, ...],
    forecasts: Forecasts,
    workers: int,
) -> None:
    """Fit per-series candidates for each (metric, origin) using values up to the origin."""
    tasks = [
        (metric, position, origin, artist.values[metric][: origin + 1], models)
        for metric, origin in jobs
        for position, artist in enumerate(store.artists)
    ]
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(_local_job, tasks, chunksize=16))
    else:
        results = [_local_job(task) for task in tasks]
    for metric, position, origin, payload, configuration in results:
        for model, path in payload.items():
            key = (metric, model, position, origin)
            forecasts.add(key, ModelFailure(path) if isinstance(path, str) else path)
        if configuration is not None:
            forecasts.ets_configurations[(metric, position, origin)] = configuration


def train_global(
    design: TrainingDesign,
    store: FeatureStore,
    cutoff: int,
    search: dict[str, float | int],
    threads: int,
    seed: int,
) -> GlobalModels:
    """Fit pooled models on rows with origin + step <= cutoff only."""
    features, target = design.through(cutoff)
    return GlobalModels(
        store.day(cutoff),
        fit_xgboost(features, target, search, threads, seed),
        fit_ridge(features, target),
    )


def run_global(
    store: FeatureStore,
    metric: ForecastMetric,
    origin: int,
    models: GlobalModels,
    forecasts: Forecasts,
    requested: tuple[ModelId, ...] = GLOBAL_MODELS,
) -> None:
    if models.training_cutoff > store.day(origin):
        raise ValueError("A global model trained after the origin cannot forecast from it")
    design = store.origin_design(metric, origin)
    ratios = global_ratios(design, models, requested)
    for position, artist in enumerate(store.artists):
        level = float(artist.tables[metric]["log_level"][origin])
        rows = slice(position * MAX_HORIZON, (position + 1) * MAX_HORIZON)
        for model, ratio in ratios.items():
            part = ratio if isinstance(ratio, ModelFailure) else ratio[rows]
            forecasts.add((metric, model, position, origin), ratio_path(part, level))


def add_ensembles(
    store: FeatureStore, metric: ForecastMetric, origins: Iterable[int], forecasts: Forecasts
) -> None:
    for origin in origins:
        for position in range(len(store.artists)):
            members: dict[ModelId, Values | ModelFailure] = {}
            for model, _ in ENSEMBLE_MEMBERS:
                path = forecasts.get((metric, model, position, origin))
                members[model] = ModelFailure("member_failed") if path is None else path
            combined = with_ensemble(members, ("ensemble_ets_xgboost",))
            forecasts.add(
                (metric, "ensemble_ets_xgboost", position, origin), combined["ensemble_ets_xgboost"]
            )


def series_forecast(
    store: FeatureStore,
    metric: ForecastMetric,
    position: int,
    origin: int,
    path: Values,
    horizon: int,
) -> SeriesForecast | None:
    values = store.artists[position].values[metric]
    actual = values[origin + 1 : origin + 1 + horizon]
    history = values[: origin + 1]
    baseline = block_mean(history[-GROWTH_BLOCK_DAYS:])
    if len(actual) < horizon or not np.all(np.isfinite(actual)) or baseline is None:
        return None
    return SeriesForecast(
        store.artists[position].artist_id,
        origin,
        actual,
        path[:horizon],
        baseline,
        mase_scale(history),
    )


def evaluate(
    store: FeatureStore,
    forecasts: Forecasts,
    metric: ForecastMetric,
    origins: Iterable[int],
    horizon: int,
    models: Iterable[ModelId],
    positions: set[int] | None = None,
) -> dict[str, object]:
    """Score every model on the same artist-origin cells where all of them produced forecasts."""
    models = tuple(models)
    origins = tuple(origins)
    eligible = []
    for origin in origins:
        for position in range(len(store.artists)):
            if positions is not None and position not in positions:
                continue
            values = store.artists[position].values[metric]
            actual = values[origin + 1 : origin + 1 + horizon]
            if len(actual) == horizon and np.all(np.isfinite(actual)):
                eligible.append((position, origin))
    produced = {
        model: [cell for cell in eligible if forecasts.get((metric, model, *cell)) is not None]
        for model in models
    }
    common = [
        cell
        for cell in eligible
        if all(forecasts.get((metric, model, *cell)) is not None for model in models)
    ]
    result: dict[str, object] = {
        "horizon_days": horizon,
        "origins": [store.day(origin).isoformat() for origin in origins],
        "eligible_cells": len(eligible),
        "common_cells": len(common),
        "models": {},
    }
    for model in models:
        items = [
            item
            for position, origin in common
            if (
                item := series_forecast(
                    store,
                    metric,
                    position,
                    origin,
                    forecasts.paths[(metric, model, position, origin)],
                    horizon,
                )
            )
        ]
        failures: dict[str, int] = {}
        for cell in eligible:
            reason = forecasts.failures.get((metric, model, *cell))
            if reason is not None:
                failures[reason] = failures.get(reason, 0) + 1
        result["models"][model] = {
            "coverage": len(produced[model]) / len(eligible) if eligible else 0.0,
            "produced_cells": len(produced[model]),
            "failure_reasons": dict(sorted(failures.items())),
            **summarize(items),
        }
    return result


def origin_scale(
    store: FeatureStore, metric: ForecastMetric, position: int, origin: int
) -> float | None:
    return residual_scale(float(store.artists[position].tables[metric][SCALE_FEATURE][origin]))


def calibration_table(
    store: FeatureStore,
    forecasts: Forecasts,
    metric: ForecastMetric,
    model: ModelId,
    origins: tuple[int, ...],
    development_end: int,
    horizons: tuple[int, ...],
) -> dict[str, object]:
    """Normalized absolute log1p residuals from development forecasts before the holdout."""
    steps = []
    for step in range(1, MAX_HORIZON + 1):
        residuals = []
        for origin in origins:
            if origin + step > development_end:
                continue
            for position, artist in enumerate(store.artists):
                path = forecasts.get((metric, model, position, origin))
                actual = artist.values[metric][origin + step]
                scale = origin_scale(store, metric, position, origin)
                if path is not None and np.isfinite(actual) and scale is not None:
                    residual = log_residuals(path[step - 1 : step], np.array([actual]))[0]
                    residuals.append(residual / scale)
        steps.append(np.array(residuals))
    quantiles = {
        level: monotone_quantiles([conformal_quantile(values, level / 100) for values in steps])
        for level in INTERVAL_LEVELS
    }
    blocks = {}
    for horizon in horizons:
        residuals = []
        for origin in origins:
            if origin + horizon > development_end:
                continue
            for position, artist in enumerate(store.artists):
                path = forecasts.get((metric, model, position, origin))
                actual = artist.values[metric][
                    origin + horizon - GROWTH_BLOCK_DAYS + 1 : origin + horizon + 1
                ]
                scale = origin_scale(store, metric, position, origin)
                if path is not None and np.all(np.isfinite(actual)) and scale is not None:
                    predicted = float(np.mean(path[horizon - GROWTH_BLOCK_DAYS : horizon]))
                    error = abs(float(np.log1p(np.mean(actual)) - np.log1p(predicted)))
                    residuals.append(error / scale)
        sample = np.array(residuals)
        blocks[str(horizon)] = {
            "samples": len(sample),
            **{f"q{level}": conformal_quantile(sample, level / 100) for level in INTERVAL_LEVELS},
        }
    return {
        "scale_feature": SCALE_FEATURE,
        "scale_floor": SCALE_FLOOR,
        "steps": [
            {
                "step": step,
                "samples": len(steps[step - 1]),
                **{f"q{level}": quantiles[level][step - 1] for level in INTERVAL_LEVELS},
            }
            for step in range(1, MAX_HORIZON + 1)
        ],
        "end_block": blocks,
    }


def interval_evaluation(
    store: FeatureStore,
    forecasts: Forecasts,
    metric: ForecastMetric,
    model: ModelId,
    origins: tuple[int, ...],
    horizon: int,
    calibration: dict[str, object],
) -> dict[str, object]:
    """Empirical coverage of frozen daily and end-block intervals on later observations."""
    result: dict[str, object] = {}
    for level in INTERVAL_LEVELS:
        quantiles = np.array(
            [
                row[f"q{level}"] if row[f"q{level}"] is not None else np.nan
                for row in calibration["steps"][:horizon]
            ]
        )
        block_q = calibration["end_block"][str(horizon)][f"q{level}"]
        if not np.all(np.isfinite(quantiles)):
            result[str(level)] = {"available": False}
            continue
        lowers, uppers, actuals, points, block_hits = [], [], [], [], []
        for origin in origins:
            for position, artist in enumerate(store.artists):
                path = forecasts.get((metric, model, position, origin))
                actual = artist.values[metric][origin + 1 : origin + 1 + horizon]
                scale = origin_scale(store, metric, position, origin)
                if (
                    path is None
                    or scale is None
                    or len(actual) < horizon
                    or not np.all(np.isfinite(actual))
                ):
                    continue
                lower, upper = interval_bounds(path[:horizon], quantiles * scale)
                lowers.append(lower)
                uppers.append(upper)
                actuals.append(actual)
                points.append(path[:horizon])
                if block_q is not None:
                    predicted = float(np.mean(path[horizon - GROWTH_BLOCK_DAYS : horizon]))
                    observed = float(np.mean(actual[-GROWTH_BLOCK_DAYS:]))
                    error = abs(np.log1p(observed) - np.log1p(predicted))
                    block_hits.append(error <= block_q * scale)
        if not actuals:
            result[str(level)] = {"available": False}
            continue
        lower, upper, actual, point = (
            np.concatenate(item) for item in (lowers, uppers, actuals, points)
        )
        result[str(level)] = {
            "available": True,
            "nominal_coverage": level / 100,
            "daily_empirical_coverage": empirical_coverage(lower, upper, actual),
            "daily_points": int(len(actual)),
            "mean_width": float(np.mean(upper - lower)),
            "mean_relative_width": float(np.mean((upper - lower) / np.maximum(point, 1.0))),
            "end_block_empirical_coverage": float(np.mean(block_hits)) if block_hits else None,
            "end_block_series": len(block_hits),
        }
    return result


def local_models(requested: Iterable[ModelId]) -> tuple[ModelId, ...]:
    requested = set(requested)
    return tuple(model for model in LOCAL_MODELS if model in requested)


def as_index(store: FeatureStore, days: Iterable[date]) -> tuple[int, ...]:
    return tuple(store.index(day) for day in days)
