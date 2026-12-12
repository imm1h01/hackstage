"""Persist provider identities already shown to users for outage fallback."""

import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import ValidationError

from app.schemas.real import RealIdentity

logger = logging.getLogger(__name__)


class ArtistIdentityCache:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.ready = False
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path, timeout=0.25)) as db, db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS artist_identity (id TEXT UNIQUE, payload TEXT)"
                )
            self.ready = True
        except (OSError, sqlite3.Error):
            logger.warning("Artist identity cache unavailable; using provider lookup")

    def find(self, artist_id: str) -> RealIdentity | None:
        if not self.ready:
            return None
        try:
            with closing(sqlite3.connect(self.path, timeout=0.25)) as db:
                row = db.execute(
                    "SELECT payload FROM artist_identity WHERE id = ?", (artist_id,)
                ).fetchone()
            return RealIdentity.model_validate_json(row[0]) if row else None
        except (sqlite3.Error, ValidationError):
            return None

    def save(self, identities: list[RealIdentity], *, replace: bool = False) -> None:
        if not self.ready or not identities:
            return
        statement = (
            "INSERT OR REPLACE INTO artist_identity (id, payload) VALUES (?, ?)"
            if replace
            else "INSERT OR IGNORE INTO artist_identity (id, payload) VALUES (?, ?)"
        )
        try:
            with closing(sqlite3.connect(self.path, timeout=0.25)) as db, db:
                db.executemany(
                    statement, [(row.artist_id, row.model_dump_json()) for row in identities]
                )
                db.execute(
                    "DELETE FROM artist_identity WHERE rowid IN "
                    "(SELECT rowid FROM artist_identity ORDER BY rowid DESC LIMIT -1 OFFSET 20000)"
                )
        except sqlite3.Error:
            logger.debug("Could not save artist identity fallback", exc_info=True)
