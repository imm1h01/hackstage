"""Refresh genre evidence across the verified niche catalog in small provider batches."""

from collections.abc import Iterator
from datetime import datetime, timedelta
from time import monotonic, sleep

from app.data.niche_catalog import NicheCatalog
from app.data.niche_sources import (
    BOT_CHECK,
    ListenBrainzBatch,
    ProviderFailure,
    listenbrainz_genres,
    merge_genres,
    utc_now,
    wikidata_genre_ids,
)
from app.data.wikidata import WikidataSearch
from app.schemas.niche import NicheArtist

LISTENBRAINZ_GENRES = "MusicBrainz genre tags via ListenBrainz"
MUSICBRAINZ_GENRES = "MusicBrainz artist genres"
WIKIDATA_GENRES = "Wikidata genre statements (P136)"
GENRE_MAX_AGE = timedelta(days=30)
BATCH_SIZE = 30


def batches(rows: list[NicheArtist]) -> Iterator[list[NicheArtist]]:
    for offset in range(0, len(rows), BATCH_SIZE):
        yield rows[offset : offset + BATCH_SIZE]


def pending(store: NicheCatalog, rows: list[NicheArtist], key: str) -> list[NicheArtist]:
    threshold = (utc_now() - GENRE_MAX_AGE).isoformat()
    with store.connect() as db:
        recent = {
            row[0].removeprefix(key)
            for row in db.execute(
                "SELECT name FROM checkpoint WHERE name GLOB ? AND value >= ?",
                (key + "*", threshold),
            )
        }
    return [row for row in rows if row.artist.artist_id not in recent]


def record(
    store: NicheCatalog, row: NicheArtist, names: list[str], source: str, now: datetime
) -> None:
    if merge_genres(row, names, source):
        row.updated_at = now
        store.save(row)


def checkpoint(store: NicheCatalog, rows: list[NicheArtist], key: str, now: datetime) -> None:
    with store.connect(write=True) as db:
        db.executemany(
            "INSERT OR REPLACE INTO checkpoint VALUES (?,?)",
            ((key + row.artist.artist_id, now.isoformat()) for row in rows),
        )


def log_failure(store: NicheCatalog, reason: str) -> None:
    with store.connect(write=True) as db:
        db.execute(
            "INSERT INTO checkpoint VALUES (?, '1') "
            "ON CONFLICT(name) DO UPDATE SET value=CAST(value AS INTEGER)+1",
            (f"error:{reason}",),
        )


def backfill_genres(
    store: NicheCatalog,
    deadline: float,
    limit: int,
    *,
    listening: ListenBrainzBatch | None,
    wiki: WikidataSearch | None,
) -> str:
    records = store.records()
    # Coverage first, then stable by identity. Every pass skips fresh provider checkpoints.
    records.sort(key=lambda row: (bool(row.genres), row.artist.artist_id))
    failures = set()
    if listening:
        key = "genre-tags-v1:"
        for batch in batches(pending(store, records, key)[:limit]):
            if monotonic() >= deadline:
                return "deadline"
            identifiers = [row.artist.provider_ids["musicbrainz"] for row in batch]
            try:
                metadata = listening.metadata(identifiers, fields="artist tag")
            except ProviderFailure as error:
                failure = str(error)
                log_failure(store, failure)
                failures.add("listenbrainz")
                if failure in {BOT_CHECK, "listenbrainz_retry_after"}:
                    break
                continue
            now = utc_now()
            completed = []
            for row, identifier in zip(batch, identifiers, strict=True):
                if identifier in metadata:
                    record(
                        store,
                        row,
                        listenbrainz_genres(metadata[identifier], identifier),
                        LISTENBRAINZ_GENRES,
                        now,
                    )
                    completed.append(row)
            checkpoint(store, completed, key, now)

    if wiki:
        key = "genre-wikidata-v1:"
        rows = [row for row in records if row.artist.provider_ids.get("wikidata")]
        for batch in batches(pending(store, rows, key)[:limit]):
            if monotonic() >= deadline:
                return "deadline"
            qids = [row.artist.provider_ids["wikidata"] for row in batch]
            status, entities = wiki.details(qids)
            if status != "available":
                log_failure(store, f"wikidata_{status}")
                failures.add("wikidata")
                break
            claimed = {
                qid: wikidata_genre_ids(
                    entities.get(qid) or {}, row.artist.provider_ids["musicbrainz"]
                )
                for row, qid in zip(batch, qids, strict=True)
            }
            genre_ids = list(
                dict.fromkeys(genre for result in claimed.values() for genre in result)
            )
            names = {}
            for offset in range(0, len(genre_ids), 50):
                if monotonic() >= deadline:
                    return "deadline"
                sleep(min(1, max(0, deadline - monotonic())))
                status, details = wiki.details(genre_ids[offset : offset + 50])
                if status != "available":
                    break
                for qid, entity in details.items():
                    labels = (entity or {}).get("labels") or {}
                    label = (labels.get("en") or labels.get("ro") or {}).get("value")
                    if isinstance(label, str):
                        names[qid] = label
            if status != "available":
                log_failure(store, f"wikidata_{status}")
                failures.add("wikidata")
                break
            now = utc_now()
            for row, qid in zip(batch, qids, strict=True):
                record(
                    store,
                    row,
                    [names[item] for item in claimed[qid] if item in names],
                    WIKIDATA_GENRES,
                    now,
                )
            checkpoint(store, batch, key, now)
            sleep(min(1, max(0, deadline - monotonic())))
    return "partial_provider_coverage" if failures else "batch_complete"
