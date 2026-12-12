import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from statistics import median

import numpy as np
import polars as pl

from app.core.telemetry import Telemetry
from app.dataset import load_dataset, validate_dataset
from app.intelligence.analysis import AnalysisService
from app.intelligence.breakout.engine import feature_scores
from app.intelligence.features.definitions import FEATURE_VERSION
from app.schemas.features import AnalysisWindow

METHODS = ("breakout", "momentum", "recent_growth", "current_popularity")


def mean_block(rows: pl.DataFrame, end: date) -> float | None:
    block = rows.filter(pl.col("date").is_between(end - timedelta(days=6), end))["streams"]
    return float(block.mean()) if len(block) == 7 else None


def relative_growth(recent: float | None, previous: float | None) -> float | None:
    if recent is None or previous is None or previous <= 0:
        return None
    return 100 * (recent - previous) / previous


def estimate_at(
    analysis: AnalysisService, cutoff: date, window: AnalysisWindow
) -> dict[str, dict[str, float | None]]:
    predictions = {}
    for artist_id in analysis.artists:
        trend, _ = analysis.feature_profile(artist_id, window, cutoff)
        current = mean_block(analysis.rows[(artist_id,)], cutoff)
        previous = mean_block(analysis.rows[(artist_id,)], cutoff - timedelta(days=7))
        predictions[artist_id] = {
            "breakout": analysis.breakout(artist_id, window, cutoff).final_score,
            "momentum": feature_scores({feature.name: feature for feature in trend.features}).get(
                "momentum"
            ),
            "recent_growth": relative_growth(current, previous),
            "current_popularity": current,
        }
    return predictions


def evaluate_cohort(
    estimates: dict[str, dict[str, float | None]], outcomes: dict[str, float | None], top_k: int
) -> dict:
    eligible = [
        artist_id
        for artist_id, scores in estimates.items()
        if outcomes[artist_id] is not None and all(scores[method] is not None for method in METHODS)
    ]
    excluded = {
        "unavailable_target": sum(value is None for value in outcomes.values()),
        "incomplete_estimates": sum(
            outcomes[artist_id] is not None and any(scores[method] is None for method in METHODS)
            for artist_id, scores in estimates.items()
        ),
    }
    cohort = np.array([outcomes[artist_id] for artist_id in eligible], dtype=float)
    average = float(np.mean(cohort)) if eligible else None
    positive = float(np.mean(cohort > 0)) if eligible else None
    target_ranks = pl.Series(cohort).rank(method="average").to_numpy()
    methods = {}
    for method in METHODS:
        method_ranks = (
            pl.Series([estimates[key][method] for key in eligible])
            .rank(method="average")
            .to_numpy()
        )
        rho = (
            float(np.corrcoef(method_ranks, target_ranks)[0, 1])
            if len(eligible) >= 3 and np.ptp(method_ranks) > 0 and np.ptp(target_ranks) > 0
            else None
        )
        leaders = sorted(eligible, key=lambda key: (-estimates[key][method], key))[:top_k]
        future = np.array([outcomes[key] for key in leaders], dtype=float)
        top_mean = float(np.mean(future)) if leaders else None
        top_positive = float(np.mean(future > 0)) if leaders else None
        methods[method] = {
            "spearman": rho,
            "top_k_used": len(leaders),
            "mean_top_growth_pct": top_mean,
            "top_k_lift_percentage_points": top_mean - average if leaders else None,
            "top_k_positive_growth_enrichment": top_positive / positive
            if leaders and positive
            else None,
        }
    return {
        "eligible": len(eligible),
        "excluded": sum(excluded.values()),
        "exclusion_counts": excluded,
        "mean_cohort_growth_pct": average,
        "cohort_positive_fraction": positive,
        "methods": methods,
    }


def evaluate(
    data_dir: Path, cutoffs: list[date] | None, top_k: int, window: AnalysisWindow
) -> dict:
    dataset = load_dataset(data_dir)
    start, end = dataset.summary.start_date, dataset.summary.end_date
    if cutoffs is None:
        cutoffs = [start + timedelta(days=offset) for offset in (74, 104, 134, 149)]
    if not all(start + timedelta(days=14) <= day <= end - timedelta(days=30) for day in cutoffs):
        raise ValueError(
            "Cutoffs need fourteen historical days and a complete 30-day future horizon"
        )
    analysis = AnalysisService(dataset, Telemetry(enabled=False, dataset_load_ms=None))
    all_estimates = [
        (cutoff, estimate_at(analysis, cutoff, window)) for cutoff in sorted(set(cutoffs))
    ]
    results = []
    for cutoff, estimates in all_estimates:
        outcomes = {
            key: relative_growth(
                mean_block(rows, cutoff + timedelta(days=30)),
                mean_block(rows, cutoff - timedelta(days=1)),
            )
            for (key,), rows in analysis.rows.items()
        }
        results.append({"as_of": cutoff.isoformat(), **evaluate_cohort(estimates, outcomes, top_k)})

    validate_dataset(data_dir)
    labels = pl.read_parquet(data_dir / "evaluation.parquet")
    for result, (_, estimates) in zip(results, all_estimates, strict=True):
        by_profile: dict[str, list[float | None]] = {}
        for artist_id, label in labels.iter_rows():
            by_profile.setdefault(label, []).append(estimates[artist_id]["breakout"])
        result["breakout_by_private_synthetic_profile"] = {}
        for label, scores in sorted(by_profile.items()):
            eligible = [score for score in scores if score is not None]
            result["breakout_by_private_synthetic_profile"][label] = {
                "artists": len(scores),
                "scored": len(eligible),
                "median_score": median(eligible) if eligible else None,
            }
    return {
        "dataset_id": dataset.summary.provenance.dataset_id,
        "data_source": "synthetic",
        "feature_version": FEATURE_VERSION,
        "scoring_version": analysis.config.version,
        "window_days": int(window),
        "top_k_requested": top_k,
        "target": "Percent change from mean streams on days -7 through -1 to days +24 through +30",
        "cohort": "Same eligible artists for all four methods at every cutoff",
        "recent_growth_baseline": "Percent change from days -13 through -7 to days -6 through 0",
        "popularity_baseline": "Mean daily streams on days -6 through 0",
        "results": results,
    }


def main() -> None:
    """Run the offline synthetic evaluation and optionally publish its JSON report."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--as-of", type=date.fromisoformat, action="append")
    parser.add_argument(
        "--window-days", type=AnalysisWindow, choices=list(AnalysisWindow), default=30
    )
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k must be positive")
    try:
        report = evaluate(args.data_dir, args.as_of, args.top_k, args.window_days)
    except ValueError as error:
        parser.error(str(error))
    payload = json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8", newline="\n")
    print(payload, end="")


if __name__ == "__main__":
    main()
