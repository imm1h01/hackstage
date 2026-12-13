from datetime import UTC, date, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.intelligence.real import create_real_router
from app.data.listenbrainz import ListenBrainz
from app.data.musicbrainz import USER_AGENT, as_identity
from app.data.niche_catalog import NicheCatalog
from app.data.niche_sources import links, release_groups, verify_music, visibility
from app.data.wikidata import WikidataSearch
from app.intelligence.public_interest import PublicInterestService
from app.intelligence.real import RealCatalog
from app.schemas.niche import Eligibility, NicheArtist

NOW = datetime(2026, 12, 12, tzinfo=UTC)
MBID = "aeeeaab0-7262-4eef-aa80-198c98b2ba95"
OTHER = "b115f23e-c1f3-4cbe-95b5-615276ade5f9"
RELEASE = "52c42902-7c81-4e56-a14f-f10de5b5017e"


def test_source_checks_visibility_platforms_and_attributed_past_release() -> None:
    metadata = {
        "release_group": [
            {
                "mbid": RELEASE,
                "name": "Released EP",
                "date": "2023-08",
                "type": "EP",
                "artists": [{"artist_mbid": MBID}],
            },
            {
                "mbid": OTHER,
                "name": "Future album",
                "date": "2027",
                "type": "Album",
                "artists": [{"artist_mbid": MBID}],
            },
        ]
    }
    assert [row.mbid for row in release_groups(metadata, MBID, date(2026, 12, 12))] == [RELEASE]
    assert not release_groups(metadata, OTHER, date(2026, 12, 12))
    platform, *_ = links(
        [
            (
                "free streaming",
                "https://open.spotify.com/artist/Abcdef12345Abcdef12345?si=tracking",
            ),
            ("youtube", "https://www.youtube.com/watch?v=an-upload"),
            ("social network", "https://www.instagram.com/reel/123"),
            ("social network", "https://www.instagram.com.example.test/a"),
            ("official homepage", "javascript:alert(1)"),
        ],
        "MusicBrainz",
        NOW,
    )
    assert platform["spotify"].url == "https://open.spotify.com/artist/Abcdef12345Abcdef12345"
    assert platform["instagram"] is None and platform["youtube"] is None
    assert visibility(None, NOW).unique_listeners is None
    assert visibility({"total_user_count": 1}, NOW).tier == "ultra_niche"
    assert visibility({"total_user_count": 1001}, NOW) is None


def test_catalog_is_paginated_filtered_and_resolves_through_existing_profiles(
    tmp_path: Path,
) -> None:
    path = tmp_path / "catalog.sqlite3"
    store = NicheCatalog(path)
    store.initialize()
    for identifier, country, listeners in [(MBID, "RO", 5), (OTHER, "JP", 100)]:
        identity = as_identity(
            {
                "id": identifier,
                "name": "Șuie",
                "country": country,
                "type": "Group",
            }
        )
        release = release_groups(
            {
                "release_group": [
                    {
                        "mbid": RELEASE,
                        "name": "Released EP",
                        "date": "2023",
                        "type": "EP",
                        "artists": [{"artist_mbid": identifier}],
                    },
                ]
            },
            identifier,
            NOW.date(),
        )
        store.save(
            NicheArtist(
                artist=identity,
                region="Europe" if country == "RO" else "Asia",
                releases=[group.model_copy(update={"music_verified": True}) for group in release],
                visibility=visibility({"total_user_count": listeners}, NOW),
                platforms={"spotify": None},
                platform_coverage="partial",
                updated_at=NOW,
                genres=["metal"],
                acquisition_source="fixture",
                # Discover serves eligible artists only (vybe-eligibility-1).
                eligibility=Eligibility(status="eligible", life="alive", assessed_at=NOW),
            )
        )
    # Reopen through a fresh service instance to exercise real ID routing without upstream fetches.
    reopened = NicheCatalog(path)
    app = FastAPI()
    app.include_router(
        create_real_router(
            RealCatalog(None, WikidataSearch(USER_AGENT), niche=reopened),
            PublicInterestService(None, niche=reopened),
            ListenBrainz(USER_AGENT),
        )
    )
    with TestClient(app) as client:
        first = client.get("/real/niche/artists?q=suie&genre=metal&limit=1").json()
        second = client.get(
            f"/real/niche/artists?q=suie&limit=1&offset={first['next_offset']}"
        ).json()
        assert first["total"] == 2 and second["items"][0]["artist"]["country"] == "JP"
        item = first["items"][0]["artist"]
        assert item["country"] == "RO"
        assert client.get("/real/niche/artists?country=RO").json()["total"] == 1
        assert client.get("/real/niche/artists?history=true").json()["total"] == 0
        assert client.get("/real/niche/artists?breakout=true").json()["total"] == 0
        # Repeated genres match artists listing any of them; an unknown genre alone matches none.
        assert client.get("/real/niche/artists?genre=jazz").json()["total"] == 0
        assert client.get("/real/niche/artists?genre=jazz&genre=metal").json()["total"] == 2
        assert client.get("/real/niche/artists?genre=").json()["total"] == 2
        assert client.get("/real/niche/artists?" + "&".join(["genre=x"] * 201)).status_code == 422
        summary = client.get("/real/niche/catalog-summary").json()["items"]
        assert {row["genre"] for row in summary} == {"metal"}
        assert all(row["genres"] == ["metal"] for row in summary)
        schema = client.get("/openapi.json").json()["paths"]
        market_routes = ("trends", "opportunities", "niche/{artist_id}")
        assert all(schema[f"/real/market/{path}"]["get"]["deprecated"] for path in market_routes)
        assert "deprecated" not in schema["/real/niche/artists"]["get"]
        profile = client.get(f"/real/artists/{item['artist_id']}")
        assert profile.status_code == 200 and profile.json()["artist"] == item


def test_release_review_excludes_spoken_word_and_preserves_a_musical_credit() -> None:
    class Source:
        def musical_release_groups(self, identifiers: list[str]) -> tuple:
            assert identifiers == [RELEASE, OTHER]
            return "available", {
                "release-groups": [
                    {
                        "id": RELEASE,
                        "primary-type": "Album",
                        "secondary-types": ["Audiobook"],
                        "releases": [{"id": RELEASE, "status": "Official"}],
                        "artist-credit": [{"artist": {"id": MBID}}],
                    },
                    {
                        "id": OTHER,
                        "primary-type": "EP",
                        "secondary-types": ["Live"],
                        "releases": [{"id": RELEASE, "status": "Official"}],
                        "artist-credit": [{"artist": {"id": MBID}}],
                    },
                ]
            }

    identity = as_identity({"id": MBID, "name": "Artist", "country": "RO", "type": "Person"})
    releases = release_groups(
        {
            "release_group": [
                {
                    "mbid": RELEASE,
                    "name": "Narration",
                    "date": "2025",
                    "type": "Album",
                    "artists": [{"artist_mbid": MBID}],
                },
                {
                    "mbid": OTHER,
                    "name": "Music",
                    "date": "2024",
                    "type": "EP",
                    "artists": [{"artist_mbid": MBID}],
                },
            ]
        },
        MBID,
        NOW.date(),
    )
    row = NicheArtist(
        artist=identity,
        region="Europe",
        releases=releases,
        platform_coverage="partial",
        platforms={},
        visibility=visibility(None, NOW),
        updated_at=NOW,
        acquisition_source="fixture",
    )
    (confirmed,) = verify_music(Source(), [row])
    assert [item.mbid for item in confirmed.releases] == [OTHER]
    assert confirmed.releases[0].music_verified
