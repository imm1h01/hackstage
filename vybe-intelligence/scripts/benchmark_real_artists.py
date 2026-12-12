"""Chronological real-artist evaluation against an explicitly authorized export."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

import numpy as np

from app.data.real_dataset import granted_metrics
from app.data.wikidata import QID, wikidata_artist_id
from app.intelligence.forecasting.baselines import (
    ModelFailure,
    Values,
    moving_average_path,
    naive_path,
    robust_trend_path,
    seasonal_naive_path,
)
from app.intelligence.forecasting.evaluation import SeriesForecast, mase_scale, summarize, wape
from app.intelligence.forecasting.statistical import fit_ets, prepared_log_series
from app.intelligence.forecasting.store import aligned_values
from app.intelligence.real import ROSTER, fallback_forecast, forecast_inputs
from app.schemas.real import RealForecastMetric
from vybe_collector.export import RealDataset, load_real_dataset

COHORTS = ("mainstream", "niche")
METRICS: tuple[RealForecastMetric, ...] = ("streams", "listeners")
MODELS: dict[str, Callable[[Values, int], Values]] = {
    "local_ets_with_fallback": lambda values, horizon: fit_ets(values, horizon).path,
    "naive": naive_path,
    "seasonal_naive": seasonal_naive_path,
    "moving_average": moving_average_path,
    "robust_trend": robust_trend_path,
}
MEASURES = (
    "mae",
    "rmse",
    "wape",
    "macro_wape",
    "mase",
    "median_mase",
    "directional_accuracy",
    "bias",
)


def load_roster(path: Path, mainstream: int, niche: int) -> list[dict]:
    artists = json.loads(path.read_bytes())["artists"]
    expected = {"mainstream": mainstream, "niche": niche}
    if Counter(row["cohort"] for row in artists) != expected:
        raise ValueError("roster must contain the requested count in both cohorts")
    keys = [row["provider_identifiers"]["wikidata"] for row in artists]
    if len(set(keys)) != len(artists) or any(
        not QID.fullmatch(qid)
        or row["artist_id"] != wikidata_artist_id(qid)
        or row["identity_resolution_status"] != "verified_wikidata_sitelink"
        for qid, row in zip(keys, artists, strict=True)
    ):
        raise ValueError("roster contains duplicate or unverified identities")
    return artists


def stats(paths: list[SeriesForecast], timings: list[float], fallback_count: int) -> dict:
    report = summarize(paths)
    by_artist = defaultdict(list)
    for path in paths:
        by_artist[path.artist_id].append(path)
    artist_wapes = [
        value
        for forecasts in by_artist.values()
        if (
            value := wape(
                np.concatenate([forecast.predicted for forecast in forecasts]),
                np.concatenate([forecast.actual for forecast in forecasts]),
            )
        )
        is not None
    ]
    report["macro_wape"] = float(np.mean(artist_wapes)) if artist_wapes else None
    return {
        **{name: report.get(name) for name in MEASURES},
        "evaluated_artists": len(by_artist),
        "evaluated_paths": len(paths),
        "evaluated_origins": len({path.origin_index for path in paths}),
        "fallback_paths": fallback_count,
        "mean_inference_ms": float(np.mean(timings)) if timings else None,
        "median_inference_ms": float(np.median(timings)) if timings else None,
        "p95_inference_ms": float(np.percentile(timings, 95)) if timings else None,
        "interval_empirical_coverage": None,
        "interval_width": None,
    }


def scopes_for(
    dataset: RealDataset, roster_ids: set[str], metric: RealForecastMetric
) -> set[tuple]:
    provenance = dataset.manifest.provenance
    sources = provenance.metric_sources()
    result = set()
    for artist_id in roster_ids:
        if metric in granted_metrics(dataset, artist_id, "descriptive"):
            source = provenance.sources[sources[artist_id][metric]]
            result.add((source.channel, source.scope, source.timezone))
    return result


def evaluate_cell(
    roster: list[dict],
    dataset: RealDataset | None,
    matched: dict[str, str],
    metric: RealForecastMetric,
    horizon: int,
    days: int,
    mixed_scope: bool,
) -> dict:
    paths = {model: [] for model in MODELS}
    timings = {model: [] for model in MODELS}
    excluded = Counter()
    fallbacks = 0
    historical = authorized = sufficient = 0
    observed_levels = []
    volatilities = []
    eligible_origins = set()
    for row in roster:
        qid = row["provider_identifiers"]["wikidata"]
        artist_id = matched.get(qid)
        if dataset is None or artist_id is None:
            excluded["no_authorized_historical_export"] += 1
            continue
        if metric not in granted_metrics(dataset, artist_id, "descriptive"):
            excluded["descriptive_use_not_authorized_or_metric_missing"] += 1
            continue
        period = dataset.manifest.provenance.expected_period
        actuals = dataset.history(artist_id, (metric,), use="descriptive")
        first = date.fromordinal(max(period.start.toordinal(), period.end.toordinal() - days + 1))
        observed = aligned_values(actuals, metric, first, period.end)
        valid = observed[np.isfinite(observed)]
        if not valid.size:
            excluded["no_observations_in_target_window"] += 1
            continue
        historical += 1
        allowed = metric in granted_metrics(dataset, artist_id, "forecasting")
        authorized += allowed
        if mixed_scope:
            excluded["mixed_reporting_scope"] += 1
            continue
        observed_levels.append(float(np.median(valid)))
        changes = np.diff(np.log1p(observed))
        changes = changes[np.isfinite(changes)]
        if changes.size >= 2:
            volatilities.append(float(changes.std()))
        if not allowed:
            excluded["forecasting_use_not_authorized"] += 1
            continue
        artist_sufficient = artist_completed = False
        reason = "insufficient_history_or_holdout"
        for lag in (14, 7, 0):
            position = len(observed) - horizon - lag - 1
            if position < 27:
                continue
            cutoff = first + timedelta(days=position)
            targets = observed[position + 1 : position + 1 + horizon]
            try:
                inputs = forecast_inputs(dataset, artist_id, metric, cutoff)[-(position + 1) :]
                # The requested benchmark window can truncate a longer authorized history.
                prepared_log_series(inputs)
            except ModelFailure as error:
                reason = error.reason
                continue
            artist_sufficient = True
            if not np.all(np.isfinite(targets)):
                reason = "incomplete_holdout_actuals"
                continue
            baseline = float(np.mean(inputs[-7:][np.isfinite(inputs[-7:])]))
            scale = mase_scale(inputs)
            eligible_origins.add(cutoff)
            for model, predict in MODELS.items():
                start = perf_counter()
                try:
                    prediction = predict(inputs, horizon)
                except ModelFailure:
                    if model != "local_ets_with_fallback":
                        continue
                    try:
                        _, prediction = fallback_forecast(inputs, horizon)
                    except ModelFailure:
                        continue
                    fallbacks += 1
                timings[model].append((perf_counter() - start) * 1000)
                paths[model].append(
                    SeriesForecast(
                        artist_id, cutoff.toordinal(), targets, prediction, baseline, scale
                    )
                )
                artist_completed |= model == "local_ets_with_fallback"
        sufficient += artist_sufficient
        if not artist_completed:
            excluded[
                reason
                if not artist_sufficient or reason == "incomplete_holdout_actuals"
                else "no_completed_evaluation"
            ] += 1

    comparison = {}
    for model in MODELS:
        if model == "local_ets_with_fallback":
            continue
        primary = {
            (item.artist_id, item.origin_index): item for item in paths["local_ets_with_fallback"]
        }
        baseline_paths = {(item.artist_id, item.origin_index): item for item in paths[model]}
        common = primary.keys() & baseline_paths.keys()
        comparison[model] = {
            "matched_paths": len(common),
            "local_mase": summarize([primary[key] for key in sorted(common)]).get("mase"),
            "baseline_mase": summarize([baseline_paths[key] for key in sorted(common)]).get("mase"),
        }
    results = {
        model: stats(
            paths[model], timings[model], fallbacks if model == "local_ets_with_fallback" else 0
        )
        for model in MODELS
    }
    selected = results["local_ets_with_fallback"]
    return {
        "requested_artists": len(roster),
        "resolved_artist_identities": len(roster),
        "with_observed_history": historical,
        "authorized_for_forecasting": authorized,
        "with_sufficient_history": sufficient,
        "successful_forecast_artists": selected["evaluated_artists"],
        "retrospectively_evaluated_artists": selected["evaluated_artists"],
        "eligible_origins": len(eligible_origins),
        "evaluated_forecast_paths": selected["evaluated_paths"],
        "excluded_artists": len(roster) - selected["evaluated_artists"],
        "exclusion_reasons": dict(excluded),
        "forecast_availability": selected["evaluated_artists"] / len(roster),
        "median_artist_observed_level": float(np.median(observed_levels))
        if observed_levels
        else None,
        "median_artist_log_growth_volatility": float(np.median(volatilities))
        if volatilities
        else None,
        "models": results,
        "matched_path_baseline_comparison": comparison,
    }


def execute(
    roster: list[dict], dataset: RealDataset | None, days: int, horizons: tuple[int, ...]
) -> dict:
    if dataset is not None:
        # Published reports require handoff in addition to use-specific checks.
        dataset.require_handoff_permission()
    matched = {
        row.identities["wikidata"]: row.artist_id
        for row in (dataset.artists if dataset else ())
        if "wikidata" in row.identities
    }
    ids = {
        matched[qid]
        for item in roster
        if (qid := item["provider_identifiers"]["wikidata"]) in matched
    }
    mixed = {
        metric: bool(dataset and len(scopes_for(dataset, ids, metric)) > 1) for metric in METRICS
    }
    cohorts = {}
    for cohort in COHORTS:
        rows = [item for item in roster if item["cohort"] == cohort]
        cohorts[cohort] = {
            metric: {
                str(horizon): evaluate_cell(
                    rows, dataset, matched, metric, horizon, days, mixed[metric]
                )
                for horizon in horizons
            }
            for metric in METRICS
        }
    return {
        "status": "evaluation_executed"
        if any(
            cell["evaluated_forecast_paths"]
            for metrics in cohorts.values()
            for horizons_result in metrics.values()
            for cell in horizons_result.values()
        )
        else "no_evaluable_authorized_history",
        "dataset_id": dataset.manifest.dataset_id if dataset else None,
        "days_requested": days,
        "horizons": list(horizons),
        "protocol": "Fixed local configurations. Up to three origins 14, 7 and 0 days before "
        "the last evaluable origin. Fit on prefix only, with complete actuals and "
        "compatible scope. No model selection or interval calibration on holdout.",
        "cohorts": cohorts,
        "breakout_evaluation": None,
        "breakout_evaluation_reason": "no_validated_real_artist_breakout_definition_or_models",
    }


def write_results(result: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for name in ("real_artist_results.json", "mainstream_vs_niche.json"):
        payload = (
            result
            if name == "real_artist_results.json"
            else {
                "status": result["status"],
                "cohorts": result["cohorts"],
                "conclusion": "No comparative performance conclusion without matched "
                "authorized evaluations."
                if result["status"] != "evaluation_executed"
                else "Compare matched samples, metric scope, forecast coverage and exclusions.",
            }
        )
        (output / name).write_text(
            json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    with (output / "real_artist_results.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            (
                "cohort",
                "metric",
                "horizon",
                "model",
                "requested_artists",
                "historical_artists",
                "evaluated_artists",
                "evaluated_paths",
                *MEASURES,
            )
        )
        for cohort, metrics in result["cohorts"].items():
            for metric, horizons in metrics.items():
                for horizon, cell in horizons.items():
                    for model, stats_record in cell["models"].items():
                        writer.writerow(
                            (
                                cohort,
                                metric,
                                horizon,
                                model,
                                cell["requested_artists"],
                                cell["with_observed_history"],
                                stats_record["evaluated_artists"],
                                stats_record["evaluated_paths"],
                                *(stats_record[name] for name in MEASURES),
                            )
                        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roster", type=Path, default=ROSTER)
    parser.add_argument("--dataset-path", type=Path)
    parser.add_argument("--output", type=Path, default=ROSTER.parent)
    parser.add_argument("--mainstream", type=int, default=50)
    parser.add_argument("--niche", type=int, default=50)
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--horizons", default="7,14,30")
    args = parser.parse_args()
    try:
        horizons = tuple(dict.fromkeys(int(part) for part in args.horizons.split(",")))
        if not horizons or set(horizons) - {7, 14, 30} or not 28 <= args.days <= 730:
            raise ValueError("use horizons 7, 14, 30 and 28–730 calendar days")
        if not 1 <= args.mainstream <= 50 or not 1 <= args.niche <= 50:
            raise ValueError("cohort sizes must be between 1 and 50")
        roster = load_roster(args.roster, args.mainstream, args.niche)
        dataset = load_real_dataset(args.dataset_path) if args.dataset_path else None
        result = execute(roster, dataset, args.days, horizons)
        write_results(result, args.output)
    except (OSError, ValueError) as error:
        parser.exit(
            2,
            f"Real benchmark could not run ({type(error).__name__}). "
            "Check the roster and export.\n",
        )
    print(result["status"])


if __name__ == "__main__":
    main()
