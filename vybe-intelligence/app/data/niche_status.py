"""Which underground catalog artists VYBE evaluates (vybe-eligibility-1) and how niche they are.

An artist is eligible when MusicBrainz does not record them as deceased or disbanded, their
streaming profile shows no third-party label on most recent releases, they have fewer followers
than the reference for their own country, and their first release is less than 15 years old.
The local niche score (vybe-local-niche-1) compares the artist's followers with that country
reference on a log scale.
"""

import re
from datetime import date, datetime
from math import log1p

from app.data.deezer import GENRES, name_key
from app.schemas.niche import (
    Eligibility,
    LocalReference,
    LocalVisibility,
    NicheArtist,
    StreamingProfile,
)

ELIGIBILITY_VERSION = "vybe-eligibility-1"
LOCAL_NICHE_VERSION = "vybe-local-niche-1"
ESTABLISHED_YEARS = 15
REFERENCE_PERCENTILE = 25
LABEL_WINDOW = 3
GENRE_WINDOW = 10
GROUP_TYPES = frozenset({"Group", "Orchestra", "Choir"})
WIKIDATA_GENRES = "Wikidata genre statements (P136)"
# Labels that do not indicate a signing: self-release markers and the label names that self-service
# distributors print on their clients' releases. Short markers must match the whole label.
SELF_RELEASE_EXACT = frozenset(
    {
        "independent",
        "independant",
        "indie",
        "nolabel",
        "unsigned",
        "selfreleased",
        "selfrelease",
        "none",
        "unknown",
        "amuse",
        "awal",
        "bandcamp",
        "soundcloud",
        "ditto",
        "symphonic",
        "landr",
    }
)
SELF_RELEASE_PARTS = (
    "recordsdk",
    "distrokid",
    "cdbaby",
    "tunecore",
    "dittomusic",
    "routenote",
    "unitedmasters",
    "selfreleased",
    "notonlabel",
    "onerpm",
    "spinnup",
    "freshtunes",
    "imusician",
    "recordjet",
    "zimbalam",
    "emubands",
    "soundrop",
    "repostnetwork",
    "indiefy",
    "toolost",
    "vydia",
    "recordunion",
    # Distribution services, including the distribution arms of labels, are not a signing.
    "distribution",
)


def percentile(values: list[int], q: float) -> float:
    """Linear interpolation between the closest ranks, as numpy's default method."""
    ordered = sorted(values)
    if not ordered:
        raise ValueError("percentile of an empty list")
    position = (len(ordered) - 1) * q / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def release_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def pick_artist(results: list[dict], names: list[str]) -> tuple[dict | None, int]:
    """The exact-name search result with the most followers, and how many results matched exactly.

    Taking the most-followed homonym errs towards treating an artist as known, never as unknown.
    """
    keys = {name_key(name) for name in names if name_key(name)}
    exact = [
        item
        for item in results
        if isinstance(item.get("name"), str)
        and name_key(item["name"]) in keys
        and isinstance(item.get("id"), int)
    ]
    best = max(exact, key=lambda item: item.get("nb_fan") or 0, default=None)
    return best, len(exact)


def recent_albums(albums: list[dict]) -> list[dict]:
    """Albums with a valid release date, newest first."""
    dated = [(release_date(album.get("release_date")), album) for album in albums]
    dated = [(day, album) for day, album in dated if day and day.year > 1900]
    dated.sort(key=lambda pair: (pair[0], pair[1].get("id") or 0), reverse=True)
    return [album for _, album in dated]


def album_genres(albums: list[dict]) -> list[str]:
    """English Deezer genre names of the newest albums, most frequent first."""
    counts: dict[str, int] = {}
    for album in recent_albums(albums)[:GENRE_WINDOW]:
        name = GENRES.get(album.get("genre_id"))
        if name:
            counts[name] = counts.get(name, 0) + 1
    return sorted(counts, key=lambda name: (-counts[name], name))


def streaming_profile(
    names: list[str],
    results: list[dict],
    albums: list[dict],
    labels: list[str],
    now: datetime,
) -> StreamingProfile:
    best, matches = pick_artist(results, names)
    if best is None:
        return StreamingProfile(match="not_found", exact_matches=0, measured_at=now)
    dated = recent_albums(albums)
    followers = best.get("nb_fan")
    releases = best.get("nb_album")
    return StreamingProfile(
        provider_id=best["id"],
        match="exact_name",
        exact_matches=matches,
        followers=followers if isinstance(followers, int) and followers >= 0 else None,
        releases=releases if isinstance(releases, int) and releases >= 0 else None,
        first_release=release_date(dated[-1].get("release_date")) if dated else None,
        latest_release=release_date(dated[0].get("release_date")) if dated else None,
        labels=labels,
        genres=album_genres(albums),
        measured_at=now,
    )


def words(value: str) -> list[str]:
    """Name keys of the words of a name: "Vița de Vie" -> ["vita", "de", "vie"]."""
    return [key for word in re.split(r"[\s\-\u2010_/&.,+]+", value) if (key := name_key(word))]


def own_imprint(label: str, names: list[str]) -> bool:
    """A label named after the artist: the full name, its first two words, or its initials."""
    key = name_key(label)
    first = words(label)[:1]
    for name in names:
        parts = words(name)
        if len(full := "".join(parts)) >= 3 and full in key:
            return True
        if len(parts) >= 2 and len(prefix := parts[0] + parts[1]) >= 6 and prefix in key:
            return True
        if len(parts) >= 3 and first == ["".join(part[0] for part in parts)]:
            return True
    return False


def third_party_label(label: str, names: list[str]) -> bool:
    """True when a release label is neither the artist's own imprint nor a self-release marker."""
    key = name_key(label)
    if not key or key in SELF_RELEASE_EXACT or any(part in key for part in SELF_RELEASE_PARTS):
        return False
    return not own_imprint(label, names)


def signed_label(labels: list[str], names: list[str]) -> str | None:
    """The newest third-party label when most of the newest labelled releases carry one."""
    window = labels[:LABEL_WINDOW]
    third_party = [label for label in window if third_party_label(label, names)]
    return third_party[0] if window and 2 * len(third_party) > len(window) else None


def local_niche(followers: int, reference: int) -> float:
    """100 without followers, 0 at or above the country reference, on a log scale between."""
    if followers >= reference:
        return 0.0
    if reference <= 0:
        return 100.0
    return round(max(0.0, min(100.0, 100 * (1 - log1p(followers) / log1p(reference)))), 1)


def reference_for(
    country: str | None, references: dict[str, LocalReference]
) -> LocalReference | None:
    """The artist's country reference or, without one, the median of all country references."""
    if country and country in references:
        return references[country]
    countries = [item for item in references.values() if item.country]
    if not countries:
        return None
    return LocalReference(
        country=None,
        chart=None,
        playlist_id=None,
        artists=len(countries),
        followers_p10=round(percentile([item.followers_p10 for item in countries], 50)),
        followers_p25=round(percentile([item.followers_p25 for item in countries], 50)),
        followers_median=round(percentile([item.followers_median for item in countries], 50)),
        measured_at=max(item.measured_at for item in countries),
        fallback=True,
    )


def life_state(candidate: dict | None, artist_type: str | None) -> str:
    span = (candidate or {}).get("life-span") or {}
    group = artist_type in GROUP_TYPES
    if span.get("ended"):
        return "disbanded" if group else "deceased"
    if not span:
        return "unknown"
    return "active" if group else "alive"


def formation_year(candidate: dict | None, artist_type: str | None) -> int | None:
    """MusicBrainz begin year for groups. A person's begin date is a birth, not a career start."""
    if artist_type not in GROUP_TYPES:
        return None
    begin = ((candidate or {}).get("life-span") or {}).get("begin")
    return int(begin[:4]) if isinstance(begin, str) and begin[:4].isdigit() else None


def classify(
    row: NicheArtist,
    candidate: dict | None,
    references: dict[str, LocalReference],
    now: datetime,
) -> tuple[LocalVisibility | None, Eligibility]:
    names = [row.artist.name, *row.artist.aliases]
    life = life_state(candidate, row.artist.artist_type)
    profile = row.streaming
    found = profile is not None and profile.match == "exact_name"
    years = [
        year
        for year in (
            profile.first_release.year if found and profile.first_release else None,
            formation_year(candidate, row.artist.artist_type),
        )
        if year
    ]
    first_year = min(years) if years else None
    reasons = []
    if life in {"deceased", "disbanded"}:
        reasons.append(life)
    if not found:
        reasons.append("no_streaming_profile")
    label = signed_label(profile.labels, names) if found else None
    if label:
        reasons.append("signed")
    visibility = None
    reference = reference_for(row.artist.country, references)
    if found and profile.followers is not None and reference:
        visibility = LocalVisibility(
            reference_followers=reference.followers_p25,
            reference_chart=reference.chart,
            reference_fallback=reference.fallback,
            followers=profile.followers,
            niche_score=local_niche(profile.followers, reference.followers_p25),
            known=profile.followers >= reference.followers_p25,
        )
        if visibility.known:
            reasons.append("known_locally")
    if first_year and now.year - first_year >= ESTABLISHED_YEARS:
        reasons.append("established")
    hard = [reason for reason in reasons if reason != "no_streaming_profile"]
    status = "excluded" if hard else "unverified" if reasons else "eligible"
    if status == "eligible" and visibility is None:
        status = "unverified"
    return visibility, Eligibility(
        status=status,
        reasons=reasons,
        life=life,
        signed_label=label,
        first_release_year=first_year,
        assessed_at=now,
    )


def drop_wikidata_genres(row: NicheArtist) -> bool:
    """Remove genre evidence that only Wikidata supplied. Genres VYBE cannot attribute stay."""
    changed = False
    for genre in list(row.genres):
        sources = row.genre_sources.get(genre)
        if sources is None or WIKIDATA_GENRES not in sources:
            continue
        sources.remove(WIKIDATA_GENRES)
        changed = True
        if not sources:
            del row.genre_sources[genre]
            row.genres.remove(genre)
    if changed:
        row.artist.genre = row.genres[0] if row.genres else None
    return changed
