"""Acquire and enrich a real scouting catalog with resumable provider checkpoints."""

import argparse
import json
import sqlite3
from collections import Counter
from datetime import date, timedelta
from math import ceil
from pathlib import Path
from time import monotonic, sleep

import httpx

from app.data.musicbrainz import PAGE_SIZE, USER_AGENT, MusicBrainz, as_identity
from app.data.niche_catalog import CORE_PLATFORMS, DEFAULT_PATH, NicheCatalog
from app.data.niche_sources import (
    ARTIST_TYPES,
    BOT_CHECK,
    COUNTRY_NAMES,
    COUNTRY_REGION,
    NON_MUSIC_TYPES,
    REGIONS,
    WEIGHTS,
    ListenBrainzBatch,
    ProviderFailure,
    links,
    listenbrainz_genres,
    merge_genres,
    release_groups,
    utc_now,
    verify_music,
    visibility,
)
from app.data.wikidata import WikidataSearch
from app.schemas.niche import NicheArtist, VerifiedRelease
from scripts.enrich_niche_genres import (
    LISTENBRAINZ_GENRES,
    MUSICBRAINZ_GENRES,
    backfill_genres,
    log_failure,
)

SUMMARY = Path("data/niche/acquisition-summary.json")
BATCH = 30
BACKOFF_SECONDS = 5
# Batch jobs can wait longer than an interactive request.
BATCH_TIMEOUT = 20


def json_output(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def progress(store: NicheCatalog, target: int, *, stop_reason: str) -> dict:
    records = store.records()
    with store.connect() as db:
        states = dict(db.execute("SELECT state, count(*) FROM candidate GROUP BY state"))
        errors = {
            key.removeprefix("error:"): int(value)
            for key, value in db.execute(
                "SELECT name,value FROM checkpoint WHERE name LIKE 'error:%'"
            )
        }
    return {
        "revision": "niche-acquisition-v2",
        "updated_at": utc_now().isoformat(),
        "requested": target,
        "stop_reason": stop_reason,
        "verified_artists": len(records),
        "with_verified_release": len(records),
        "unreviewed_or_excluded_release_candidates": len(store.records(include_unreviewed=True))
        - len(records),
        "candidate_status": states,
        "provider_failures": errors,
        "visibility_tiers": dict(Counter(record.visibility.tier for record in records)),
        "measured_low_visibility": sum(
            r.visibility.tier != "visibility_unverified" for r in records
        ),
        "regions": dict(Counter(row.region for row in records)),
        "countries": dict(Counter(row.artist.country for row in records)),
        "platforms": {
            name: sum(bool(row.platforms.get(name)) for row in records)
            for name in (*CORE_PLATFORMS, "bandcamp", "soundcloud", "website")
        },
        "all_three_platforms": sum(r.platform_coverage == "complete" for r in records),
        "with_wikipedia_title": sum(bool(r.artist.wikipedia_title) for r in records),
        "with_genres": sum(bool(r.genres) for r in records),
        "genre_sources": dict(
            Counter(
                source
                for row in records
                for source in {
                    name for providers in row.genre_sources.values() for name in providers
                }
            )
        ),
        "with_history": sum(bool(r.observed_days) for r in records),
        "with_forecast": sum(bool(r.forecast_horizons) for r in records),
        "algorithms": dict(Counter(value for row in records for value in row.analytics)),
        "with_breakout_score": 0,
    }


def seed(store: NicheCatalog, source: MusicBrainz, country: str) -> bool:
    key = f"artist-page:{country}"
    with store.connect() as db:
        row = db.execute("SELECT value FROM checkpoint WHERE name=?", (key,)).fetchone()
    offset = int(row[0]) if row else 0
    if offset < 0:
        return False
    status, payload = source.artist_page(f"country:{country}", offset)
    if status != "available" or not payload:
        log_failure(store, f"musicbrainz_artist_search_{status}")
        return False
    candidates = []
    for row in payload.get("artists", []):
        if row.get("country") != country or row.get("type") not in ARTIST_TYPES:
            continue
        identity = as_identity(row)
        if identity:
            candidates.append(
                (identity.provider_ids["musicbrainz"], json.dumps(row, ensure_ascii=False))
            )
    next_offset = offset + PAGE_SIZE
    if next_offset >= payload.get("count", 0):
        next_offset = -1
    with store.connect(write=True) as db:
        db.executemany("INSERT OR IGNORE INTO candidate(mbid,payload) VALUES (?,?)", candidates)
        db.execute("INSERT OR REPLACE INTO checkpoint VALUES (?,?)", (key, str(next_offset)))
    return bool(candidates)


def pending(
    store: NicheCatalog, countries: str, *, retry_deferred: bool = False
) -> list[tuple[str, dict]]:
    codes = countries.split()
    placeholders = ",".join("?" for _ in codes)
    with store.connect() as db:
        rows = db.execute(
            f"""
            SELECT mbid,payload FROM candidate
            WHERE state=? AND json_extract(payload,'$.country') IN ({placeholders})
            ORDER BY rowid LIMIT ?
            """,
            ["provider_retry" if retry_deferred else "pending", *codes, BATCH],
        ).fetchall()
    return [(identifier, json.loads(payload)) for identifier, payload in rows]


def mark(store: NicheCatalog, identifier: str, state: str) -> None:
    with store.connect(write=True) as db:
        db.execute("UPDATE candidate SET state=? WHERE mbid=?", (state, identifier))


def ended(candidate: dict) -> bool:
    return bool((candidate.get("life-span") or {}).get("ended"))


def retire_inactive(store: NicheCatalog) -> int:
    """Hide admitted artists that MusicBrainz records as deceased or disbanded."""
    with store.connect() as db:
        inactive = {
            identifier
            for identifier, payload in db.execute("SELECT mbid,payload FROM candidate")
            if ended(json.loads(payload))
        }
    retired = [r for r in store.records() if r.artist.provider_ids["musicbrainz"] in inactive]
    for row in retired:
        row.active = False
        store.save(row)
    return len(retired)


def verify(
    store: NicheCatalog,
    provider: ListenBrainzBatch,
    source: MusicBrainz,
    rows: list[tuple],
    capacity: int,
) -> int:
    identifiers = [identifier for identifier, _ in rows]
    try:
        measurements = provider.popularity(identifiers)
        eligible = [
            identifier
            for identifier in identifiers
            if (measurements.get(identifier, {}).get("total_user_count") or 0) <= 1000
        ]
        metadata = provider.metadata(eligible) if eligible else {}
    except ProviderFailure as error:
        log_failure(store, str(error))
        with store.connect(write=True) as db:
            db.executemany(
                "UPDATE candidate SET state='provider_retry' WHERE mbid=?",
                ((identifier,) for identifier in identifiers),
            )
        return 0
    now = utc_now()
    candidates = []
    for identifier, payload in rows:
        evidence = visibility(measurements.get(identifier), now)
        if evidence is None:
            mark(store, identifier, "above_community_visibility_ceiling")
            continue
        if ended(payload):
            mark(store, identifier, "inactive_artist")
            continue
        artist = as_identity(payload)
        detail = metadata.get(identifier, {})
        releases = release_groups(detail, identifier, now.date())
        if not releases:
            mark(store, identifier, "no_verified_release")
            continue
        platforms, qid, wiki = links(
            list((detail.get("rels") or {}).items()),
            "MusicBrainz relationship via ListenBrainz",
            now,
        )
        if qid:
            artist.provider_ids["wikidata"] = qid
        artist.wikipedia_title = wiki
        candidate = NicheArtist(
            artist=artist,
            area=detail.get("area") or (payload.get("area") or {}).get("name"),
            region=COUNTRY_REGION[artist.country],
            releases=releases,
            platforms=platforms,
            visibility=evidence,
            updated_at=now,
            platform_coverage="complete"
            if all(platforms[name] for name in CORE_PLATFORMS)
            else "partial",
            acquisition_source=(
                "MusicBrainz country search with MusicBrainz release credits via ListenBrainz"
            ),
        )
        merge_genres(candidate, listenbrainz_genres(detail, identifier), LISTENBRAINZ_GENRES)
        candidates.append(candidate)
    candidates.sort(
        key=lambda row: (
            row.visibility.tier == "visibility_unverified",
            row.platform_coverage != "complete",
            row.visibility.unique_listeners or 1001,
            row.artist.artist_id,
        )
    )
    reviewed = []
    for start in range(0, len(candidates), 15):
        batch = candidates[start : start + 15]
        try:
            musical = verify_music(source, batch)
        except ProviderFailure as error:
            log_failure(store, str(error))
            for row in batch:
                mark(store, row.artist.provider_ids["musicbrainz"], "provider_retry")
            continue
        matching = {row.artist.artist_id for row in musical}
        for row in batch:
            if row.artist.artist_id not in matching:
                mark(store, row.artist.provider_ids["musicbrainz"], "no_verified_musical_release")
        reviewed.extend(musical)
    admitted = 0
    for row in reviewed:
        if admitted >= capacity:
            break
        identifier = row.artist.provider_ids["musicbrainz"]
        try:
            store.save(row, verified_candidate=True)
        except sqlite3.IntegrityError:
            mark(store, identifier, "duplicate_verified_identity")
            continue
        admitted += 1
    return admitted


RECENT_SINCE = date(2024, 1, 1)
# Various Artists and other MusicBrainz special-purpose entries are not musicians.
PLACEHOLDER_ARTISTS = {
    "89ad4ac3-39f7-470e-963a-56509c546377",
    "125ec42a-7229-4250-afc5-e057484327fe",
}


def recent_credits(releases: list[dict], today: date, seen: set[str]) -> dict[str, list]:
    """Group solo-credited recent releases by artist, newest first."""
    grouped = {}
    for row in sorted(releases, key=lambda r: r.get("release_date") or "", reverse=True):
        credits = row.get("artist_mbids") or []
        day = row.get("release_date") or ""
        if (
            len(credits) != 1
            or credits[0] in seen
            or credits[0] in PLACEHOLDER_ARTISTS
            or row.get("release_group_primary_type") not in {"Album", "Single", "EP"}
            or not RECENT_SINCE.isoformat() <= day <= today.isoformat()
            or not row.get("release_group_mbid")
            or not row.get("release_name")
        ):
            continue
        items = grouped.setdefault(credits[0], {})
        if len(items) < 2:
            items.setdefault(
                row["release_group_mbid"],
                VerifiedRelease(
                    mbid=row["release_group_mbid"],
                    title=row["release_name"],
                    date=day,
                    source="MusicBrainz release via ListenBrainz fresh releases",
                ),
            )
    return {identifier: list(items.values()) for identifier, items in grouped.items()}


def settle(store: NicheCatalog, rows: list[tuple[str, str | None, str]]) -> None:
    with store.connect(write=True) as db:
        db.executemany(
            """
            INSERT INTO candidate(mbid,payload,state) VALUES (?,?,?)
            ON CONFLICT(mbid) DO UPDATE SET state=excluded.state
            """,
            [(mbid, json.dumps({"country": country}), state) for mbid, country, state in rows],
        )


def listed_releases(
    releases: list[VerifiedRelease], detail: dict, identifier: str
) -> list[VerifiedRelease]:
    """Keep musical releases that ListenBrainz also lists under this artist."""
    groups = {row.get("mbid"): row for row in detail.get("release_group") or []}
    kept = []
    for release in releases:
        group = groups.get(release.mbid)
        if not group or not any(
            a.get("artist_mbid") == identifier for a in group.get("artists", [])
        ):
            continue
        secondary = {item.casefold() for item in group.get("secondary_types") or []}
        if not secondary & NON_MUSIC_TYPES:
            kept.append(
                release.model_copy(
                    update={
                        "music_verified": True,
                        "source": "MusicBrainz release via ListenBrainz; official status unchecked",
                    }
                )
            )
    return kept


def recent(store: NicheCatalog, add: int, deadline: float, per_country: int) -> str:
    """Admit low-visibility artists with an official release since RECENT_SINCE."""
    with store.connect() as db:
        seen = {row[0] for row in db.execute("SELECT mbid FROM artist")}
        seen |= {row[0] for row in db.execute("SELECT mbid FROM candidate WHERE state!='pending'")}
    countries = Counter(
        row.artist.country for row in store.records() if row.releases[0].date >= "2024"
    )
    added, failures = 0, 0
    today = utc_now().date()
    until = today
    with httpx.Client(
        timeout=20, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    ) as client:
        provider = ListenBrainzBatch(client, interval=2.5)
        while added < add and until > RECENT_SINCE and monotonic() < deadline:
            try:
                releases = provider.fresh_releases(until)
            except ProviderFailure as error:
                log_failure(store, str(error))
                if str(error) == BOT_CHECK:
                    return BOT_CHECK
                releases = []
            until -= timedelta(days=91)
            grouped = recent_credits(releases, today, seen)
            identifiers = sorted(grouped)
            for start in range(0, len(identifiers), 90):
                if added >= add or monotonic() >= deadline:
                    break
                chunk = identifiers[start : start + 90]
                try:
                    measured = provider.popularity(chunk)
                    eligible = [
                        i
                        for i in chunk
                        if (measured.get(i, {}).get("total_user_count") or 0) <= 1000
                    ]
                    metadata = {}
                    for offset in range(0, len(eligible), BATCH):
                        metadata |= provider.metadata(eligible[offset : offset + BATCH])
                except ProviderFailure as error:
                    log_failure(store, str(error))
                    if str(error) == BOT_CHECK:
                        return BOT_CHECK
                    failures += 1
                    sleep(BACKOFF_SECONDS)
                    if failures > 20:
                        return "listenbrainz_unavailable"
                    continue
                seen.update(chunk)
                now = utc_now()
                candidates, rejected = [], []
                for identifier in eligible:
                    detail = metadata.get(identifier) or {}
                    country = COUNTRY_NAMES.get(detail.get("area"))
                    platforms, qid, wiki = links(
                        list((detail.get("rels") or {}).items()),
                        "MusicBrainz relationship via ListenBrainz",
                        now,
                    )
                    artist = as_identity(
                        {
                            "id": identifier,
                            "name": detail.get("name"),
                            "country": country,
                            "type": detail.get("type"),
                        }
                    )
                    releases = listed_releases(grouped[identifier], detail, identifier)
                    if (
                        not releases
                        or not artist
                        or not country
                        or detail.get("type") not in ARTIST_TYPES
                        or detail.get("end_year")
                        or not any(platforms.values())
                    ):
                        rejected.append((identifier, country, "recent_unqualified"))
                        continue
                    if countries[country] >= per_country:
                        continue
                    countries[country] += 1
                    if qid:
                        artist.provider_ids["wikidata"] = qid
                    artist.wikipedia_title = wiki
                    candidate = NicheArtist(
                        artist=artist,
                        area=detail.get("area"),
                        region=COUNTRY_REGION[country],
                        releases=releases,
                        platforms=platforms,
                        visibility=visibility(measured.get(identifier), now),
                        updated_at=now,
                        platform_coverage="complete"
                        if all(platforms[name] for name in CORE_PLATFORMS)
                        else "partial",
                        acquisition_source="ListenBrainz fresh releases (MusicBrainz data)",
                    )
                    merge_genres(
                        candidate,
                        listenbrainz_genres(detail, identifier),
                        LISTENBRAINZ_GENRES,
                    )
                    candidates.append(candidate)
                settle(store, rejected)
                states = []
                for row in candidates:
                    identifier = row.artist.provider_ids["musicbrainz"]
                    try:
                        store.save(row)
                    except sqlite3.IntegrityError:
                        states.append((identifier, row.artist.country, "duplicate_identity"))
                        continue
                    states.append((identifier, row.artist.country, "verified"))
                    added += 1
                settle(store, states)
                print(json.dumps({"window": until.isoformat(), "added": added}), flush=True)
    return "target_met" if added >= add else "deadline" if monotonic() >= deadline else "exhausted"


def acquire(store: NicheCatalog, target: int, weights: dict, deadline: float) -> str:
    source = MusicBrainz(timeout=BATCH_TIMEOUT)
    existing = Counter(row.region for row in store.records())
    quotas = {
        region: ceil(target * weight / sum(weights.values())) for region, weight in weights.items()
    }
    turns = Counter()
    empty_rounds = 0
    with httpx.Client(
        timeout=8, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    ) as client:
        provider = ListenBrainzBatch(client)
        while sum(existing.values()) < target and monotonic() < deadline:
            activity = False
            for region, quota in quotas.items():
                capacity = min(quota - existing[region], target - sum(existing.values()))
                if capacity <= 0 or monotonic() >= deadline:
                    continue
                codes = REGIONS[region].split()
                rows = pending(store, REGIONS[region])
                if not rows:
                    activity |= seed(store, source, codes[turns[region] % len(codes)])
                    turns[region] += 1
                    rows = pending(store, REGIONS[region])
                if not rows:
                    rows = pending(store, REGIONS[region], retry_deferred=True)
                if rows:
                    count = verify(store, provider, source, rows, capacity)
                    existing[region] += count
                    activity |= bool(count)
                    print(
                        json.dumps(
                            {"region": region, "admitted": count, "total": sum(existing.values())}
                        ),
                        flush=True,
                    )
            empty_rounds = 0 if activity else empty_rounds + 1
            if empty_rounds >= max(len(REGIONS[region].split()) for region in quotas):
                return "no_progress_after_country_rotation"
            if not activity:
                sleep(min(2, max(0, deadline - monotonic())))
    return "target_met" if sum(existing.values()) >= target else "deadline"


def review(store: NicheCatalog, deadline: float, limit: int) -> str:
    source = MusicBrainz(timeout=BATCH_TIMEOUT)
    with store.connect() as db:
        completed = {
            row[0].removeprefix("music-review:")
            for row in db.execute("SELECT name FROM checkpoint WHERE name LIKE 'music-review:%'")
        }
    rows = [
        row
        for row in store.records(include_unreviewed=True)
        if row.artist.artist_id not in completed and not row.releases[0].music_verified
    ]
    groups = {region: [row for row in rows if row.region == region] for region in REGIONS}
    rows = [
        group[index]
        for index in range(max(map(len, groups.values())))
        for group in groups.values()
        if index < len(group)
    ][:limit]
    for offset in range(0, len(rows), 15):
        if monotonic() >= deadline:
            return "deadline"
        batch = rows[offset : offset + 15]
        try:
            musical = verify_music(source, batch)
        except ProviderFailure as error:
            log_failure(store, str(error))
            sleep(BACKOFF_SECONDS)
            continue
        confirmed = {row.artist.artist_id for row in musical}
        for row in musical:
            store.save(row, verified_candidate=True)
        for row in batch:
            state = (
                "confirmed" if row.artist.artist_id in confirmed else "no_verified_musical_release"
            )
            if state != "confirmed":
                mark(store, row.artist.provider_ids["musicbrainz"], state)
            with store.connect(write=True) as db:
                db.execute(
                    "INSERT OR REPLACE INTO checkpoint VALUES (?,?)",
                    (
                        f"music-review:{row.artist.artist_id}",
                        state,
                    ),
                )
        print(json.dumps({"reviewed": len(batch), "musical": len(musical)}), flush=True)
    return "batch_complete"


def enrich(store: NicheCatalog, deadline: float, limit: int) -> str:
    source, wiki = MusicBrainz(timeout=BATCH_TIMEOUT), WikidataSearch(USER_AGENT)
    with store.connect() as db:
        completed = {
            row[0].removeprefix("enriched:")
            for row in db.execute("SELECT name FROM checkpoint WHERE name LIKE 'enriched:%'")
        }
    records = [row for row in store.records() if row.artist.artist_id not in completed]
    records.sort(
        key=lambda row: (
            -sum(bool(row.platforms.get(platform)) for platform in CORE_PLATFORMS),
            row.visibility.tier == "visibility_unverified",
            row.artist.artist_id,
        )
    )
    for row in records[:limit]:
        if monotonic() >= deadline:
            return "deadline"
        status, details = source.artist_record(row.artist.provider_ids["musicbrainz"])
        if status != "available" or not details:
            log_failure(store, f"musicbrainz_artist_lookup_{status}")
            sleep(BACKOFF_SECONDS)
            continue
        identity = as_identity(details)
        if (
            not identity
            or identity.provider_ids["musicbrainz"] != row.artist.provider_ids["musicbrainz"]
        ):
            log_failure(store, "musicbrainz_redirect_needs_release_reverification")
            continue
        now = utc_now()
        relations = [
            (relation["type"], relation["url"]["resource"])
            for relation in details.get("relations", [])
            if relation.get("type")
            and (relation.get("url") or {}).get("resource")
            and not relation.get("ended")
        ]
        platforms, qid, wiki_title = links(relations, "MusicBrainz artist URL relationship", now)
        row.platforms.update({name: link for name, link in platforms.items() if link})
        if qid and row.artist.provider_ids.get("wikidata", qid) == qid:
            row.artist.provider_ids["wikidata"] = qid
        qid = row.artist.provider_ids.get("wikidata")
        if qid and not wiki_title:
            wiki_status, entities = wiki.details([qid])
            if wiki_status != "available":
                log_failure(store, f"wikidata_{wiki_status}")
            entity = entities.get(qid) or {}
            wiki_title = entity.get("sitelinks", {}).get("enwiki", {}).get("title")
        row.artist.wikipedia_title = wiki_title or row.artist.wikipedia_title
        row.artist.aliases = list(dict.fromkeys([*row.artist.aliases, *identity.aliases]))
        merge_genres(
            row,
            [item["name"] for item in details.get("genres", []) if item.get("name")],
            MUSICBRAINZ_GENRES,
        )
        row.platform_coverage = (
            "complete" if all(row.platforms[name] for name in CORE_PLATFORMS) else "partial"
        )
        row.updated_at = now
        try:
            store.save(row)
        except sqlite3.IntegrityError:
            log_failure(store, "duplicate_wikidata_identity_detected_at_enrichment")
            continue
        with store.connect(write=True) as db:
            db.execute(
                "INSERT OR REPLACE INTO checkpoint VALUES (?,?)",
                (
                    f"enriched:{row.artist.artist_id}",
                    now.isoformat(),
                ),
            )
    return "batch_complete"


def enrich_genres(store: NicheCatalog, deadline: float, limit: int, providers: set[str]) -> str:
    with httpx.Client(
        timeout=BATCH_TIMEOUT, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    ) as client:
        return backfill_genres(
            store,
            deadline,
            limit,
            listening=ListenBrainzBatch(client) if "listenbrainz" in providers else None,
            # Genres no longer come from Wikidata; scripts.enrich_niche_status drops older ones.
            wiki=None,
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=1000)
    parser.add_argument("--database", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--summary", type=Path, default=SUMMARY)
    parser.add_argument("--regions", nargs="+", choices=list(REGIONS), default=list(REGIONS))
    parser.add_argument("--distribution", type=Path, help="JSON object of target weights by region")
    parser.add_argument(
        "--stage",
        choices=("all", "recent", "discover", "review", "enrich", "genres", "forecast", "summary"),
        default="discover",
    )
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--add", type=int, default=1000, help="new artists for --stage recent")
    parser.add_argument("--per-country", type=int, default=200, help="cap for --stage recent")
    parser.add_argument(
        "--evaluation-limit", type=int, default=20, help="0 evaluates all eligible artists"
    )
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument(
        "--providers",
        nargs="+",
        choices=("musicbrainz", "listenbrainz", "wikimedia"),
        default=("musicbrainz", "listenbrainz", "wikimedia"),
    )
    args = parser.parse_args()
    if min(args.target, args.limit, args.seconds) <= 0 or args.evaluation_limit < 0:
        parser.error("target, limit and seconds must be positive")
    required = {
        "all": {"musicbrainz", "listenbrainz", "wikimedia"},
        "recent": {"listenbrainz"},
        "discover": {"musicbrainz", "listenbrainz"},
        "review": {"musicbrainz"},
        "enrich": {"musicbrainz"},
        "genres": set(),
        "forecast": {"wikimedia"},
        "summary": set(),
    }[args.stage]
    providers = set(args.providers)
    if not required <= providers:
        parser.error(f"{args.stage} requires {', '.join(sorted(required))}")
    if args.stage == "genres" and "listenbrainz" not in providers:
        parser.error("genres requires listenbrainz")
    if args.distribution:
        weights = json.loads(args.distribution.read_text(encoding="utf-8"))
    else:
        weights = {region: WEIGHTS[region] for region in args.regions}
    if (
        not isinstance(weights, dict)
        or not weights
        or any(
            region not in REGIONS or type(weight) is not int or weight <= 0
            for region, weight in weights.items()
        )
    ):
        parser.error(
            "distribution must contain supported region names and positive integer weights"
        )
    store = NicheCatalog(args.database)
    store.initialize()
    if args.stage in {"all", "discover", "review"}:
        retire_inactive(store)
    deadline = monotonic() + args.seconds
    if args.stage == "all":
        from scripts.evaluate_niche_catalog import analyze

        # Each stage skips checkpointed work. Every run adds up to --add new recent artists.
        recent(store, args.add, monotonic() + args.seconds, args.per_country)
        for _ in range(3):
            review(store, monotonic() + args.seconds, 10 * args.target)
        retire_inactive(store)
        enrich(store, monotonic() + args.seconds, 10 * args.target)
        enrich_genres(store, monotonic() + args.seconds, 10 * args.target, providers)
        reason = analyze(
            store,
            monotonic() + args.seconds,
            args.target,
            args.summary.with_name("evaluation-summary.json"),
            args.evaluation_limit,
        )
    elif args.stage == "recent":
        reason = recent(store, args.add, deadline, args.per_country)
    elif args.stage == "discover":
        reason = acquire(store, args.target, weights, deadline)
    elif args.stage == "review":
        reason = review(store, deadline, args.limit)
    elif args.stage == "enrich":
        reason = enrich(store, deadline, args.limit)
    elif args.stage == "genres":
        reason = enrich_genres(store, deadline, args.limit, providers)
    elif args.stage == "forecast":
        from scripts.evaluate_niche_catalog import analyze

        reason = analyze(
            store,
            deadline,
            args.limit,
            args.summary.with_name("evaluation-summary.json"),
            args.evaluation_limit,
        )
    else:
        reason = "summary_only"
    result = progress(store, args.target, stop_reason=reason)
    json_output(args.summary, result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
