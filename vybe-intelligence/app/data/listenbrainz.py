"""Cumulative ListenBrainz community statistics for resolved artist MBIDs."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Lock
from time import monotonic

import httpx

from app.data.musicbrainz import mbid
from app.schemas.real import ArtistListening, ListeningItem, RealCapability

API = "https://api.listenbrainz.org/1/popularity"


def count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def ranked_items(rows: list | None, releases: bool) -> list[ListeningItem] | None:
    if rows is None:
        return None
    result = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if releases:
            group = row.get("release_group") or {}
            name, identifier = group.get("name"), mbid(row.get("release_group_mbid"))
        else:
            name, identifier = row.get("recording_name"), mbid(row.get("recording_mbid"))
        listens = count(row.get("total_listen_count"))
        if isinstance(name, str) and name and identifier and listens is not None:
            result.append(ListeningItem(mbid=identifier, name=name, listens=listens))
        if len(result) == 5:
            break
    return result


class ListenBrainz:
    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent
        self.lock = Lock()
        self.cache: dict[str, tuple[float, ArtistListening]] = {}
        self.backoff_until = 0.0

    def _request(self, path: str, identifier: str, *, post: bool = False) -> list | None:
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        try:
            if post:
                response = httpx.post(
                    f"{API}/{path}",
                    json={"artist_mbids": [identifier]},
                    headers=headers,
                    timeout=3,
                )
            else:
                response = httpx.get(f"{API}/{path}/{identifier}", headers=headers, timeout=3)
            if response.status_code == 429:
                self.backoff_until = monotonic() + 60
            response.raise_for_status()
            payload = response.json()
            return payload if isinstance(payload, list) else None
        except (httpx.HTTPError, ValueError):
            return None

    def artist(self, identifier: str | None) -> ArtistListening:
        if not (identifier := mbid(identifier)):
            return ArtistListening(
                availability=RealCapability(
                    status="unavailable",
                    reason="verified_musicbrainz_id_unavailable",
                )
            )
        if not self.lock.acquire(timeout=0.25):
            return ArtistListening(
                artist_mbid=identifier,
                availability=RealCapability(
                    status="unavailable",
                    reason="listenbrainz_busy",
                ),
            )
        try:
            now = monotonic()
            cached = self.cache.get(identifier)
            if cached and cached[0] > now:
                return cached[1]
            if now < self.backoff_until:
                return ArtistListening(
                    artist_mbid=identifier,
                    availability=RealCapability(
                        status="unavailable",
                        reason="listenbrainz_rate_limited",
                    ),
                )
            with ThreadPoolExecutor(max_workers=3) as pool:
                totals = pool.submit(self._request, "artist", identifier, post=True)
                tracks = pool.submit(self._request, "top-recordings-for-artist", identifier)
                releases = pool.submit(self._request, "top-release-groups-for-artist", identifier)
            rows, top_tracks, top_releases = totals.result(), tracks.result(), releases.result()
            row = next(
                (
                    entry
                    for entry in rows or []
                    if isinstance(entry, dict) and entry.get("artist_mbid") == identifier
                ),
                {},
            )
            listens = count(row.get("total_listen_count"))
            listeners = count(row.get("total_user_count"))
            tracks = ranked_items(top_tracks, False)
            releases = ranked_items(top_releases, True)
            available = listens is not None or listeners is not None or bool(tracks or releases)
            reason = None
            if not available:
                reason = "listenbrainz_unavailable" if rows is None else "listenbrainz_has_no_data"
            result = ArtistListening(
                artist_mbid=identifier,
                total_listens=listens,
                unique_listeners=listeners,
                retrieved_at=datetime.now(UTC)
                if any(value is not None for value in (rows, top_tracks, top_releases))
                else None,
                availability=RealCapability(
                    status="available" if available else "unavailable", reason=reason
                ),
                top_tracks=tracks,
                top_release_groups=releases,
            )
            if len(self.cache) >= 512:
                self.cache.pop(next(iter(self.cache)))
            ttl = (
                1800 if all(value is not None for value in (rows, top_tracks, top_releases)) else 30
            )
            self.cache[identifier] = (now + ttl, result)
            return result
        finally:
            self.lock.release()
