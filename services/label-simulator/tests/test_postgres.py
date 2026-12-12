import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest

from app.storage import PostgresLabelStore


def test_postgres_serializes_updates_and_keeps_players_separate():
    dsn = os.environ.get("TEST_SIMULATOR_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_SIMULATOR_DATABASE_URL to a disposable PostgreSQL database.")

    player, other = (uuid4().hex * 2 for _ in range(2))

    def update(_):
        with PostgresLabelStore(dsn, player).edit() as label:
            label["name"] += "x"

    try:
        original = PostgresLabelStore(dsn, player).read()["name"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(update, range(2)))
        assert PostgresLabelStore(dsn, player).read()["name"] == original + "xx"
        assert PostgresLabelStore(dsn, other).read()["name"] == original
        with pytest.raises(RuntimeError):
            with PostgresLabelStore(dsn, player).edit() as label:
                label["name"] = "Discard this change"
                raise RuntimeError("Cancel operation")
        assert PostgresLabelStore(dsn, player).read()["name"] == original + "xx"
    finally:
        with psycopg.connect(dsn) as conn:
            conn.execute("DELETE FROM vybe_label_saves WHERE player_id = %s", (player,))
