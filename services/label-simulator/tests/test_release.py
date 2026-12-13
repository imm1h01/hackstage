import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def audit_catalog(tmp_path):
    source = Path(__file__).resolve().parents[1] / "data" / "artists.json"
    artist = json.loads(source.read_text(encoding="utf-8"))[0]
    # Isolate campaign spending from the signing deduction in this test fixture.
    artist["signing_cost"] = 0
    target = tmp_path / "artists.json"
    target.write_text(json.dumps([artist]), encoding="utf-8")
    return target, artist["id"]


def test_campaign_charges_once_and_survives_restart(tmp_path, audit_catalog):
    catalog, artist_id = audit_catalog
    save = tmp_path / "label.json"
    plan = {
        "artist_id": artist_id,
        "social_media": 20_000,
        "weeks": 2,
        "seed": 42,
        "objective": "Launch a fictional single",
        "concept": "Studio diary",
    }

    with TestClient(create_app(state_path=save, artists_path=catalog)) as client:
        initial = client.get("/api/label").json()
        assert initial["available_budget"] == 100_000
        assert client.post("/api/label/sign", json={"artist_id": artist_id}).status_code == 200
        assert client.post("/api/label/sign", json={"artist_id": artist_id}).status_code == 400
        assert client.post("/api/campaigns/schedule", json={**plan, "weeks": 0}).status_code == 422
        assert client.get("/api/label").json()["available_budget"] == 100_000

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: client.post("/api/campaigns/schedule", json=plan), range(2)))
        assert sorted(response.status_code for response in responses) == [200, 409]
        scheduled = client.get("/api/label").json()
        assert scheduled["available_budget"] == 80_000
        assert scheduled["total_expenses"] == 20_000
        assert len(scheduled["active_campaigns"]) == 1
        rejected = client.post("/api/campaigns/schedule", json={**plan, "social_media": 90_000})
        assert rejected.status_code == 400
        assert rejected.json()["detail"] == "Insufficient campaign budget"
        assert client.get("/api/label").json() == scheduled

        week1 = client.post("/api/game/advance", json={"expected_week": 1})
        assert week1.status_code == 200
        assert client.post("/api/game/advance", json={"expected_week": 1}).status_code == 409
        assert client.get("/api/label").json() == week1.json()["label"]
        week2 = client.post("/api/game/advance", json={"expected_week": 2})
        assert week2.status_code == 200

    with TestClient(create_app(state_path=save, artists_path=catalog)) as restarted:
        settled = restarted.get("/api/label").json()
        [campaign] = restarted.get("/api/campaigns/history").json()
        assert not settled["active_campaigns"]
        assert settled["total_expenses"] == 20_000
        assert settled["available_budget"] == 80_000 + campaign["total_revenue"]
        assert campaign["allocation"]["objective"] == plan["objective"]
        assert campaign["allocation"]["concept"] == plan["concept"]
        assert campaign["investment"] == 20_000
        assert len(campaign["weekly_results"]) == 2


def test_gateway_isolates_label_saves(tmp_path, monkeypatch, audit_catalog):
    catalog, artist_id = audit_catalog
    for key in ("VERCEL", "VYBE_SIMULATOR_FIREBASE_CREDENTIALS", "VYBE_SIMULATOR_FIREBASE_DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LABEL_SIMULATOR_TOKEN", "test-token")
    monkeypatch.setenv("VYBE_SIMULATOR_DATA_DIR", str(tmp_path / "saves"))
    with TestClient(create_app(artists_path=catalog)) as client:
        assert client.get("/api/label").status_code == 401
        manager = {"X-Vybe-Gateway": "test-token", "X-Vybe-Player": "a" * 64}
        assert client.post("/api/label/sign", headers=manager, json={"artist_id": artist_id}).status_code == 200
        assert len(client.get("/api/label", headers=manager).json()["signed_artists"]) == 1
        other = {**manager, "X-Vybe-Player": "b" * 64}
        assert client.get("/api/label", headers=other).json()["signed_artists"] == []
