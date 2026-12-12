from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.intelligence.real import create_real_router
from app.data.artist_identity_cache import ArtistIdentityCache
from app.data.listenbrainz import ListenBrainz
from app.data.musicbrainz import MusicBrainz
from app.data.pageviews import LivePageviews
from app.data.wikidata import WikidataSearch
from app.intelligence.public_interest import PublicInterestService
from app.intelligence.real import RealCatalog

MUSICIAN = "a74b1b7f-71a5-4011-9441-d0b5e4122711"
HOMONYM = "b7ffd2af-418f-4be2-bdd1-22f8b48613da"
RECORDING = "13dd61c7-ce73-4e97-9f0c-9f0e53144411"
BASE = "/real/artists"


def build_client(roster: Path, cache: ArtistIdentityCache | None = None) -> TestClient:
    app = FastAPI()
    app.include_router(
        create_real_router(
            RealCatalog(
                None,
                WikidataSearch("test"),
                roster_path=roster,
                musicbrainz=MusicBrainz(),
                identity_cache=cache,
            ),
            PublicInterestService(None, LivePageviews("test")),
            ListenBrainz("test"),
        )
    )
    return TestClient(app)


def test_search_deduplicates_verified_links_and_reopens_identity_after_restart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    artist = {"name": "Șuie", "type": "Group", "country": "RO", "score": 100}
    calls = []

    def get(url: str, **kwargs: dict) -> httpx.Response:
        calls.append(url)
        params = kwargs.get("params", {})
        if "/ws/2/artist/" in url:
            if params.get("query"):
                assert "Șuie" in params["query"] and "alias:" in params["query"]
                payload = {
                    "count": 2,
                    "artists": [
                        {**artist, "id": MUSICIAN},
                        {**artist, "id": HOMONYM, "country": "GB"},
                    ],
                }
            else:
                identifier = url.rsplit("/", 1)[-1]
                payload = {
                    **artist,
                    "id": identifier,
                    "country": "GB" if identifier == HOMONYM else "RO",
                }
        elif params.get("action") == "wbsearchentities":
            payload = {"search": [{"id": "Q42", "label": "Șuie", "description": "Romanian band"}]}
        elif params.get("action") == "wbgetentities":
            payload = {
                "entities": {
                    "Q42": {
                        "labels": {"en": {"value": "Șuie"}},
                        "descriptions": {"en": {"value": "Romanian band"}},
                        "claims": {"P434": [{"mainsnak": {"datavalue": {"value": MUSICIAN}}}]},
                        "sitelinks": {"enwiki": {"title": "Șuie"}},
                    }
                }
            }
        elif "wikimedia.org" in url:
            today = datetime.now(UTC).date()
            payload = {
                "items": [
                    {
                        "timestamp": f"{today - timedelta(days=143 - index):%Y%m%d}00",
                        "views": 10 + index,
                    }
                    for index in range(143)
                ]
            }
        elif "/top-recordings-" in url:
            payload = [
                {"recording_name": "A track", "recording_mbid": RECORDING, "total_listen_count": 8}
            ]
        else:
            payload = []
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    def post(url: str, *, json: dict, **_: object) -> httpx.Response:
        (identifier,) = json["artist_mbids"]
        return httpx.Response(
            200,
            json=[{"artist_mbid": identifier, "total_listen_count": 0, "total_user_count": 0}],
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(httpx, "post", post)
    roster = tmp_path / "empty-roster.json"
    with build_client(roster) as client:
        first = client.get(f"{BASE}/search", params={"q": "Șuie", "limit": 1}).json()
        second = client.get(
            f"{BASE}/search",
            params={
                "q": "Șuie",
                "limit": 1,
                "offset": first["next_offset"],
            },
        ).json()
        identities = [page["items"][0]["artist"] for page in [first, second]]
        assert {artist["provider_ids"]["musicbrainz"] for artist in identities} == {
            MUSICIAN,
            HOMONYM,
        }
        assert not any("wikimedia.org" in url or "listenbrainz.org" in url for url in calls)
    with build_client(roster) as client:
        british_id = f"vybe-real-mb-{UUID(HOMONYM).hex}"
        profile = client.get(f"{BASE}/{british_id}").json()
        assert profile["artist"]["country"] == "GB"
        assert profile["capabilities"]["public_interest_views"]["status"] == "unavailable"
        stats = client.get(f"{BASE}/{british_id}/listening").json()
        assert stats["source"] == "ListenBrainz" and stats["total_listens"] == 0
        assert stats["retrieved_at"] and stats["top_tracks"][0]["name"] == "A track"
        assert client.get(f"{BASE}/{british_id}/public-interest").json()["items"] == []
        linked_path = f"{BASE}/vybe-real-wd-Q42"
        assert client.get(linked_path).json()["artist"]["country"] == "RO"
        assert (
            client.get(linked_path).json()["capabilities"]["public_interest_forecasting"]["status"]
            == "available"
        )
        assert client.get(f"{linked_path}/public-interest?limit=1").json()["total"] >= 143
        forecast = client.get(f"{linked_path}/public-interest/forecast?horizon_days=7").json()
        assert forecast["metric"] == "public_interest_views" and len(forecast["points"]) == 7


def test_search_returns_partial_results_during_musicbrainz_backoff(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def get(url: str, **_: object) -> httpx.Response:
        request = httpx.Request("GET", url)
        if "musicbrainz.org" in url:
            return httpx.Response(503, json={}, headers={"Retry-After": "30"}, request=request)
        return httpx.Response(
            200,
            json={
                "search": [
                    {"id": "Q42", "label": "Foobar", "description": "Romanian band"},
                ]
            },
            request=request,
        )

    monkeypatch.setattr(httpx, "get", get)
    with build_client(tmp_path / "empty-roster.json") as client:
        result = client.get(f"{BASE}/search?q=Foobar").json()
        assert result["providers"]["musicbrainz"] == "rate_limited"
        assert result["providers"]["wikidata"] == "available"
        assert result["items"][0]["artist"]["artist_id"] == "vybe-real-wd-Q42"


def test_discovered_musicbrainz_profile_survives_restart_during_outage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def get(url: str, **kwargs: dict) -> httpx.Response:
        request = httpx.Request("GET", url)
        if "musicbrainz.org" not in url:
            return httpx.Response(200, json={"search": []}, request=request)
        if "query" in kwargs["params"]:
            return httpx.Response(
                200,
                json={
                    "count": 1,
                    "artists": [
                        {"id": MUSICIAN, "name": "Foobar", "country": "RO"},
                    ],
                },
                request=request,
            )
        return httpx.Response(503, json={}, headers={"Retry-After": "30"}, request=request)

    monkeypatch.setattr(httpx, "get", get)
    roster = tmp_path / "empty-roster.json"
    cache_path = tmp_path / "discovery.sqlite3"
    with build_client(roster, ArtistIdentityCache(cache_path)) as client:
        result = client.get(f"{BASE}/search?q=Foobar").json()
        identity = result["items"][0]["artist"]
    with build_client(roster, ArtistIdentityCache(cache_path)) as client:
        profile = client.get(f"{BASE}/{identity['artist_id']}")
        assert profile.status_code == 200 and profile.json()["artist"] == identity
