"""Observed ListenBrainz community charts and MusicBrainz artist metadata."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from itertools import batched
from threading import Lock
from time import monotonic

import httpx

from app.data.listenbrainz import count
from app.data.musicbrainz import mbid
from app.data.niche_catalog import fold
from app.data.niche_sources import COUNTRY_NAMES, ProviderFailure, reject_challenge
from app.schemas.real_market import MarketBenchmark, PopularArtist

CHART = "https://api.listenbrainz.org/1/stats/sitewide/artists"
METADATA = "https://api.listenbrainz.org/1/metadata/artist/"
CHART_SIZE = 1000
METADATA_BATCH_SIZE = 75
SOURCE_URL = f"{CHART}?range=month&count={CHART_SIZE}"
TAG_LIMIT = 6
SPOKEN_GENRES = {
    "audio drama",
    "audiobook",
    "interview",
    "podcast",
    "radio drama",
    "spoken word",
    "spokenword",
    "stand up comedy",
}
GENRE_ALIASES = {
    "r b": "rhythm and blues",
    "r and b": "rhythm and blues",
    "edm": "electronic dance music",
}


def genre_key(value: str) -> str:
    key = " ".join(re.findall(r"[^\W_]+", fold(value)))
    return GENRE_ALIASES.get(key, key)


def epoch(value: object) -> datetime | None:
    if type(value) is not int:
        return None
    try:
        return datetime.fromtimestamp(value, UTC)
    except (OSError, OverflowError, ValueError):
        return None


def read_genres(row: dict) -> list[str]:
    tags = row.get("tag")
    items = tags.get("artist") if isinstance(tags, dict) else None
    ranked = {}
    for item in items if isinstance(items, list) else ():
        if not isinstance(item, dict) or not mbid(item.get("genre_mbid")):
            continue
        text = item.get("tag")
        votes = count(item.get("count"))
        if not isinstance(text, str) or not text.strip() or not votes:
            continue
        name = text.strip()
        key = genre_key(name)
        if key and (key not in ranked or votes > ranked[key][0]):
            ranked[key] = (votes, name)
    return [
        name for _, name in sorted(ranked.values(), key=lambda row: (-row[0], row[1]))[:TAG_LIMIT]
    ]


class PopularCharts:
    def __init__(self, user_agent: str, *, transport: httpx.BaseTransport | None = None) -> None:
        self.user_agent = user_agent
        self.transport = transport
        self.lock = Lock()
        self.cached: tuple[MarketBenchmark, list[PopularArtist]] | None = None
        self.expires = 0.0

    def snapshot(self) -> tuple[MarketBenchmark, list[PopularArtist]]:
        with self.lock:
            if self.cached and monotonic() < self.expires:
                return self.cached
            with httpx.Client(
                timeout=3.0,
                headers={"User-Agent": self.user_agent, "Accept": "application/json"},
                transport=self.transport,
            ) as client:
                snapshot, rows = self._fetch(client)
            ttl = 1800 if snapshot.status == "available" else 45
            if snapshot.status == "available" and sum(bool(row.genres) for row in rows) * 2 < len(
                rows
            ):
                ttl = 120
            self.cached = snapshot, rows
            self.expires = monotonic() + ttl
            return self.cached

    def _fetch(self, client: httpx.Client) -> tuple[MarketBenchmark, list[PopularArtist]]:
        try:
            response = client.get(CHART, params={"range": "month", "count": CHART_SIZE})
            reject_challenge(response)
            response.raise_for_status()
            payload = response.json()["payload"]
            if not isinstance(payload["artists"], list):
                raise ValueError("Invalid ListenBrainz chart")
        except (httpx.HTTPError, ProviderFailure, ValueError, TypeError, KeyError):
            return MarketBenchmark(
                status="unavailable", reason="listening_chart_unavailable", source_url=SOURCE_URL
            ), []
        metadata = self._enrich(client, payload["artists"])
        rows = []
        seen = set()
        for rank, row in enumerate(payload["artists"][:CHART_SIZE], start=1):
            if not isinstance(row, dict):
                continue
            name, listens = row.get("artist_name"), count(row.get("listen_count"))
            if not isinstance(name, str) or not name.strip() or listens is None:
                continue
            identifier = mbid(row.get("artist_mbid"))
            key = identifier or fold(name)
            if key in seen:
                continue
            seen.add(key)
            details = metadata.get(identifier, {})
            area = details.get("area")
            tags = read_genres(details)
            genres = [name for name in tags if genre_key(name) not in SPOKEN_GENRES]
            if tags and not genres:
                continue
            rows.append(
                PopularArtist(
                    name=name.strip(),
                    rank=rank,
                    listen_count=listens,
                    url=f"https://musicbrainz.org/artist/{identifier}" if identifier else None,
                    country=COUNTRY_NAMES.get(area) if isinstance(area, str) else None,
                    area=area if isinstance(area, str) else None,
                    genres=genres,
                )
            )
        return MarketBenchmark(
            status="available" if rows else "unavailable",
            reason=None if rows else "listening_chart_empty",
            source_url=SOURCE_URL,
            observed_at=epoch(payload.get("last_updated")),
            period_start=epoch(payload.get("from_ts")),
            period_end=epoch(payload.get("to_ts")),
        ), rows

    @staticmethod
    def _enrich(client: httpx.Client, rows: list) -> dict[str, dict]:
        identifiers = dict.fromkeys(
            identifier
            for row in rows[:CHART_SIZE]
            if isinstance(row, dict) and (identifier := mbid(row.get("artist_mbid")))
        )

        def metadata(batch: tuple[str, ...]) -> dict[str, dict]:
            try:
                response = client.get(
                    METADATA, params={"inc": "tag", "artist_mbids": ",".join(batch)}
                )
                reject_challenge(response)
                response.raise_for_status()
                data = response.json()
            except (httpx.HTTPError, ProviderFailure, ValueError):
                return {}
            allowed = set(batch)
            return (
                {
                    identifier: row
                    for row in data
                    if isinstance(row, dict)
                    and (identifier := mbid(row.get("artist_mbid"))) in allowed
                }
                if isinstance(data, list)
                else {}
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            return {
                identifier: row
                for batch in pool.map(
                    metadata, batched(identifiers, METADATA_BATCH_SIZE, strict=False)
                )
                for identifier, row in batch.items()
            }
