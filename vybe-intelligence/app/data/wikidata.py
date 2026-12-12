"""Rate-bounded Wikidata identity candidates. No historical metrics are fetched."""

import re
from threading import Lock
from time import monotonic
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

import httpx

from app.schemas.real import RealIdentity

API = "https://www.wikidata.org/w/api.php"
QID = re.compile(r"Q[1-9][0-9]{0,15}\Z")
MUSIC_DESCRIPTION = re.compile(
    r"\b(band|singer|musician|rapper|composer|vocalist|songwriter|disc jockey|"
    r"musical group|music group|music producer|music duo|pianist|guitarist|drummer|"
    r"vocal group|recording artist|music artist|orchestra|DJ|bassist)\b",
    re.IGNORECASE,
)
NON_ARTIST_DESCRIPTION = re.compile(
    r"\b(discography|disambiguation|record label|list of|"
    r"(album|single|song|track|film|documentary|book|tour|EP) by)\b",
    re.IGNORECASE,
)
type ProviderStatus = Literal["available", "rate_limited", "busy", "unavailable"]


def wikidata_artist_id(qid: str) -> str:
    return (
        "vybe-real-" + uuid5(NAMESPACE_URL, f"https://vybe.local/real-artists/wikidata/{qid}").hex
    )


class WikidataSearch:
    def __init__(self, user_agent: str) -> None:
        self.user_agent = user_agent
        self.lock = Lock()
        self.next_request = 0.0
        self.cache: dict[str, tuple[float, list[RealIdentity]]] = {}
        self.identities: dict[str, RealIdentity] = {}
        self.details_lock = Lock()
        self.details_cache: dict[str, tuple[float, dict | None]] = {}

    def find(self, artist_id: str) -> RealIdentity | None:
        return self.identities.get(artist_id)

    def details(self, qids: list[str]) -> tuple[ProviderStatus, dict[str, dict | None]]:
        if not self.details_lock.acquire(timeout=0.25):
            return "busy", {}
        try:
            now = monotonic()
            missing = [
                qid
                for qid in dict.fromkeys(qids)
                if QID.fullmatch(qid) and self.details_cache.get(qid, (0, None))[0] <= now
            ]
            if missing:
                try:
                    response = httpx.get(
                        API,
                        timeout=3,
                        headers={"User-Agent": self.user_agent},
                        params={
                            "action": "wbgetentities",
                            "ids": "|".join(missing),
                            "props": "labels|descriptions|claims|sitelinks",
                            "languages": "en|ro",
                            "sitefilter": "enwiki",
                            "format": "json",
                            "maxlag": 5,
                        },
                    )
                    if response.status_code in {429, 503}:
                        return "rate_limited", {}
                    response.raise_for_status()
                    body = response.json()
                    entities = body.get("entities") if isinstance(body, dict) else None
                    if not isinstance(entities, dict):
                        return "unavailable", {}
                except (httpx.HTTPError, ValueError):
                    return "unavailable", {}
                for qid in missing:
                    item = entities.get(qid)
                    self.details_cache[qid] = (
                        now + 3600,
                        item if isinstance(item, dict) and "missing" not in item else None,
                    )
                while len(self.details_cache) > 512:
                    self.details_cache.pop(next(iter(self.details_cache)))
            return "available", {
                qid: self.details_cache[qid][1] for qid in qids if qid in self.details_cache
            }
        finally:
            self.details_lock.release()

    def search(self, query: str, limit: int) -> tuple[ProviderStatus, list[RealIdentity]]:
        # Refuse concurrent outbound requests rather than build an unbounded queue.
        if not self.lock.acquire(blocking=False):
            return "busy", []
        try:
            now = monotonic()
            cached = self.cache.get(query.casefold())
            if cached and cached[0] > now:
                return "available", cached[1][:limit]
            if now < self.next_request:
                return "rate_limited", []
            self.next_request = now + 1
            try:
                response = httpx.get(
                    API,
                    timeout=5,
                    follow_redirects=False,
                    headers={"User-Agent": self.user_agent},
                    params={
                        "action": "wbsearchentities",
                        "search": query,
                        "language": "en",
                        "uselang": "en",
                        "limit": 20,
                        "type": "item",
                        "format": "json",
                        "maxlag": 5,
                    },
                )
                if response.status_code in {429, 503}:
                    value = response.headers.get("retry-after", "5")
                    self.next_request = monotonic() + (
                        max(1, int(value))
                        if value.isascii() and value.isdigit() and len(value) <= 8
                        else 60
                    )
                    return "rate_limited", []
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                return "unavailable", []
            if not isinstance(payload, dict) or not isinstance(payload.get("search"), list):
                if (
                    isinstance(payload, dict)
                    and isinstance(payload.get("error"), dict)
                    and payload["error"].get("code") in {"maxlag", "ratelimited"}
                ):
                    self.next_request = monotonic() + 60
                    return "rate_limited", []
                return "unavailable", []
            candidates: dict[str, RealIdentity] = {}
            for entry in payload["search"]:
                if not isinstance(entry, dict):
                    continue
                qid, name, description = (
                    entry.get("id"),
                    entry.get("label"),
                    entry.get("description", ""),
                )
                if not (
                    isinstance(qid, str)
                    and QID.fullmatch(qid)
                    and isinstance(name, str)
                    and name.strip()
                    and isinstance(description, str)
                    and MUSIC_DESCRIPTION.search(description)
                    and not NON_ARTIST_DESCRIPTION.search(description)
                ):
                    continue
                artist_id = wikidata_artist_id(qid)
                candidates[artist_id] = RealIdentity(
                    artist_id=artist_id,
                    name=name,
                    provider_ids={"wikidata": qid},
                    aliases=[
                        alias for alias in (entry.get("aliases") or []) if isinstance(alias, str)
                    ],
                    genre=None,
                    country=None,
                    identity_source="wikidata",
                    match_status="candidate",
                    disambiguation=description or None,
                )
            result = list(candidates.values())
            for artist_id, identity in candidates.items():
                self.identities[artist_id] = identity
            while len(self.identities) > 512:
                self.identities.pop(next(iter(self.identities)))
            if len(self.cache) >= 128:
                self.cache.pop(next(iter(self.cache)))
            self.cache[query.casefold()] = (now + 600, result)
            return "available", result[:limit]
        finally:
            self.lock.release()
