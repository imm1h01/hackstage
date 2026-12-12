import argparse
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import polars as pl
from numpy.typing import NDArray
from pydantic import TypeAdapter

from app.dataset import (
    ARTIFACTS,
    ARTIST_COUNT,
    DAYS,
    EVALUATION_SCHEMA,
    METRIC_SCHEMA,
    PROFILES,
    Manifest,
    sha256,
    validate_dataset,
)
from app.schemas.artists import Artist, DatasetSummary, Provenance

DEFAULT_DIRECTORY = Path("data/synthetic")
DEFAULT_SEED = 20261212
DEFAULT_START = date(2025, 1, 1)


def profile_curves(t: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return one normalized activity curve per evaluation profile."""
    return np.stack(
        (
            np.ones_like(t),
            0.45 + 1.65 * t,
            1.9 - 1.35 * t,
            1.05 + 0.45 * np.sin(2 * np.pi * 6 * t),
            0.7 + 1.8 / (1 + np.exp(-28 * (t - 0.77))),
            0.75 + 2.8 * np.exp(-(((t - 0.42) / 0.038) ** 2)),
            np.where(t < 0.5, 0.6, 1.6),
            1.0 + 0.3 * np.sin(2 * np.pi * 17 * t) + 0.22 * np.cos(2 * np.pi * 41 * t),
        )
    )


def generate_dataset(directory: Path, seed: int, start: date) -> DatasetSummary:
    """Generate a deterministic dataset and publish it after validation."""
    if directory.exists():
        raise FileExistsError(f"Dataset directory already exists: {directory}")
    rng = np.random.default_rng(seed)
    t = np.linspace(0.0, 1.0, DAYS)
    curves = profile_curves(t)
    profile_ids = rng.permutation(np.tile(np.arange(len(PROFILES)), ARTIST_COUNT // len(PROFILES)))
    first = (
        "Aven",
        "Brindle",
        "Coda",
        "Demi",
        "Elow",
        "Fable",
        "Glim",
        "Haven",
        "Iona",
        "Juno",
        "Kestrel",
        "Luma",
        "Morrow",
        "Niven",
        "Orla",
    )
    last = (
        "Copperline",
        "Driftglass",
        "Echowood",
        "Flintlight",
        "Hushfield",
        "Juniperfall",
        "Moonweft",
        "Starhollow",
    )
    genres = ("Electronic", "Hip-hop", "Indie", "Jazz", "Pop", "R&B")
    countries = ("BR", "CA", "DE", "GB", "JP", "RO", "US")
    dates = [start + timedelta(days=day) for day in range(DAYS)]
    artists = []
    labels = []
    rows = []
    for index, profile_id in enumerate(profile_ids):
        artist_id = f"vybe-{index + 1:03d}"
        artists.append(
            Artist(
                artist_id=artist_id,
                name=f"{first[index // len(last)]} {last[index % len(last)]}",
                genre=str(rng.choice(genres)),
                country=str(rng.choice(countries)),
            )
        )
        labels.append((artist_id, PROFILES[profile_id]))
        baseline = rng.uniform(180, 4000)
        noise = rng.lognormal(0, 0.27 if PROFILES[profile_id] == "volatile" else 0.07, DAYS)
        weekday = 1 + 0.08 * np.sin(2 * np.pi * np.arange(DAYS) / 7)
        streams = rng.poisson(baseline * curves[profile_id] * noise * weekday)
        listeners = rng.binomial(streams, rng.uniform(0.5, 0.85))
        saves = rng.binomial(listeners, rng.uniform(0.03, 0.13))
        rows.extend(
            (artist_id, day, int(stream), int(listener), int(save))
            for day, stream, listener, save in zip(dates, streams, listeners, saves, strict=True)
        )

    summary = DatasetSummary(
        provenance=Provenance(
            dataset_id=f"vybe-synthetic-v1-{seed}-{start.isoformat()}",
            generator_version="1",
            description="Fictional artists and simulated daily metrics. No real artist data.",
        ),
        artist_count=ARTIST_COUNT,
        observation_count=ARTIST_COUNT * DAYS,
        days_per_artist=DAYS,
        profile_count=len(PROFILES),
        start_date=start,
        end_date=dates[-1],
    )
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent, prefix=".dataset-") as staging:
        generated = Path(staging) / "dataset"
        generated.mkdir()
        (generated / "artists.json").write_bytes(
            TypeAdapter(list[Artist]).dump_json(artists, indent=2) + b"\n"
        )
        pl.DataFrame(rows, schema=METRIC_SCHEMA, orient="row").write_parquet(
            generated / "metrics.parquet"
        )
        pl.DataFrame(labels, schema=EVALUATION_SCHEMA, orient="row").write_parquet(
            generated / "evaluation.parquet"
        )
        manifest = Manifest(
            summary=summary,
            seed=seed,
            sha256={name: sha256(generated / name) for name in ARTIFACTS},
        )
        (generated / "manifest.json").write_text(
            manifest.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        validate_dataset(generated)
        generated.rename(directory)
    return summary


def main() -> None:
    """Run the dataset generator."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_DIRECTORY)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START)
    args = parser.parse_args()
    print(generate_dataset(args.output, args.seed, args.start).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
