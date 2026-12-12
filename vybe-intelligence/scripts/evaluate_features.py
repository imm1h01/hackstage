import argparse
from datetime import date
from pathlib import Path
from time import perf_counter

import numpy as np
import polars as pl

from app.dataset import validate_dataset
from app.intelligence.trend_dna import build_trend_dna
from app.schemas.features import AnalysisWindow, FeatureName


def main() -> None:
    """Compare synthetic profiles offline. Labels only enter the reporting join."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--window-days", type=int, choices=list(AnalysisWindow), default=30)
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    days = AnalysisWindow(args.window_days)
    dataset = validate_dataset(args.data_dir)
    as_of = args.as_of or dataset.summary.end_date
    partitions = dataset.metrics.partition_by("artist_id", as_dict=True)
    timings = []
    records = []
    for artist in dataset.artists:
        start = perf_counter()
        profile, events = build_trend_dna(
            artist,
            partitions[(artist.artist_id,)],
            dataset.summary.provenance,
            as_of,
            days,
        )
        timings.append((perf_counter() - start) * 1000)
        records.append(
            {
                "artist_id": artist.artist_id,
                "positive_anomaly": int(any(event.direction == "positive" for event in events)),
                **{feature.name: feature.score for feature in profile.features},
            }
        )

    labels = pl.read_parquet(args.data_dir / "evaluation.parquet")
    columns: tuple[FeatureName, ...] = (
        "momentum",
        "acceleration",
        "consistency",
        "virality",
        "engagement_quality",
        "audience_loyalty_proxy",
        "growth_sustainability",
        "trend_persistence",
        "anomaly_score",
        "cross_platform_spread",
        "saturation_risk",
        "market_fit",
    )
    results = (
        pl.DataFrame(records, schema_overrides=dict.fromkeys(columns, pl.Float64))
        .join(labels, on="artist_id", validate="1:1")
        .group_by("profile")
        .agg(
            pl.len().alias("artists"),
            pl.col("positive_anomaly").sum().alias("artists_with_positive_anomaly"),
            *(pl.col(name).median().round(2).alias(name) for name in columns),
        )
        .sort("profile")
    )
    print(f"Synthetic evaluation | as_of={as_of} | window_days={days}")
    print(results.write_csv(null_value="unavailable"), end="")
    p50, p95 = np.percentile(timings, [50, 95])
    print(f"Uncached Trend DNA, {len(timings)} artists: median {p50:.2f} ms, p95 {p95:.2f} ms")


if __name__ == "__main__":
    main()
