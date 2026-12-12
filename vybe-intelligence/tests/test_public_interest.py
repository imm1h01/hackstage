"""Pageview routes and benchmark. Temporary snapshots here are parser fixtures, not observations."""

from datetime import date, timedelta
from pathlib import Path

import httpx
import polars as pl
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.data.pageviews import (
    DEFAULT_DIR,
    LICENSE,
    METRIC,
    SCHEMA,
    SCHEMA_VERSION,
    load_snapshot,
    write_snapshot,
)
from app.data.wikidata import wikidata_artist_id
from app.main import create_app
from scripts.benchmark_public_interest import evaluate_cell, origin_positions
from scripts.collect_pageviews import Client, fetch_article

ARTIST = wikidata_artist_id("Q34424")
PREFIX = "/api/v1/intelligence/real"
BASE = f"{PREFIX}/artists/{ARTIST}/public-interest"
START = date(2025, 1, 1)
DAYS = 180


def write_fixture(directory: Path, *, poison_after: date | None = None) -> Path:
    rows = []
    for index in range(DAYS):
        day = START + timedelta(days=index)
        if index == 100:
            continue  # an unreported day must stay null
        poisoned = poison_after is not None and day > poison_after
        rows.append((ARTIST, day, 999999 if poisoned else 500 + 30 * (index % 7) + index))
    write_snapshot(
        directory,
        pl.DataFrame(rows, schema=SCHEMA, orient="row"),
        {
            "schema_version": SCHEMA_VERSION,
            "metric": METRIC,
            "source": "Test fixture",
            "license": LICENSE,
            "project": "en.wikipedia",
            "access": "all-access",
            "agent": "user",
            "collected_at": "2025-07-01T00:00:00+00:00",
            "period": {"start": str(START), "end": str(START + timedelta(days=DAYS - 1))},
            "artists": [
                {
                    "artist_id": ARTIST,
                    "title": "Shakira",
                    "status": "observed",
                    "observed_days": len(rows),
                }
            ],
        },
    )
    return directory


def client_for(directory: Path) -> TestClient:
    return TestClient(create_app(Settings.model_construct(public_interest_dir=directory)))


def test_history_keeps_gaps_and_cutoff(tmp_path: Path) -> None:
    with client_for(write_fixture(tmp_path)) as client:
        body = client.get(f"{BASE}?as_of=2025-04-20&limit=180").json()
        by_day = {item["date"]: item[METRIC] for item in body["items"]}
        assert body["total"] == len(by_day) == 110
        assert max(by_day) == "2025-04-20"
        assert by_day["2025-04-11"] is None
        assert body["provenance"]["license"] == "CC0-1.0"
        profile = client.get(f"{PREFIX}/artists/{ARTIST}").json()
        assert profile["capabilities"]["public_interest_forecasting"]["status"] == "available"
        # Pageviews never become streaming history.
        assert profile["historical_data_available"] is False
        assert client.get(f"{PREFIX}/artists/{ARTIST}/forecast").json()["points"] == []


@pytest.mark.parametrize("horizon", [7, 14, 30])
def test_forecast_ignores_the_future(tmp_path: Path, horizon: int) -> None:
    url = f"{BASE}/forecast?as_of=2025-05-01&horizon_days={horizon}"
    with client_for(write_fixture(tmp_path / "a")) as client:
        first = client.get(url).json()
    with client_for(write_fixture(tmp_path / "b", poison_after=date(2025, 5, 1))) as client:
        second = client.get(url).json()
    assert len(first["points"]) == horizon
    assert first["points"] == second["points"]
    assert first["points"][0]["date"] == "2025-05-02"
    assert first["points"][0]["lower_bound"] is None


def test_unavailable_states(tmp_path: Path) -> None:
    with client_for(write_fixture(tmp_path)) as client:
        for cutoff, reason in (
            ("2025-01-10", "insufficient_history"),
            ("2024-01-01", "no_observations_at_cutoff"),
            ("9999-12-31", "cutoff_outside_observed_period"),
        ):
            body = client.get(f"{BASE}/forecast?as_of={cutoff}").json()
            assert body["availability"]["reason"] == reason
        intelligence = client.get(f"{BASE}/intelligence").json()
        assert intelligence["capabilities"]["momentum"]["status"] == "available"
        assert intelligence["capabilities"]["lifecycle"]["status"] == "unavailable"
    views = tmp_path / "views.parquet"
    views.write_bytes(views.read_bytes() + b"x")
    with client_for(tmp_path) as client:
        assert client.get(f"{PREFIX}/public-interest/coverage").json()["status"] == "not_available"


def test_collector_retries_and_keeps_gaps(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("scripts.collect_pageviews.time.sleep", lambda _: None)
    responses = [
        (429, {}),
        (200, {"items": [{"timestamp": "2025010100", "views": 0}]}),
        (404, {}),
    ]

    def fake(self: httpx.Client, url: str, **_: object) -> httpx.Response:
        status, payload = responses.pop(0)
        return httpx.Response(status, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.Client, "get", fake)
    client = Client("test")
    status, days = fetch_article(client, "A/B", START, START + timedelta(1), tmp_path / "a.json")
    assert (status, days, client.requests) == ("observed", {START: 0}, 2)
    cached = fetch_article(client, "A/B", START, START + timedelta(1), tmp_path / "a.json")
    assert cached == (status, days) and client.requests == 2
    missing = fetch_article(client, "None", START, START, tmp_path / "b.json")
    assert missing == ("no_pageview_data", {})


def test_origins_and_zero_denominators(tmp_path: Path) -> None:
    assert origin_positions(180, 7)[-1] == 172
    assert origin_positions(180, 30) == [59, 89, 119, 149]
    snapshot = load_snapshot(write_fixture(tmp_path))
    zeros = snapshot.views.with_columns(
        pl.when(pl.col("date") > date(2025, 4, 1)).then(0).otherwise(pl.col(METRIC)).alias(METRIC)
    )
    write_snapshot(tmp_path, zeros, snapshot.manifest)
    artist = [{"artist_id": ARTIST, "artist_name": "Fixture"}]
    cell = evaluate_cell(artist, load_snapshot(tmp_path), 7)
    assert cell["zero_actual_paths"] > 0
    assert cell["models"]["naive"]["mae"] is not None


def test_committed_snapshot_is_complete_and_verified() -> None:
    snapshot = load_snapshot(DEFAULT_DIR)
    assert len(snapshot.articles) == 100
    assert snapshot.views.height > 17000
