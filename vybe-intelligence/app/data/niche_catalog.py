"""SQLite checkpoint and serving storage for verified underground artists."""

import json
import sqlite3
import unicodedata
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path

from app.schemas.niche import NicheArtist, NichePage
from app.schemas.public_interest import PublicInterestProvenance

DEFAULT_PATH = Path("data/niche/catalog.sqlite3")
CORE_PLATFORMS = ("spotify", "instagram", "youtube")
VERIFIED_MUSIC = (
    "json_extract(payload,'$.releases[0].music_verified') = 1"
    " AND coalesce(json_extract(payload,'$.active'), 1) = 1"
)


def fold(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(char)
    )


class NicheCatalog:
    def __init__(self, path: Path = DEFAULT_PATH) -> None:
        self.path = path

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection | None]:
        if not write and not self.path.is_file():
            yield None
            return
        if write:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        uri = self.path.resolve().as_uri() + ("?mode=rwc" if write else "?mode=ro")
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as db, db:
            db.create_function("fold", 1, fold)
            yield db

    def initialize(self) -> None:
        with self.connect(write=True) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS artist (
                    id TEXT PRIMARY KEY, mbid TEXT NOT NULL UNIQUE,
                    qid TEXT UNIQUE, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS candidate (
                    mbid TEXT PRIMARY KEY, payload TEXT NOT NULL, state TEXT DEFAULT 'pending'
                );
                CREATE TABLE IF NOT EXISTS checkpoint (name TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE UNIQUE INDEX IF NOT EXISTS niche_artist_spotify
                    ON artist(json_extract(payload, '$.platforms.spotify.provider_id'));
                CREATE TABLE IF NOT EXISTS history (
                    id TEXT PRIMARY KEY, provenance TEXT NOT NULL, observations TEXT NOT NULL
                );
            """)

    def save(
        self,
        row: NicheArtist,
        history: tuple | None = None,
        *,
        verified_candidate: bool = False,
    ) -> None:
        identifiers = row.artist.provider_ids
        with self.connect(write=True) as db:
            db.execute(
                """
                INSERT INTO artist VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET qid=excluded.qid,payload=excluded.payload
                """,
                (
                    row.artist.artist_id,
                    identifiers["musicbrainz"],
                    identifiers.get("wikidata"),
                    row.model_dump_json(exclude_computed_fields=True),
                ),
            )
            if history:
                provenance, observations = history
                db.execute(
                    "INSERT OR REPLACE INTO history VALUES (?, ?, ?)",
                    (
                        row.artist.artist_id,
                        provenance.model_dump_json(),
                        json.dumps([(day.isoformat(), views) for day, views in observations]),
                    ),
                )
            if verified_candidate:
                db.execute(
                    "UPDATE candidate SET state='verified' WHERE mbid=?",
                    (identifiers["musicbrainz"],),
                )

    def find(self, artist_id: str) -> NicheArtist | None:
        with self.connect() as db:
            row = (
                db.execute(
                    "SELECT payload FROM artist WHERE id=? AND " + VERIFIED_MUSIC, (artist_id,)
                ).fetchone()
                if db
                else None
            )
        return NicheArtist.model_validate_json(row[0]) if row else None

    def history(self, artist_id: str) -> tuple | None:
        with self.connect() as db:
            row = (
                db.execute(
                    "SELECT provenance, observations FROM history WHERE id=?",
                    (artist_id,),
                ).fetchone()
                if db
                else None
            )
        if row:
            return PublicInterestProvenance.model_validate_json(row[0]), [
                (date.fromisoformat(day), views) for day, views in json.loads(row[1])
            ]
        return None

    def records(self, *, include_unreviewed: bool = False) -> list[NicheArtist]:
        query = "SELECT payload FROM artist"
        if not include_unreviewed:
            query += " WHERE " + VERIFIED_MUSIC
        with self.connect() as db:
            rows = db.execute(query + " ORDER BY id").fetchall() if db else []
        return [NicheArtist.model_validate_json(row[0]) for row in rows]

    def page(
        self,
        *,
        q: str = "",
        region: str = "",
        country: str = "",
        genre: str | list[str] = "",
        tier: str = "",
        platform: str = "",
        history: bool = False,
        forecast: bool = False,
        breakout: bool = False,
        sort: str = "",
        limit: int = 24,
        offset: int = 0,
    ) -> NichePage:
        clauses, params = [VERIFIED_MUSIC], []
        for expression, value in (
            ("json_extract(payload,'$.region') = ?", region),
            ("json_extract(payload,'$.artist.country') = ?", country),
            ("json_extract(payload,'$.visibility.tier') = ?", tier),
            ("json_extract(payload, ?) IS NOT NULL", f"$.platforms.{platform}" if platform else ""),
        ):
            if value:
                clauses.append(expression)
                params.append(value)
        # Several genres match artists listing any of them.
        genres = list(dict.fromkeys([genre] if isinstance(genre, str) else genre))
        genres = [value for value in genres if value]
        if genres:
            marks = ",".join("?" * len(genres))
            clauses.append(
                f"EXISTS (SELECT 1 FROM json_each(payload,'$.genres') WHERE value IN ({marks}))"
            )
            params.extend(genres)
        if q:
            clauses.append("""
                (instr(fold(json_extract(payload,'$.artist.name')), ?) > 0 OR instr(mbid, ?) > 0
                 OR EXISTS (SELECT 1 FROM json_each(payload,'$.artist.aliases')
                            WHERE instr(fold(value), ?) > 0))
            """)
            params.extend([fold(q), q, fold(q)])
        if history:
            clauses.append("json_extract(payload,'$.observed_days') > 0")
        if forecast:
            clauses.append("json_array_length(payload,'$.forecast_horizons') > 0")
        if breakout:
            clauses.append("0")
        if sort == "observed_growth":
            clauses.append("json_extract(payload,'$.observed_growth') IS NOT NULL")
        ordering = (
            "json_extract(payload,'$.observed_growth.gain_daily_views') DESC, "
            if sort == "observed_growth"
            # Recently active artists lead the default order.
            else "json_extract(payload,'$.releases[0].date') < '2024', "
        )
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connect() as db:
            if not db:
                return NichePage(
                    items=[], total=0, catalog_total=0, countries=[], regions=[], genres=[]
                )
            catalog_total = db.execute(
                "SELECT count(*) FROM artist WHERE " + VERIFIED_MUSIC
            ).fetchone()[0]
            total = db.execute("SELECT count(*) FROM artist" + where, params).fetchone()[0]
            rows = db.execute(
                "SELECT payload FROM artist"
                + where
                + " ORDER BY "
                + ordering
                + """
                CASE json_extract(payload,'$.visibility.tier')
                    WHEN 'ultra_niche' THEN 0 WHEN 'micro_niche' THEN 1
                    WHEN 'emerging' THEN 2 ELSE 3 END,
                    json_extract(payload,'$.platform_coverage'),
                    json_extract(payload,'$.visibility.unique_listeners') NULLS LAST,
                    fold(json_extract(payload,'$.artist.name')), id
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
            countries = db.execute(
                """
                SELECT DISTINCT json_extract(payload,'$.artist.country') AS value
                FROM artist WHERE value IS NOT NULL AND """
                + VERIFIED_MUSIC
                + """ ORDER BY value
            """
            ).fetchall()
            regions = db.execute(
                "SELECT DISTINCT json_extract(payload,'$.region') AS value FROM artist WHERE "
                + VERIFIED_MUSIC
                + " ORDER BY value"
            ).fetchall()
            genres = db.execute(
                "SELECT DISTINCT value FROM artist, json_each(payload,'$.genres') WHERE "
                + VERIFIED_MUSIC
                + " ORDER BY value"
            ).fetchall()
        return NichePage(
            items=[NicheArtist.model_validate_json(row[0]) for row in rows],
            total=total,
            catalog_total=catalog_total,
            next_offset=offset + limit if offset + limit < total else None,
            countries=[row[0] for row in countries],
            regions=[row[0] for row in regions],
            genres=[row[0] for row in genres],
        )
