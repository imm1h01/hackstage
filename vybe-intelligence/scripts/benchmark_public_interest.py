"""Rolling-origin evaluation of local forecasts on real Wikipedia pageviews."""

import argparse
import csv
import json
from collections import Counter
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from time import perf_counter

import numpy as np

from app.data.pageviews import DEFAULT_DIR, METRIC, PageviewSnapshot, load_snapshot
from app.intelligence.forecasting.baselines import ModelFailure, naive_path, seasonal_naive_path
from app.intelligence.forecasting.evaluation import SeriesForecast, mase_scale
from app.intelligence.forecasting.statistical import fit_ets
from app.intelligence.forecasting.store import aligned_values
from app.intelligence.public_interest import model_inputs
from app.intelligence.real import ROSTER, fallback_forecast
from scripts.benchmark_real_artists import COHORTS, MEASURES, load_roster, stats

MODELS = {
    "local_ets_with_fallback": lambda values, horizon: fit_ets(values, horizon).path,
    "naive": naive_path,
    "seasonal_naive": seasonal_naive_path,
}
# Fixed before any result was seen. Targets of one artist never overlap for horizons up to 14.
HORIZONS = (7, 14, 30)
MAXIMUM_ORIGINS = 6
MINIMUM_HISTORY = 60
COHORT_BASIS = (
    "Provisional cohorts by Wikipedia-language sitelink count within a curated pool. "
    "This measures encyclopedic visibility, not music consumption, and is related to pageviews."
)


def origin_positions(days: int, horizon: int) -> list[int]:
    """Index of the last visible day for each origin, newest target ending on the last day."""
    step = max(horizon, 14)
    positions = [days - 1 - horizon - index * step for index in range(MAXIMUM_ORIGINS)]
    return sorted(position for position in positions if position >= MINIMUM_HISTORY - 1)


def evaluate_cell(
    artists: list[dict],
    snapshot: PageviewSnapshot,
    horizon: int,
    models: dict[str, Callable] | None = None,
) -> dict:
    models = models or MODELS
    size = (snapshot.end - snapshot.start).days + 1
    paths = {model: [] for model in models}
    timings = {model: [] for model in models}
    excluded, skipped = Counter(), Counter()
    per_artist, levels, zero_targets = [], [], 0
    with_history = eligible = fallbacks = observed_days = 0
    for artist in artists:
        artist_id = artist["artist_id"]
        rows = snapshot.history(artist_id)
        series = aligned_values(rows, METRIC, snapshot.start, snapshot.end)
        valid = series[np.isfinite(series)]
        observed_days += valid.size
        if not valid.size:
            excluded[snapshot.articles.get(artist_id, {}).get("status", "not_in_snapshot")] += 1
            continue
        with_history += 1
        levels.append(float(np.median(valid)))
        artist_paths = {model: [] for model in models}
        artist_eligible, reason = False, "insufficient_history"
        for position in origin_positions(size, horizon):
            cutoff = snapshot.start + timedelta(days=position)
            try:
                inputs = model_inputs(rows.filter(rows["date"] <= cutoff), snapshot.start, cutoff)
            except ModelFailure as error:
                reason = error.reason
                skipped[reason] += 1
                continue
            artist_eligible = True
            targets = series[position + 1 : position + 1 + horizon]
            if not np.all(np.isfinite(targets)):
                reason = "incomplete_actuals"
                skipped[reason] += 1
                continue
            predictions, elapsed, used_fallback = {}, {}, False
            for model, predict in models.items():
                started = perf_counter()
                try:
                    predictions[model] = predict(inputs, horizon)
                except ModelFailure as error:
                    if model != "local_ets_with_fallback":
                        reason = error.reason
                        break
                    try:
                        predictions[model] = fallback_forecast(inputs, horizon)[1]
                    except ModelFailure as inner:
                        reason = inner.reason
                        break
                    used_fallback = True
                elapsed[model] = (perf_counter() - started) * 1000
            if len(predictions) != len(models):
                # Keep the comparison matched: an origin counts only if every model ran.
                skipped[reason] += 1
                continue
            fallbacks += used_fallback
            recent = inputs[-7:]
            baseline = float(np.mean(recent[np.isfinite(recent)]))
            zero_targets += float(np.sum(np.abs(targets))) == 0
            for model, prediction in predictions.items():
                item = SeriesForecast(
                    artist_id,
                    cutoff.toordinal(),
                    targets,
                    prediction,
                    baseline,
                    mase_scale(inputs),
                )
                artist_paths[model].append(item)
                timings[model].append(elapsed[model])
        eligible += artist_eligible
        if not artist_paths["naive"]:
            excluded[reason] += 1
            continue
        for model in models:
            paths[model].extend(artist_paths[model])
        summary = {"artist_id": artist_id, "name": artist["artist_name"]}
        for model, items in artist_paths.items():
            actual = np.concatenate([item.actual for item in items])
            errors = np.concatenate([item.errors for item in items])
            total = float(np.sum(np.abs(actual)))
            summary[model] = {
                "wape": float(np.sum(np.abs(errors))) / total if total else None,
                "mae": float(np.mean(np.abs(errors))),
                "paths": len(items),
            }
        per_artist.append(summary)
    models = {
        model: stats(
            paths[model],
            timings[model],
            fallbacks if model == "local_ets_with_fallback" else 0,
        )
        for model in models
    }
    completed = len(per_artist)
    return {
        "requested_artists": len(artists),
        "resolved_artists": sum(
            snapshot.articles.get(row["artist_id"], {}).get("title") is not None for row in artists
        ),
        "artists_with_observations": with_history,
        "forecasting_eligible_artists": eligible,
        "artists_with_completed_forecasts": completed,
        "retrospectively_evaluated_artists": completed,
        "observed_artist_days": int(observed_days),
        "data_coverage": observed_days / (size * len(artists)) if artists else None,
        "median_artist_daily_views": float(np.median(levels)) if levels else None,
        "zero_actual_paths": zero_targets,
        "excluded_artists": len(artists) - completed,
        "exclusion_reasons": dict(excluded),
        "skipped_origin_reasons": dict(skipped),
        "models": models,
        "artists": per_artist,
    }


def execute(roster: list[dict], snapshot: PageviewSnapshot, horizons: tuple[int, ...]) -> dict:
    return {
        "metric": METRIC,
        "dataset": {
            "source": snapshot.manifest["source"],
            "license": snapshot.manifest["license"],
            "revision": snapshot.revision,
            "period": snapshot.manifest["period"],
            "collected_at": snapshot.manifest["collected_at"],
        },
        "protocol": (
            f"Rolling origins with step max(horizon, 14), at most {MAXIMUM_ORIGINS}, at least "
            f"{MINIMUM_HISTORY} days before the first. Each model sees only days up to the origin. "
            "Fixed configurations, no selection or calibration on these outcomes. "
            "Matched paths across models. WAPE is an error ratio, not an accuracy."
        ),
        "cohort_basis": COHORT_BASIS,
        "cohorts": {
            cohort: {
                str(horizon): evaluate_cell(
                    [row for row in roster if row["cohort"] == cohort], snapshot, horizon
                )
                for horizon in horizons
            }
            for cohort in COHORTS
        },
    }


def write_results(result: dict, output: Path) -> None:
    def dump(name: str, payload: dict) -> None:
        text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        (output / name).write_text(text, encoding="utf-8", newline="\n")

    output.mkdir(parents=True, exist_ok=True)
    dump("public_interest_results.json", result)
    dump(
        "mainstream_vs_niche_interest.json",
        {
            "metric": result["metric"],
            "dataset": result["dataset"],
            "cohort_basis": result["cohort_basis"],
            "cohorts": {
                cohort: {
                    horizon: {key: value for key, value in cell.items() if key != "artists"}
                    for horizon, cell in cells.items()
                }
                for cohort, cells in result["cohorts"].items()
            },
        },
    )
    counts = (
        "requested_artists",
        "resolved_artists",
        "artists_with_observations",
        "forecasting_eligible_artists",
        "retrospectively_evaluated_artists",
        "data_coverage",
    )
    with (output / "public_interest_results.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("cohort", "horizon", "model", *counts, "evaluated_paths", *MEASURES))
        for cohort, cells in result["cohorts"].items():
            for horizon, cell in cells.items():
                for model, record in cell["models"].items():
                    writer.writerow(
                        (
                            cohort,
                            horizon,
                            model,
                            *(cell[name] for name in counts),
                            record["evaluated_paths"],
                            *(record[name] for name in MEASURES),
                        )
                    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--output", type=Path, default=ROSTER.parent)
    args = parser.parse_args()
    result = execute(load_roster(ROSTER, 50, 50), load_snapshot(args.dataset), HORIZONS)
    write_results(result, args.output)
    for cohort, cells in result["cohorts"].items():
        for horizon, cell in cells.items():
            for model, record in cell["models"].items():
                evaluated = cell["retrospectively_evaluated_artists"]
                print(
                    f"{cohort:10} h{horizon:2} {model:24} n={evaluated}"
                    f" paths={record['evaluated_paths']} wape={record['wape']:.3f}"
                    f" macro={record['macro_wape']:.3f} mae={record['mae']:.0f}"
                    f" mase={record['mase']:.2f} dir={record['directional_accuracy']}"
                    f" fallback={record['fallback_paths']}"
                )


if __name__ == "__main__":
    main()
