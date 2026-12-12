"""Verified snapshot of Wikimedia daily pageviews, a public-interest signal and not listening."""

import hashlib
import io
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl

METRIC = "public_interest_views"
SCHEMA_VERSION = "vybe-public-interest-1"
LICENSE = "CC0-1.0"
ENDPOINT = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
    "{project}/{access}/{agent}/{title}/daily/{start}/{end}"
)
PROJECT, ACCESS, AGENT = "en.wikipedia", "all-access", "user"
SCHEMA = {"artist_id": pl.String, "date": pl.Date, METRIC: pl.Int64}
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data/public_interest"


@dataclass(frozen=True)
class PageviewSnapshot:
    manifest: dict
    views: pl.DataFrame
    revision: str
    start: date
    end: date
    articles: dict[str, dict]

    def history(self, artist_id: str) -> pl.DataFrame:
        return self.views.filter(pl.col("artist_id") == artist_id).sort("date")


def write_snapshot(directory: Path, views: pl.DataFrame, manifest: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    views.sort("artist_id", "date").write_parquet(buffer, compression="zstd")
    payload = buffer.getvalue()
    manifest = {**manifest, "sha256": {"views.parquet": hashlib.sha256(payload).hexdigest()}}
    (directory / "views.parquet").write_bytes(payload)
    (directory / "manifest.json").write_bytes(
        (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    )


def load_snapshot(directory: Path) -> PageviewSnapshot:
    """Reject anything that is not the exact verified pageview snapshot."""
    raw = (directory / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    if (manifest["schema_version"], manifest["metric"]) != (SCHEMA_VERSION, METRIC):
        raise ValueError("unsupported public-interest snapshot")
    payload = (directory / "views.parquet").read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest["sha256"]["views.parquet"]:
        raise ValueError("public-interest checksum mismatch")
    views = pl.read_parquet(io.BytesIO(payload))
    start = date.fromisoformat(manifest["period"]["start"])
    end = date.fromisoformat(manifest["period"]["end"])
    articles = {row["artist_id"]: row for row in manifest["artists"]}
    if views.schema != SCHEMA or views.select("artist_id", "date").is_duplicated().any():
        raise ValueError("invalid public-interest rows")
    if views.height and (
        views[METRIC].null_count()
        or views[METRIC].min() < 0
        or views["date"].min() < start
        or views["date"].max() > end
        or not set(views["artist_id"]) <= articles.keys()
    ):
        raise ValueError("public-interest rows outside their declared scope")
    return PageviewSnapshot(manifest, views, hashlib.sha256(raw).hexdigest(), start, end, articles)
