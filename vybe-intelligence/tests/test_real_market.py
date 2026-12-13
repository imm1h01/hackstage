from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.intelligence.real_market import create_real_market_router
from app.data.niche_catalog import NicheCatalog
from app.data.popular_charts import PopularCharts
from app.intelligence.real_market import RealMarket
from app.schemas.niche import CommunityVisibility, NicheArtist, VerifiedRelease
from app.schemas.real import RealIdentity


def fixture_artist(identifier: int, name: str, genres: list[str], country: str) -> NicheArtist:
    key = UUID(int=identifier)
    return NicheArtist(
        artist=RealIdentity(
            artist_id=f"vybe-real-mb-{key.hex}",
            name=name,
            provider_ids={"musicbrainz": str(key)},
            aliases=[],
            genre=None,
            country=country,
            identity_source="musicbrainz",
            match_status="verified_identity",
        ),
        region="Europe" if country == "RO" else "North America",
        genres=genres,
        releases=[
            VerifiedRelease(
                mbid=str(UUID(int=identifier + 100)),
                title="A verified record",
                music_verified=True,
                source="MusicBrainz",
            )
        ],
        platforms={},
        platform_coverage="partial",
        visibility=CommunityVisibility(unique_listeners=15, tier="ultra_niche"),
        acquisition_source="MusicBrainz",
        updated_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


def test_market_benchmarks_counts_geo_fallback_and_all_niche_rows(tmp_path: Path) -> None:
    # One Romanian and four German reference artists meet the European threshold.
    input_rows = [
        ("Sampler One", "Romania", 50, ["hip-hop", "house"]),
        ("Sampler Two", "Germany", 40, ["hip hop"]),
        ("Sampler Three", "Germany", 30, ["house"]),
        ("Sampler Four", "Germany", 20, ["rock"]),
        ("Sampler Five", "Germany", 10, ["pop"]),
        ("Another Market", "United States", 5, ["pop"]),
        ("Spoken programme", "Romania", 3, ["audio drama"]),
    ]
    artists = [
        {"artist_mbid": str(UUID(int=index)), "artist_name": name, "listen_count": listens}
        for index, (name, _, listens, _) in enumerate(input_rows, start=1)
    ]
    metadata = [
        {
            "artist_mbid": str(UUID(int=index)),
            "area": area,
            "tag": {
                "artist": [
                    {"genre_mbid": str(UUID(int=100)), "count": 1, "tag": tag} for tag in tags
                ]
            },
        }
        for index, (_, area, _, tags) in enumerate(input_rows, start=1)
    ]
    calls = []

    def request(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.path)
        if "metadata" in req.url.path:
            return httpx.Response(200, json=metadata)
        return httpx.Response(
            200,
            json={
                "payload": {
                    "last_updated": 1796500000,
                    "from_ts": 1793491200,
                    "to_ts": 1796083200,
                    "artists": artists,
                }
            },
        )

    store = NicheCatalog(tmp_path / "catalog.sqlite3")
    store.initialize()
    fit = fixture_artist(20, "Niche match", ["hip hop", "house"], "RO")
    store.save(fit)
    store.save(fixture_artist(21, "Missing tags", [], "RO"))
    store.save(fixture_artist(22, "No overlap", ["blues"], "RO"))
    store.save(fixture_artist(23, "North American", ["pop"], "US"))
    app = FastAPI()
    app.include_router(
        create_real_market_router(
            RealMarket(PopularCharts("test-vybe", transport=httpx.MockTransport(request)), store)
        )
    )
    client = TestClient(app)
    trends = client.get("/market/trends?country=ro").json()
    assert trends["status"] == "available"
    assert trends["market"] == "RO"
    assert trends["benchmark_scope"] == "region"
    assert trends["benchmark_region"] == "Europe"
    assert trends["listening_scope"] == "global_listenbrainz_community"
    assert trends["benchmark_size"] == 5
    assert trends["tagged_listen_count"] == 150
    assert trends["genres"][0] == {"name": "hip-hop", "artist_count": 2, "listen_count": 90}
    assert trends["period_start"] == "2026-11-01T00:00:00Z"

    response = client.get("/market/opportunities?country=RO&artist_country=RO&limit=1").json()
    assert (response["total"], response["evaluated_count"], response["matched_count"]) == (3, 2, 1)
    assert response["next_offset"] == 1
    item = response["items"][0]
    assert item["matching_artist_count"] == 3
    assert item["matching_listen_count"] == 120
    assert item["score"] == 80
    assert item["visibility"]["unique_listeners"] == 15
    detail = client.get(f"/market/niche/{fit.artist.artist_id}?country=RO").json()
    assert detail["item"] == item
    second_page = client.get("/market/opportunities?country=RO&artist_country=RO&offset=1").json()
    assert [row["score"] for row in second_page["items"]] == [0, None]
    assert "/1/metadata/artist/" in calls
    assert len(calls) == 2  # A single upstream snapshot is shared across endpoints.
    assert client.get("/market/trends?country=Romania").status_code == 422


def test_market_chart_unavailable_keeps_verified_candidates_without_scores(tmp_path: Path) -> None:
    store = NicheCatalog(tmp_path / "catalog.sqlite3")
    store.initialize()
    store.save(fixture_artist(20, "Niche match", ["hip hop"], "RO"))
    chart = PopularCharts(
        "test-vybe", transport=httpx.MockTransport(lambda req: httpx.Response(503, request=req))
    )
    result = RealMarket(chart, store).opportunities(
        country="RO", region=None, artist_country=None, artist_region=None, limit=10, offset=0
    )
    assert result.status == "unavailable"
    assert result.total == 1
    assert result.evaluated_count == 0
    assert result.items[0].reason == "listening_chart_unavailable"
    assert result.items[0].score is None
