"""Classify the underground catalog: alive, unsigned, not known in their country, not established.

Stages, each resumable and skipping data younger than --max-age-days:
  references  follower percentiles of the artists in each catalog country's Deezer Charts playlist
  profiles    each artist's Deezer profile: followers, release dates, labels and genres
  classify    offline: hide artists MusicBrainz records as deceased or disbanded, drop genre
              evidence that only Wikidata supplied, then store the local niche score and eligibility

Run from vybe-intelligence/:
    python -m scripts.enrich_niche_status
    python -m scripts.enrich_niche_status --stage classify
"""

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from time import monotonic

from app.data.deezer import Deezer
from app.data.niche_catalog import DEFAULT_PATH, NicheCatalog
from app.data.niche_sources import ProviderFailure, utc_now
from app.data.niche_status import (
    ELIGIBILITY_VERSION,
    LABEL_WINDOW,
    LOCAL_NICHE_VERSION,
    REFERENCE_PERCENTILE,
    classify,
    drop_wikidata_genres,
    percentile,
    pick_artist,
    recent_albums,
    reference_for,
    streaming_profile,
)
from app.schemas.niche import LocalReference
from scripts.build_niche_artist_catalog import retire_inactive

PROFILE_KEY = "status-deezer-v1:"
SUMMARY_PATH = Path("data/niche/status-summary.json")
MINIMUM_REFERENCE_ARTISTS = 10
FAILURE_LIMIT = 5


def fresh_checkpoints(store: NicheCatalog, key: str, since: datetime) -> set[str]:
    with store.connect() as db:
        rows = db.execute(
            "SELECT name FROM checkpoint WHERE name GLOB ? AND value >= ?",
            (key + "*", since.isoformat()),
        ).fetchall()
    return {row[0].removeprefix(key) for row in rows}


def mark(store: NicheCatalog, key: str, now: datetime) -> None:
    with store.connect(write=True) as db:
        db.execute("INSERT OR REPLACE INTO checkpoint VALUES (?,?)", (key, now.isoformat()))


def refresh_references(
    store: NicheCatalog, deezer: Deezer, deadline: float, max_age: timedelta
) -> dict:
    countries = {row.artist.country for row in store.records() if row.artist.country}
    existing = store.references()
    charts = deezer.chart_playlists()
    cache: dict[int, int | None] = {}
    updated, missing = [], sorted(countries - charts.keys())
    for country in sorted(countries & charts.keys()):
        current = existing.get(country)
        if current and current.measured_at >= utc_now() - max_age:
            continue
        if monotonic() >= deadline:
            return {"status": "deadline", "updated": updated, "without_chart": missing}
        playlist_id, title = charts[country]
        values = []
        for artist_id in deezer.playlist_artists(playlist_id):
            if artist_id not in cache:
                cache[artist_id] = deezer.followers(artist_id)
            if cache[artist_id] is not None:
                values.append(cache[artist_id])
        if len(values) < MINIMUM_REFERENCE_ARTISTS:
            missing.append(country)
            continue
        store.save_reference(
            LocalReference(
                country=country,
                chart=title,
                playlist_id=playlist_id,
                artists=len(values),
                followers_p10=round(percentile(values, 10)),
                followers_p25=round(percentile(values, REFERENCE_PERCENTILE)),
                followers_median=round(percentile(values, 50)),
                measured_at=utc_now(),
            )
        )
        updated.append(country)
    return {"status": "complete", "updated": updated, "without_chart": missing}


def refresh_profiles(
    store: NicheCatalog, deezer: Deezer, deadline: float, max_age: timedelta
) -> dict:
    fresh = fresh_checkpoints(store, PROFILE_KEY, utc_now() - max_age)
    rows = [row for row in store.records() if row.artist.artist_id not in fresh]
    done, failures = 0, 0
    for row in rows:
        if monotonic() >= deadline:
            return {"status": "deadline", "updated": done, "remaining": len(rows) - done}
        names = [row.artist.name, *row.artist.aliases]
        try:
            results = deezer.search_artists(row.artist.name)
            best, _ = pick_artist(results, names)
            for alias in row.artist.aliases[:2]:
                if best:
                    break
                results += deezer.search_artists(alias)
                best, _ = pick_artist(results, names)
            albums = deezer.albums(best["id"]) if best else []
            labels = []
            for album in recent_albums(albums)[:LABEL_WINDOW]:
                if label := deezer.album_label(album["id"]):
                    labels.append(label)
        except ProviderFailure as error:
            failures += 1
            print(f"{row.artist.artist_id}: {error}")
            if failures >= FAILURE_LIMIT:
                return {"status": f"stopped_after_{failures}_failures", "updated": done}
            continue
        now = utc_now()
        row.streaming = streaming_profile(names, results, albums, labels, now)
        store.save(row)
        mark(store, PROFILE_KEY + row.artist.artist_id, now)
        done += 1
        failures = 0
    return {"status": "complete", "updated": done, "remaining": 0}


def classify_catalog(store: NicheCatalog) -> dict:
    # main() retires deceased and disbanded artists first; the summary counts every hidden one.
    hidden = sum(not row.active for row in store.records(include_unreviewed=True))
    references = store.references()
    candidates = store.candidates()
    now = utc_now()
    statuses, reasons, genres_dropped = Counter(), Counter(), 0
    by_country: dict[str, Counter] = {}
    for row in store.records():
        genres_dropped += drop_wikidata_genres(row)
        visibility, eligibility = classify(
            row, candidates.get(row.artist.provider_ids["musicbrainz"]), references, now
        )
        row.local_visibility, row.eligibility = visibility, eligibility
        store.save(row)
        statuses[eligibility.status] += 1
        reasons.update(eligibility.reasons)
        country = row.artist.country or "unknown"
        by_country.setdefault(country, Counter())[eligibility.status] += 1
    fallback = reference_for(None, references)
    return {
        "assessed_at": now.isoformat(),
        "methodology": {"eligibility": ELIGIBILITY_VERSION, "local_niche": LOCAL_NICHE_VERSION},
        "hidden_as_deceased_or_disbanded": hidden,
        "artists_with_wikidata_genres_removed_this_run": genres_dropped,
        "statuses": dict(statuses),
        "exclusion_reasons": dict(reasons),
        "eligible_by_country": {
            country: counts["eligible"]
            for country, counts in sorted(by_country.items())
            if counts["eligible"]
        },
        "references": {
            country: {
                "chart": item.chart,
                "artists": item.artists,
                "followers_p25": item.followers_p25,
                "measured_at": item.measured_at.isoformat(),
            }
            for country, item in sorted(references.items())
        },
        "fallback_reference_followers": fallback.followers_p25 if fallback else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--database", type=Path, default=DEFAULT_PATH)
    parser.add_argument(
        "--stage", choices=("all", "references", "profiles", "classify"), default="all"
    )
    parser.add_argument("--seconds", type=int, default=3600, help="time budget for network stages")
    parser.add_argument("--max-age-days", type=int, default=30)
    parser.add_argument("--summary", type=Path, default=SUMMARY_PATH)
    args = parser.parse_args()
    store = NicheCatalog(args.database)
    store.initialize()
    deadline = monotonic() + args.seconds
    max_age = timedelta(days=args.max_age_days)
    # Deceased and disbanded artists leave the served catalog before any profile lookup.
    report: dict = {"retired_before_lookups": retire_inactive(store)}
    deezer = Deezer() if args.stage != "classify" else None
    if deezer and args.stage in {"all", "references"}:
        report["references"] = refresh_references(store, deezer, deadline, max_age)
    if deezer and args.stage in {"all", "profiles"}:
        report["profiles"] = refresh_profiles(store, deezer, deadline, max_age)
    if args.stage in {"all", "classify"}:
        report["classification"] = classify_catalog(store)
        args.summary.write_text(
            json.dumps(report["classification"], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    if deezer:
        report["requests"] = deezer.requests
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
