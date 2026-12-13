"""vybe-eligibility-1 and vybe-local-niche-1 on fictional artists, labels and followers."""

from datetime import UTC, date, datetime
from math import log1p
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.intelligence.real import create_real_router
from app.data.listenbrainz import ListenBrainz
from app.data.musicbrainz import USER_AGENT, as_identity
from app.data.niche_catalog import NicheCatalog
from app.data.niche_sources import visibility
from app.data.niche_status import (
    WIKIDATA_GENRES,
    classify,
    drop_wikidata_genres,
    local_niche,
    percentile,
    pick_artist,
    reference_for,
    signed_label,
    streaming_profile,
    third_party_label,
)
from app.data.wikidata import WikidataSearch
from app.intelligence.public_interest import PublicInterestService
from app.intelligence.real import RealCatalog
from app.schemas.niche import LocalReference, NicheArtist, StreamingProfile, VerifiedRelease

NOW = datetime(2026, 12, 12, tzinfo=UTC)
NAMES = ["Mira Solen"]
FIXTURE_IDS = iter(f"00000000-0000-4000-8000-{index:012d}" for index in range(1, 100))


def reference(country: str, p10: int, p25: int, median: int) -> LocalReference:
    return LocalReference(
        country=country,
        chart="Fixture chart",
        playlist_id=1,
        artists=50,
        followers_p10=p10,
        followers_p25=p25,
        followers_median=median,
        measured_at=NOW,
    )


REFERENCES = {"AA": reference("AA", 100, 1000, 9000), "BB": reference("BB", 300, 3000, 7000)}


def artist(
    name: str = "Mira Solen",
    *,
    country: str = "AA",
    artist_type: str = "Person",
    followers: int | None = 50,
    labels: tuple[str, ...] | None = None,
    first_release: date | None = date(2022, 3, 1),
    found: bool = True,
) -> NicheArtist:
    identity = as_identity(
        {"id": next(FIXTURE_IDS), "name": name, "country": country, "type": artist_type}
    )
    profile = (
        StreamingProfile(
            provider_id=7,
            match="exact_name",
            exact_matches=1,
            followers=followers,
            first_release=first_release,
            latest_release=date(2026, 10, 1),
            # Self-released under the artist's own name unless a label is given.
            labels=list(labels or (name,)),
            genres=["Pop"],
            measured_at=NOW,
        )
        if found
        else StreamingProfile(match="not_found", measured_at=NOW)
    )
    return NicheArtist(
        artist=identity,
        region="Fixture region",
        releases=[
            VerifiedRelease(
                mbid="11111111-1111-4111-8111-111111111111",
                title="Fixture EP",
                date="2026-10-01",
                music_verified=True,
                source="fixture",
            )
        ],
        visibility=visibility({"total_user_count": 3}, NOW),
        platforms={"spotify": None},
        platform_coverage="partial",
        updated_at=NOW,
        genres=["indie pop"],
        acquisition_source="fixture",
        streaming=profile,
    )


def test_percentile_interpolates_and_countries_without_a_chart_use_the_median_reference() -> None:
    assert percentile([1, 2, 3, 4], 25) == 1.75
    assert percentile([5], 25) == 5
    with pytest.raises(ValueError):
        percentile([], 50)
    assert reference_for("AA", REFERENCES) is REFERENCES["AA"]
    fallback = reference_for("CC", REFERENCES)
    # Each statistic is the median of that statistic over the countries, not of another one.
    assert fallback.fallback and fallback.country is None
    assert (fallback.followers_p10, fallback.followers_p25, fallback.followers_median) == (
        200,
        2000,
        8000,
    )
    assert reference_for("AA", {}) is None


def test_local_niche_is_a_log_scale_that_reaches_zero_at_the_country_reference() -> None:
    assert local_niche(0, 1000) == 100
    assert local_niche(1000, 1000) == 0
    assert local_niche(5000, 1000) == 0
    assert local_niche(31, 1000) == round(100 * (1 - log1p(31) / log1p(1000)), 1)
    assert local_niche(10, 1000) > local_niche(100, 1000) > 0


def test_labels_separate_signings_from_own_imprints_and_distribution_services() -> None:
    assert third_party_label("Northwind Records", NAMES)
    for own in ("Mira Solen Music", "MIRA SOLEN", "1234567 Records DK", "Independent"):
        assert not third_party_label(own, NAMES), own
    assert not third_party_label("Grandtone Digital Distribution", NAMES)
    # The first two words of a longer name and the initials of a three-word name are own imprints.
    assert not third_party_label("Glass Harbor Recordings", ["Glass Harbor Sound System"])
    assert not third_party_label("GHS Music", ["Glass Harbor Sound"])
    assert third_party_label("Harbor Records", ["Glass Harbor Sound"])
    signed = ["Northwind Records", "Northwind Records", "Mira Solen"]
    assert signed_label(signed, NAMES) == "Northwind Records"
    assert signed_label(["Northwind Records", "Mira Solen", "Mira Solen"], NAMES) is None
    # Only the newest three labelled releases count.
    assert signed_label(["Mira Solen", "Mira Solen", "Mira Solen", "Northwind"], NAMES) is None
    assert signed_label([], NAMES) is None


def test_streaming_profile_takes_the_most_followed_exact_name_match() -> None:
    results = [
        {"id": 1, "name": "Mira Solen", "nb_fan": 40},
        {"id": 2, "name": "MIRA SOLEN", "nb_fan": 900, "nb_album": 4},
        {"id": 3, "name": "Mira Solenoid", "nb_fan": 10**6},
    ]
    best, matches = pick_artist(results, NAMES)
    assert best["id"] == 2 and matches == 2
    albums = [
        {"id": 10, "release_date": "2021-05-01", "genre_id": 116},
        {"id": 11, "release_date": "2024-02-01", "genre_id": 132},
        {"id": 12, "release_date": "2025-08-09", "genre_id": 132},
        {"id": 13, "release_date": "0000-00-00", "genre_id": 152},
    ]
    profile = streaming_profile(NAMES, results, albums, ["Mira Solen"], NOW)
    assert profile.match == "exact_name" and profile.provider_id == 2
    assert (profile.followers, profile.releases) == (900, 4)
    assert (profile.first_release, profile.latest_release) == (date(2021, 5, 1), date(2025, 8, 9))
    assert profile.genres == ["Pop", "Rap/Hip Hop"]
    missing = streaming_profile(NAMES, results[2:], albums, [], NOW)
    assert missing.match == "not_found" and missing.followers is None


@pytest.mark.parametrize(
    ("row", "candidate", "status", "reasons"),
    [
        (artist(), {"life-span": {"begin": "1990"}}, "eligible", []),
        (artist(), None, "eligible", []),
        (artist(followers=5000), None, "excluded", ["known_locally"]),
        (artist(labels=("Northwind", "Northwind")), None, "excluded", ["signed"]),
        (artist(), {"life-span": {"ended": True}}, "excluded", ["deceased"]),
        (artist(first_release=date(2005, 1, 1)), None, "excluded", ["established"]),
        # A group's formation year counts even when its digital releases are recent.
        (
            artist(artist_type="Group"),
            {"life-span": {"begin": "2001"}},
            "excluded",
            ["established"],
        ),
        (
            artist(artist_type="Group"),
            {"life-span": {"begin": "2019", "ended": True}},
            "excluded",
            ["disbanded"],
        ),
        (artist(found=False), None, "unverified", ["no_streaming_profile"]),
        (
            artist(found=False),
            {"life-span": {"ended": True}},
            "excluded",
            ["deceased", "no_streaming_profile"],
        ),
        (artist(followers=None), None, "unverified", []),
    ],
)
def test_classification_excludes_deceased_signed_known_and_established_artists(
    row: NicheArtist, candidate: dict | None, status: str, reasons: list[str]
) -> None:
    local, eligibility = classify(row, candidate, REFERENCES, NOW)
    assert eligibility.status == status
    assert eligibility.reasons == reasons
    assert eligibility.methodology == "vybe-eligibility-1"
    if "signed" in reasons:
        assert eligibility.signed_label == "Northwind"
    if row.streaming.followers is not None and row.streaming.match == "exact_name":
        assert local.reference_followers == 1000 and not local.reference_fallback
        assert local.known == ("known_locally" in reasons)
    else:
        assert local is None


def test_an_artist_without_a_country_chart_is_compared_with_the_median_reference() -> None:
    local, eligibility = classify(artist(country="CC", followers=1500), None, REFERENCES, NOW)
    assert local.reference_fallback and local.reference_followers == 2000
    assert local.niche_score == local_niche(1500, 2000) and eligibility.status == "eligible"


def test_genres_supplied_only_by_wikidata_are_removed() -> None:
    row = artist()
    row.genres = ["folk", "jazz"]
    row.artist.genre = "folk"
    row.genre_sources = {"folk": [WIKIDATA_GENRES, "Fixture tags"], "jazz": [WIKIDATA_GENRES]}
    assert drop_wikidata_genres(row)
    assert row.genres == ["folk"] and row.genre_sources == {"folk": ["Fixture tags"]}
    assert not drop_wikidata_genres(row)


def test_catalog_serves_eligible_artists_by_default_ordered_by_local_niche(tmp_path: Path) -> None:
    store = NicheCatalog(tmp_path / "catalog.sqlite3")
    store.initialize()
    rows = {
        "Quiet Fixture": artist("Quiet Fixture", followers=5),
        "Louder Fixture": artist("Louder Fixture", followers=400),
        "Signed Fixture": artist("Signed Fixture", labels=("Northwind", "Northwind")),
    }
    for row in rows.values():
        row.local_visibility, row.eligibility = classify(row, None, REFERENCES, NOW)
        store.save(row)
    store.save_reference(REFERENCES["AA"])
    assert store.references()["AA"] == REFERENCES["AA"]
    app = FastAPI()
    app.include_router(
        create_real_router(
            RealCatalog(None, WikidataSearch(USER_AGENT), niche=store),
            PublicInterestService(None, niche=store),
            ListenBrainz(USER_AGENT),
        )
    )
    with TestClient(app) as client:
        page = client.get("/real/niche/artists").json()
        assert [item["artist"]["name"] for item in page["items"]] == [
            "Quiet Fixture",
            "Louder Fixture",
        ]
        assert page["catalog_total"] == 2
        first = page["items"][0]
        assert first["eligibility"]["status"] == "eligible"
        assert first["local_visibility"]["niche_score"] == local_niche(5, 1000)
        everyone = client.get("/real/niche/artists?eligibility=all").json()
        assert everyone["total"] == 3
        summary = client.get("/real/niche/catalog-summary").json()["items"]
        assert {row["name"] for row in summary} == {"Quiet Fixture", "Louder Fixture"}
        quiet = next(row for row in summary if row["name"] == "Quiet Fixture")
        assert (quiet["followers"], quiet["eligibility"]) == (5, "eligible")
        assert quiet["streamingGenres"] == ["Pop"] and quiet["latestRelease"] == "2026-10-01"
        assert len(client.get("/real/niche/catalog-summary?eligibility=all").json()["items"]) == 3
        signed = rows["Signed Fixture"].artist.artist_id
        record = client.get(f"/real/niche/artists/{signed}").json()
        assert record["eligibility"]["reasons"] == ["signed"]
        assert client.get("/real/niche/artists?eligibility=unknown").status_code == 422
