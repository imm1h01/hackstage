from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

import httpx
import pytest

from app.data.musicbrainz import as_identity
from app.data.niche_catalog import NicheCatalog
from app.data.niche_sources import ListenBrainzBatch, visibility, wikidata_genre_ids
from app.schemas.niche import NicheArtist, VerifiedRelease
from scripts import enrich_niche_genres

ARTIST = "aeeeaab0-7262-4eef-aa80-198c98b2ba95"
OTHER = "b115f23e-c1f3-4cbe-95b5-615276ade5f9"
GENRE = "cc38aba3-48ed-439a-83b9-f81a34a66598"
RELEASE = "52c42902-7c81-4e56-a14f-f10de5b5017e"
NOW = datetime(2026, 12, 12, tzinfo=UTC)


def claim(value: object, rank: str = "normal") -> dict:
    return {"rank": rank, "mainsnak": {"datavalue": {"value": value}}}


def test_wikidata_rejects_conflicting_identity_and_deprecated_genre() -> None:
    genres = [
        claim({"id": "Q1"}, "deprecated"),
        claim({"id": "Q2"}),
        claim({"id": "Q3"}, "preferred"),
    ]
    assert wikidata_genre_ids({"claims": {"P136": genres, "P434": [claim(OTHER)]}}, ARTIST) == []
    assert wikidata_genre_ids({"claims": {"P136": genres, "P434": [claim(ARTIST)]}}, ARTIST) == [
        "Q3"
    ]


def test_verified_catalog_backfill_keeps_provider_evidence_and_resumes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = NicheCatalog(tmp_path / "catalog.sqlite3")
    store.initialize()
    artist = as_identity({"id": ARTIST, "name": "Fixture", "country": "RO"})
    assert artist is not None
    artist.provider_ids["wikidata"] = "Q10"
    original = NicheArtist(
        artist=artist,
        region="Europe",
        genres=["Ambient"],
        releases=[
            VerifiedRelease(
                mbid=RELEASE, title="Fixture", music_verified=True, source="MusicBrainz"
            )
        ],
        platforms={},
        platform_coverage="partial",
        visibility=visibility({"total_user_count": 8}, NOW),
        updated_at=NOW,
        acquisition_source="fixture",
    )
    store.save(original)
    outbound = []

    def respond(request: httpx.Request) -> httpx.Response:
        outbound.append(request.url)
        assert request.url.params["inc"] == "artist tag"
        return httpx.Response(
            200,
            json=[
                {
                    "artist_mbid": ARTIST,
                    "tag": {
                        "artist": [
                            {"tag": "ambient", "genre_mbid": GENRE, "count": 8},
                            {"tag": "breakbeat", "genre_mbid": GENRE, "count": 7},
                            {"tag": "not a genre", "genre_mbid": None, "count": 99},
                            {
                                "tag": "wrong artist",
                                "artist_mbid": OTHER,
                                "genre_mbid": GENRE,
                                "count": 99,
                            },
                        ]
                    },
                }
            ],
        )

    class Wiki:
        def details(self, identifiers: list[str]) -> tuple:
            outbound.append(identifiers)
            if identifiers == ["Q10"]:
                return "available", {"Q10": {"claims": {"P136": [claim({"id": "Q3"})]}}}
            return "available", {"Q3": {"labels": {"en": {"value": "Electronic music"}}}}

    monkeypatch.setattr(enrich_niche_genres, "sleep", lambda _: None)
    with httpx.Client(transport=httpx.MockTransport(respond)) as http:
        for _ in range(2):
            assert (
                enrich_niche_genres.backfill_genres(
                    store, monotonic() + 10, 10, listening=ListenBrainzBatch(http), wiki=Wiki()
                )
                == "batch_complete"
            )
    updated = store.find(artist.artist_id)
    assert updated is not None
    assert updated.genres == ["Ambient", "breakbeat", "Electronic music"]
    assert updated.genre_sources == {
        "Ambient": [enrich_niche_genres.LISTENBRAINZ_GENRES],
        "breakbeat": [enrich_niche_genres.LISTENBRAINZ_GENRES],
        "Electronic music": [enrich_niche_genres.WIKIDATA_GENRES],
    }
    assert updated.visibility == original.visibility
    assert updated.releases == original.releases
    assert len(outbound) == 3
