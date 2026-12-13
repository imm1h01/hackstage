import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.main import create_app


def vercel_environment(monkeypatch, tmp_path):
    local_saves = tmp_path / "saves"
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("LABEL_SIMULATOR_TOKEN", " test-token ")
    monkeypatch.setenv("VYBE_SIMULATOR_DATA_DIR", str(local_saves))
    monkeypatch.delenv("VYBE_SIMULATOR_FIREBASE_CREDENTIALS", raising=False)
    monkeypatch.delenv("VYBE_SIMULATOR_FIREBASE_DATABASE_URL", raising=False)
    monkeypatch.delenv("VYBE_CHARTS_FIREBASE_CREDENTIALS", raising=False)
    return local_saves


def gateway_headers(player=None):
    return {"X-Vybe-Gateway": "test-token", "X-Vybe-Player": player or uuid4().hex * 2}


def test_missing_firebase_configuration_does_not_use_local_storage(monkeypatch, tmp_path):
    local_saves = vercel_environment(monkeypatch, tmp_path)
    with TestClient(create_app()) as client:
        response = client.get("/api/label", headers=gateway_headers())
        assert response.status_code == 503
        assert "VYBE_SIMULATOR_FIREBASE_CREDENTIALS" in response.json()["detail"]
    assert not local_saves.exists()


def test_missing_settings_are_named_and_the_chart_key_is_accepted(monkeypatch, tmp_path):
    vercel_environment(monkeypatch, tmp_path)
    monkeypatch.delenv("NEXT_PUBLIC_FIREBASE_DATABASE_URL", raising=False)
    with TestClient(create_app()) as client:
        detail = client.get("/api/label", headers=gateway_headers()).json()["detail"]
    assert "NEXT_PUBLIC_FIREBASE_DATABASE_URL" in detail and "label-simulator" in detail
    # The chart collector's key is used when the simulator has none of its own; this one is not a valid key.
    monkeypatch.setenv("NEXT_PUBLIC_FIREBASE_DATABASE_URL", "https://demo-vybe.firebaseio.com")
    monkeypatch.setenv("VYBE_CHARTS_FIREBASE_CREDENTIALS", "{}")
    with TestClient(create_app()) as client:
        response = client.get("/api/label", headers=gateway_headers())
    assert response.status_code == 503
    assert response.json()["detail"] == "Label Simulator Firebase configuration is invalid."


def test_vercel_firebase_persistence_and_concurrent_campaigns(monkeypatch, tmp_path):
    emulator = os.environ.get("TEST_SIMULATOR_FIREBASE_EMULATOR_HOST")
    if not emulator:
        pytest.skip("Set TEST_SIMULATOR_FIREBASE_EMULATOR_HOST to a local RTDB emulator.")
    assert urlsplit(f"http://{emulator}").hostname in {"127.0.0.1", "localhost"}
    local_saves = vercel_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("FIREBASE_DATABASE_EMULATOR_HOST", emulator)
    namespace = "demo-vybe-simulator"
    database_url = f"http://{emulator}"
    owner = {"Authorization": "Bearer owner"}
    config = {"ns": namespace}
    rules = Path(__file__).resolve().parents[3] / "database.rules.json"
    httpx.put(f"{database_url}/.settings/rules.json", params=config, headers=owner, content=rules.read_bytes()).raise_for_status()
    monkeypatch.setenv("NEXT_PUBLIC_FIREBASE_DATABASE_URL", f"https://{namespace}.firebaseio.com")
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    )
    monkeypatch.setenv("VYBE_SIMULATOR_FIREBASE_CREDENTIALS", json.dumps({
        "type": "service_account", "project_id": namespace, "private_key": private_key.decode(),
        "client_email": f"simulator@{namespace}.iam.gserviceaccount.com", "token_uri": "https://oauth2.googleapis.com/token",
    }))

    gateway = gateway_headers()
    player = gateway["X-Vybe-Player"]
    saved_url = f"{database_url}/labelSimulator/production/{player}.json"
    try:
        with TestClient(create_app()) as client:
            assert client.get("/api/label").status_code == 401
            artists = client.get("/api/artists")
            assert artists.status_code == 200
            artist_id = artists.json()[0]["id"]
            signed = client.post("/api/label/sign", json={"artist_id": artist_id}, headers=gateway)
            assert signed.status_code == 200, signed.json()

            plan = {"artist_id": artist_id, "social_media": 1_000, "weeks": 2, "seed": 42}
            with ThreadPoolExecutor(max_workers=2) as pool:
                responses = list(pool.map(lambda _: client.post("/api/campaigns/schedule", json=plan, headers=gateway), range(2)))
            assert sorted(response.status_code for response in responses) == [200, 409]
            assert client.get("/api/arena", headers=gateway).status_code == 404

        with TestClient(create_app()) as client:
            saved = client.get("/api/label", headers=gateway)
            assert saved.status_code == 200
            assert [artist["id"] for artist in saved.json()["signed_artists"]] == [artist_id]
            assert len(saved.json()["active_campaigns"]) == 1
            assert client.get("/api/label", headers=gateway_headers()).json()["signed_artists"] == []

        monkeypatch.setenv("VERCEL_ENV", "preview")
        with TestClient(create_app()) as client:
            assert client.get("/api/label", headers=gateway).json()["signed_artists"] == []

        assert httpx.get(saved_url, params=config).status_code == 401
        preview_identity = {**config, "auth_variable_override": json.dumps({"uid": "vybe-label-simulator-preview"})}
        assert httpx.get(saved_url, params=preview_identity, headers=owner).status_code == 401
        assert isinstance(httpx.get(saved_url, params=config, headers=owner).json(), str)
        assert not local_saves.exists()
    finally:
        httpx.delete(saved_url, params=config, headers=owner).raise_for_status()
