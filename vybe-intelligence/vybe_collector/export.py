import hashlib
import io
import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import polars as pl
from pydantic import TypeAdapter

from .contract import (
    DEFINITIONS,
    METRIC_SCHEMA,
    SCHEMA_VERSION,
    UPSTREAM_COMMIT,
    Artist,
    Digest,
    Metric,
    Period,
    Record,
    Use,
    validate_identity_ownership,
)
from .coverage import report_for
from .importer import Collection, Provenance

FILES = ("artists.json", "metrics.parquet", "coverage_report.json")
ARTISTS = TypeAdapter(list[Artist])


class Summary(Record):
    artist_count: int
    observation_count: int
    observed_period: Period


class Manifest(Record):
    schema_version: Literal["vybe-real-artists-1"]
    source: Literal["observed_real_artist_history"]
    upstream_contract_commit: str
    dataset_id: str
    summary: Summary
    provenance: Provenance
    sha256: dict[str, Digest]


@dataclass(frozen=True)
class RealDataset:
    manifest: Manifest
    artists: tuple[Artist, ...]
    metrics: pl.DataFrame
    coverage: dict

    def history(self, artist_id: str, metrics: tuple[Metric, ...], *, use: Use) -> pl.DataFrame:
        """Return the requested artist history only for expressly permitted uses."""
        self.manifest.provenance.check_storage()
        if use not in ("descriptive", "forecasting", "model_training"):
            raise ValueError(f"unsupported usage: {use}")
        if not metrics or set(metrics) - DEFINITIONS.keys() or len(set(metrics)) != len(metrics):
            raise ValueError("specify distinct supported metrics")
        mapping = self.manifest.provenance.metric_sources()
        if artist_id not in mapping:
            raise ValueError("unknown real artist ID")
        for metric in metrics:
            source = mapping[artist_id].get(metric)
            if source and not self.manifest.provenance.sources[source].permission.permits(use):
                raise ValueError(f"{metric}: source does not authorize {use}")
        return self.metrics.filter(pl.col("artist_id") == artist_id).select(
            "artist_id", "date", *metrics
        )

    def require_handoff_permission(self) -> None:
        self.manifest.provenance.check_storage()
        for source_id, source in self.manifest.provenance.sources.items():
            if not source.permission.handoff:
                raise ValueError(f"{source_id}: dataset handoff is not authorized")


def json_bytes(data: object) -> bytes:
    return (json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def manifest_for(collection: Collection, checksums: dict[str, str]) -> Manifest:
    daily = collection.metrics["date"]
    summary = Summary(
        artist_count=len(collection.artists),
        observation_count=collection.metrics.height,
        observed_period=Period(start=daily.min(), end=daily.max()),
    )
    fields = {
        "schema_version": SCHEMA_VERSION,
        "source": "observed_real_artist_history",
        "upstream_contract_commit": UPSTREAM_COMMIT,
        "summary": summary.model_dump(mode="json"),
        "provenance": collection.provenance.model_dump(mode="json"),
        "sha256": checksums,
    }
    return Manifest.model_validate_json(
        json_bytes(
            {
                **fields,
                "dataset_id": f"vybe-real-{digest(json_bytes(fields))}",
            }
        )
    )


def export_dataset(collection: Collection, directory: Path) -> Manifest:
    """Stage a complete verified dataset beside its destination and publish it once."""
    directory = directory.resolve()
    if "synthetic" in {part.lower() for part in directory.parts} or directory.exists():
        raise ValueError("output must be a new real-data directory")
    directory.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".vybe-staging-", dir=directory.parent))
    try:
        (staging / "artists.json").write_bytes(
            json_bytes([artist.model_dump(mode="json") for artist in collection.artists])
        )
        collection.metrics.write_parquet(staging / "metrics.parquet", compression="zstd")
        (staging / "coverage_report.json").write_bytes(json_bytes(report_for(collection)))
        checksums = {name: digest((staging / name).read_bytes()) for name in FILES}
        manifest = manifest_for(collection, checksums)
        (staging / "manifest.json").write_bytes(json_bytes(manifest.model_dump(mode="json")))
        load_real_dataset(staging)
        staging.rename(directory)
    finally:
        if staging.is_dir():
            shutil.rmtree(staging)
    return manifest


def validate_rows(collection: Collection) -> None:
    metrics = collection.metrics
    provenance = collection.provenance
    ids = {artist.artist_id for artist in collection.artists}
    mappings = provenance.metric_sources()
    if set(mappings) != ids:
        raise ValueError("provenance artist roster differs from artist metadata")
    if set(provenance.sources) != {item.source for item in provenance.files}:
        raise ValueError("provenance source roster differs from input sources")
    if metrics.schema != METRIC_SCHEMA or metrics.is_empty():
        raise ValueError("unexpected Parquet schema or empty measurements")
    keys = metrics.select("artist_id", "date")
    if keys.is_duplicated().any() or not keys.equals(keys.sort("artist_id", "date")):
        raise ValueError("artist/date keys must be unique and sorted")
    if (
        metrics["date"].null_count()
        or not set(metrics["artist_id"]) <= ids
        or metrics["date"].min() < provenance.expected_period.start
        or metrics["date"].max() > provenance.expected_period.end
    ):
        raise ValueError("invalid artist or calendar date in Parquet")
    if metrics.filter(
        pl.all_horizontal(pl.col(metric).is_null() for metric in DEFINITIONS)
        | pl.any_horizontal(pl.col(metric) < 0 for metric in DEFINITIONS)
    ).height:
        raise ValueError("unexpected empty row or negative metric count in Parquet")
    for (artist_id,), rows in metrics.partition_by("artist_id", as_dict=True).items():
        for metric in DEFINITIONS.keys() - mappings[artist_id].keys():
            if rows[metric].null_count() != rows.height:
                raise ValueError(f"{metric}: values lack source provenance")


def load_real_dataset(directory: Path) -> RealDataset:
    """Validate and read a real artist dataset without using the synthetic loader."""
    manifest = Manifest.model_validate_json((directory / "manifest.json").read_bytes())
    if set(manifest.sha256) != set(FILES):
        raise ValueError("unexpected manifest artifact list")
    manifest.provenance.check_storage()
    payloads = {name: (directory / name).read_bytes() for name in FILES}
    for name, payload in payloads.items():
        if digest(payload) != manifest.sha256[name]:
            raise ValueError(f"checksum mismatch: {name}")
    artists = ARTISTS.validate_json(payloads["artists.json"])
    validate_identity_ownership(artists)
    metrics = pl.read_parquet(io.BytesIO(payloads["metrics.parquet"]))
    collection = Collection(tuple(artists), metrics, manifest.provenance)
    validate_rows(collection)
    if manifest != manifest_for(collection, manifest.sha256):
        raise ValueError("manifest summary, integrity ID or upstream contract mismatch")
    coverage = json.loads(payloads["coverage_report.json"])
    if coverage != report_for(collection):
        raise ValueError("coverage report differs from the observed data")
    return RealDataset(manifest, collection.artists, metrics, coverage)
