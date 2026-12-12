import hashlib
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Literal

import polars as pl
from pydantic import TypeAdapter

from app.schemas.artists import Artist, DatasetRecord, DatasetSummary, Observation

ARTIST_COUNT = 120
DAYS = 180
PROFILES = (
    "steady",
    "rising",
    "declining",
    "cyclic",
    "late_surge",
    "flash_spike",
    "step_change",
    "volatile",
)
ARTIFACTS = ("artists.json", "metrics.parquet", "evaluation.parquet")
METRIC_SCHEMA = {
    "artist_id": pl.String,
    "date": pl.Date,
    "streams": pl.Int64,
    "listeners": pl.Int64,
    "saves": pl.Int64,
}
EVALUATION_SCHEMA = {"artist_id": pl.String, "profile": pl.String}


class Manifest(DatasetRecord):
    summary: DatasetSummary
    seed: int
    schema_version: Literal[1] = 1
    sha256: dict[str, str]


@dataclass(frozen=True)
class Dataset:
    summary: DatasetSummary
    artists: tuple[Artist, ...]
    metrics: pl.DataFrame


def sha256(path: Path) -> str:
    """Hash a dataset artifact."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_dataset(directory: Path) -> Dataset:
    """Check integrity and public records, then load the service's data snapshot."""
    manifest = Manifest.model_validate_json((directory / "manifest.json").read_bytes())
    summary = manifest.summary
    if set(manifest.sha256) != set(ARTIFACTS):
        raise ValueError("Manifest must list exactly the supported dataset artifacts")
    for filename in ARTIFACTS[:2]:
        if sha256(directory / filename) != manifest.sha256[filename]:
            raise ValueError(f"Checksum mismatch: {filename}")

    artists = TypeAdapter(list[Artist]).validate_json((directory / "artists.json").read_bytes())
    ids = {artist.artist_id for artist in artists}
    expected_ids = {f"vybe-{index:03d}" for index in range(1, ARTIST_COUNT + 1)}
    if len(artists) != ARTIST_COUNT or ids != expected_ids:
        raise ValueError("Unexpected artist roster or duplicate IDs")
    if len({artist.name for artist in artists}) != ARTIST_COUNT:
        raise ValueError("Artist names must be distinct")

    metrics = pl.read_parquet(directory / "metrics.parquet")
    if metrics.schema != METRIC_SCHEMA or any(metrics.null_count().row(0)):
        raise ValueError("Metrics contain unexpected columns, types, or nulls")

    if (
        summary.artist_count != ARTIST_COUNT
        or summary.observation_count != ARTIST_COUNT * DAYS
        or summary.days_per_artist != DAYS
        or summary.profile_count != len(PROFILES)
        or summary.end_date != summary.start_date + timedelta(days=DAYS - 1)
        or metrics.height != summary.observation_count
    ):
        raise ValueError("Unexpected dataset dimensions or date range")

    dates = {summary.start_date + timedelta(days=day) for day in range(DAYS)}
    expected_keys = {(artist_id, day) for artist_id in ids for day in dates}
    if set(metrics.select("artist_id", "date").iter_rows()) != expected_keys:
        raise ValueError("Missing or repeated artist/day observations")

    invalid = metrics.filter(
        (pl.col("saves") < 0)
        | (pl.col("saves") > pl.col("listeners"))
        | (pl.col("listeners") > pl.col("streams"))
    )
    if not invalid.is_empty():
        raise ValueError("Expected 0 <= saves <= listeners <= streams")
    return Dataset(
        summary,
        tuple(sorted(artists, key=lambda artist: artist.artist_id)),
        metrics.sort("artist_id", "date"),
    )


def validate_dataset(directory: Path) -> Dataset:
    """Validate public and private dataset artifacts without serving labels."""
    dataset = load_dataset(directory)
    manifest = Manifest.model_validate_json((directory / "manifest.json").read_bytes())
    path = directory / "evaluation.parquet"
    if sha256(path) != manifest.sha256[path.name]:
        raise ValueError("Checksum mismatch: evaluation.parquet")
    labels = pl.read_parquet(path)
    if labels.schema != EVALUATION_SCHEMA or any(labels.null_count().row(0)):
        raise ValueError("Unexpected evaluation schema, or null labels")
    if Counter(labels["artist_id"]) != Counter(artist.artist_id for artist in dataset.artists):
        raise ValueError("Each artist must have exactly one evaluation label")
    if Counter(labels["profile"]) != dict.fromkeys(PROFILES, ARTIST_COUNT // len(PROFILES)):
        raise ValueError("Expected an equal distribution across all eight profiles")
    return dataset


def history_records(rows: pl.DataFrame) -> list[Observation]:
    """Convert selected public metrics into typed HTTP records."""
    return [Observation.model_validate(row) for row in rows.iter_rows(named=True)]
