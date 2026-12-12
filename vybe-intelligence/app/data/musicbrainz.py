"""Rate-bounded MusicBrainz artist search and lookup."""

import re
import unicodedata
from threading import Lock
from time import monotonic, sleep
from urllib.parse import unquote, urlsplit
from uuid import UUID

import httpx

from app.data.wikidata import QID
from app.schemas.real import RealIdentity, SearchProviderStatus

API = "https://musicbrainz.org/ws/2/artist"
USER_AGENT = "VYBE-Intelligence/0.1 (https://github.com/imm1h01/hackstage)"
PAGE_SIZE = 100


def mbid(value: object) -> str | None:
    if not isinstance(value, str) or not re.fullmatch(r"[a-fA-F0-9-]{36}", value):
        return None
    try:
        return str(UUID(value))
    except ValueError:
        return None


def wikipedia_title(url: object) -> str | None:
    if not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    if parsed.scheme in {"http", "https"} and parsed.netloc == "en.wikipedia.org":
        if parsed.path.startswith("/wiki/") and not parsed.fragment:
            title = unquote(parsed.path.removeprefix("/wiki/")).replace("_", " ")
            if title and ":" not in title:
                return title
    return None


def as_identity(row: dict) -> RealIdentity | None:
    identifier = mbid(row.get("id"))
    name = row.get("name")
    if not identifier or not isinstance(name, str) or not name.strip():
        return None
    provider_ids = {"musicbrainz": identifier}
    qids, titles = set(), set()
    for relation in row.get("relations") or []:
        if not isinstance(relation, dict) or relation.get("ended"):
            continue
        url = (relation.get("url") or {}).get("resource")
        if not isinstance(url, str):
            continue
        parsed = urlsplit(url)
        if relation.get("type") == "wikidata" and parsed.netloc in {
            "www.wikidata.org",
            "wikidata.org",
        }:
            qid = parsed.path.rsplit("/", 1)[-1]
            if QID.fullmatch(qid):
                qids.add(qid)
        if relation.get("type") == "wikipedia" and (title := wikipedia_title(url)):
            titles.add(title)
    if len(qids) == 1:
        provider_ids["wikidata"] = qids.pop()
    return RealIdentity(
        artist_id=f"vybe-real-mb-{UUID(identifier).hex}",
        name=name,
        aliases=list(
            dict.fromkeys(
                alias["name"]
                for alias in (row.get("aliases") or [])
                if isinstance(alias, dict) and isinstance(alias.get("name"), str)
            )
        ),
        country=row.get("country") or None,
        artist_type=row.get("type") or None,
        disambiguation=row.get("disambiguation") or None,
        wikipedia_title=titles.pop() if len(titles) == 1 else None,
        genre=None,
        provider_ids=provider_ids,
        identity_source="musicbrainz",
        match_status="verified_identity",
    )


def search_expression(query: str) -> str:
    query = unicodedata.normalize("NFC", query)
    escaped = re.sub(r'([\\"])', r"\\\1", query)
    # Quote literal names, and add an AND expression for partial words.
    prefix = " AND ".join(f"{word}*" for word in re.findall(r"[^\W_]+", query))
    phrase = f'"{escaped}"'
    terms = f"({phrase} OR ({prefix}))" if prefix else phrase
    return f"artist:{terms} OR alias:{terms}"


class MusicBrainz:
    def __init__(self, user_agent: str = USER_AGENT, timeout: float = 3) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.lock = Lock()
        self.next_request = 0.0
        self.cache: dict[tuple, tuple[float, dict | None]] = {}
        self.summaries: dict[str, RealIdentity] = {}

    def artist_page(self, query: str, offset: int) -> tuple[SearchProviderStatus, dict | None]:
        return self._request(
            API + "/",
            {
                "query": query,
                "fmt": "json",
                "limit": PAGE_SIZE,
                "offset": offset,
            },
        )

    def artist_record(self, identifier: str) -> tuple[SearchProviderStatus, dict | None]:
        return self._request(
            f"{API}/{identifier}", {"fmt": "json", "inc": "aliases+url-rels+genres"}
        )

    def musical_release_groups(
        self, identifiers: list[str]
    ) -> tuple[SearchProviderStatus, dict | None]:
        terms = " OR ".join(identifiers)
        return self._request(
            "https://musicbrainz.org/ws/2/release-group/",
            {"query": f"rgid:({terms})", "fmt": "json", "limit": len(identifiers)},
        )

    def _request(
        self, url: str, params: dict[str, str | int]
    ) -> tuple[SearchProviderStatus, dict | None]:
        if not self.lock.acquire(timeout=2):
            return "busy", None
        try:
            key = (url, *params.items())
            cached = self.cache.get(key)
            if cached and cached[0] > monotonic():
                return "available", cached[1]
            for attempt in range(2):
                delay = self.next_request - monotonic()
                if delay > 1.1:
                    return "rate_limited", None
                sleep(max(0, delay))
                self.next_request = monotonic() + 1.05
                try:
                    response = httpx.get(
                        url,
                        params=params,
                        timeout=self.timeout,
                        headers={"User-Agent": self.user_agent, "Accept": "application/json"},
                    )
                    if response.status_code in {429, 503}:
                        retry_after = response.headers.get("Retry-After", "1")
                        seconds = (
                            int(retry_after)
                            if retry_after.isascii() and retry_after.isdigit()
                            else 60
                        )
                        self.next_request = max(self.next_request, monotonic() + seconds)
                        if attempt == 0 and seconds <= 1:
                            continue
                        return "rate_limited", None
                    if response.status_code == 404:
                        payload = None
                    else:
                        response.raise_for_status()
                        payload = response.json()
                        if not isinstance(payload, dict):
                            return "unavailable", None
                except httpx.TransportError:
                    if attempt == 0:
                        continue
                    return "unavailable", None
                except (httpx.HTTPError, ValueError):
                    return "unavailable", None
                if len(self.cache) >= 512:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[key] = (monotonic() + (3600 if payload is not None else 60), payload)
                return "available", payload
            return "rate_limited", None
        finally:
            self.lock.release()

    def search(
        self, query: str, offset: int = 0, limit: int = PAGE_SIZE
    ) -> tuple[SearchProviderStatus, list[tuple[RealIdentity, int]], int]:
        status, payload = self._request(
            API + "/",
            {"query": search_expression(query), "fmt": "json", "limit": limit, "offset": offset},
        )
        if not payload or not isinstance(payload.get("artists"), list):
            return (status if status != "available" else "unavailable"), [], 0
        matches = []
        with self.lock:
            for row in payload["artists"]:
                if isinstance(row, dict) and (artist := as_identity(row)):
                    score = row.get("score")
                    matches.append((artist, score if type(score) is int else 0))
                    self.summaries[artist.provider_ids["musicbrainz"]] = artist
            while len(self.summaries) > 1024:
                self.summaries.pop(next(iter(self.summaries)))
        total = payload.get("count")
        return status, matches, total if type(total) is int else 0

    def lookup(self, identifier: str) -> tuple[SearchProviderStatus, RealIdentity | None]:
        status, payload = self._request(
            f"{API}/{identifier}",
            {"fmt": "json", "inc": "aliases+url-rels"},
        )
        if payload:
            return status, as_identity(payload)
        if status != "available":
            with self.lock:
                return status, self.summaries.get(identifier)
        return status, None
