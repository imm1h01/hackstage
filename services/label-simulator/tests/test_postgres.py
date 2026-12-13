import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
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


def test_vercel_uses_persistent_storage_across_invocations(monkeypatch, tmp_path):
    dsn = os.environ.get("TEST_SIMULATOR_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_SIMULATOR_DATABASE_URL to a disposable PostgreSQL database.")

    player = uuid4().hex * 2
    gateway = {"X-Vybe-Gateway": "test-token", "X-Vybe-Player": player}
    local_saves = tmp_path / "saves"
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("LABEL_SIMULATOR_TOKEN", " test-token ")
    monkeypatch.setenv("VYBE_SIMULATOR_DATA_DIR", str(local_saves))
    monkeypatch.setenv("VYBE_SIMULATOR_DATABASE_URL", " ")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(create_app()) as client:
        assert client.get("/api/label", headers=gateway).status_code == 503

    monkeypatch.setenv("DATABASE_URL", dsn)
    try:
        with TestClient(create_app()) as client:
            assert client.get("/api/label").status_code == 401
            artists = client.get("/api/artists")
            assert artists.status_code == 200
            artist_id = artists.json()[0]["id"]
            signed = client.post("/api/label/sign", json={"artist_id": artist_id}, headers=gateway)
            assert signed.status_code == 200

        with TestClient(create_app()) as client:
            saved = client.get("/api/label", headers=gateway)
            assert saved.status_code == 200
            assert [artist["id"] for artist in saved.json()["signed_artists"]] == [artist_id]
            assert client.get("/api/arena", headers=gateway).status_code == 404
        assert not local_saves.exists()
    finally:
        with psycopg.connect(dsn) as conn:
            conn.execute("DELETE FROM vybe_label_saves WHERE player_id = %s", (player,))
