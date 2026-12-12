"""Verified snapshot of Wikimedia daily pageviews, a public-interest signal and not listening."""

import hashlib
import io
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import quote

import httpx
import polars as pl

from app.schemas.public_interest import PublicInterestProvenance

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


def article_url(title: str, start: date, end: date) -> str:
    return ENDPOINT.format(
        project=PROJECT,
        access=ACCESS,
        agent=AGENT,
        title=quote(title.replace(" ", "_"), safe=""),
        start=f"{start:%Y%m%d}00",
        end=f"{end:%Y%m%d}00",
    )


def parse_items(payload: dict, start: date, end: date) -> dict[date, int]:
    result = {}
    for item in payload["items"]:
        day = datetime.strptime(item["timestamp"][:8], "%Y%m%d").date()
        views = item["views"]
        if start <= day <= end and type(views) is int and views >= 0:
            result[day] = views
    return result


class LivePageviews:
    def __init__(self, user_agent: str, *, days: int = 365) -> None:
        self.user_agent = user_agent
        self.days = days
        self.lock = Lock()
        self.cache: dict[
            str, tuple[float, PublicInterestProvenance | None, pl.DataFrame | None]
        ] = {}
        self.backoff_until = 0.0

    def fetch(
        self, title: str
    ) -> tuple[PublicInterestProvenance | None, pl.DataFrame | None, str | None]:
        if not self.lock.acquire(timeout=0.25):
            return None, None, "wikimedia_busy"
        try:
            now = monotonic()
            cached = self.cache.get(title)
            if cached and cached[0] > now:
                return cached[1], cached[2], None if cached[1] else "no_wikipedia_pageviews"
            if now < self.backoff_until:
                return None, None, "wikimedia_rate_limited"
            retrieved = datetime.now(UTC)
            end = retrieved.date() - timedelta(days=1)
            start = end - timedelta(days=self.days - 1)
            try:
                response = httpx.get(
                    article_url(title, start, end),
                    timeout=4,
                    headers={"User-Agent": self.user_agent, "Accept": "application/json"},
                )
                if response.status_code in {429, 503}:
                    self.backoff_until = monotonic() + 60
                    return None, None, "wikimedia_rate_limited"
                if response.status_code == 404:
                    days = {}
                else:
                    response.raise_for_status()
                    days = parse_items(response.json(), start, end)
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                return None, None, "wikimedia_pageviews_unavailable"
            provenance = rows = None
            if days:
                # The cutoff is the newest reported day, while gaps inside the window stay null.
                end = max(days)
                rows = pl.DataFrame(
                    sorted(days.items()), schema={"date": pl.Date, METRIC: pl.Int64}, orient="row"
                )
                provenance = PublicInterestProvenance(
                    license=LICENSE,
                    project=PROJECT,
                    access=ACCESS,
                    agent=AGENT,
                    article_title=title,
                    collected_at=retrieved,
                    period_start=start,
                    period_end=end,
                    revision=hashlib.sha256(response.content).hexdigest(),
                    observed_days=len(days),
                    expected_days=(end - start).days + 1,
                )
            if len(self.cache) >= 128:
                self.cache.pop(next(iter(self.cache)))
            self.cache[title] = (now + (3600 if days else 300), provenance, rows)
            return provenance, rows, None if days else "no_wikipedia_pageviews"
        finally:
            self.lock.release()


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
