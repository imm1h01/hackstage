"""Real-artist routes over a parser fixture export. No value here is collected data."""

import json
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.data.wikidata import WikidataSearch, wikidata_artist_id
from app.dataset import sha256
from app.main import create_app
from scripts.benchmark_real_artists import execute, load_roster
from vybe_collector.contract import DEFINITIONS, ImportSpec
from vybe_collector.export import export_dataset, load_real_dataset
from vybe_collector.importer import collect

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "synthetic"
ROSTER = ROOT / "benchmarks" / "real_artists_100.json"
PREFIX = "/api/v1/intelligence"
START = date(2025, 1, 1)
DAYS = 180


def build_export(
    root: Path, *, handoff: bool = True, forecasting: bool = True, poison_after: date | None = None
) -> Path:
    rows = ["Date,Streams"]
    for index in range(DAYS):
        day = START + timedelta(days=index)
        # Day 100 is left missing on purpose so gaps stay null.
        if index != 100:
            poisoned = poison_after is not None and day > poison_after
            rows.append(f"{day},{999999 if poisoned else 1000 + 20 * (index % 7) + index}")
    root.mkdir(parents=True, exist_ok=True)
    (root / "source.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    spec = {
        "collected_at": "2025-07-01T12:00:00Z",
        "period": {"start": str(START), "end": str(START + timedelta(days=DAYS - 1))},
        "artists": {
            "a": {
                "name": "Fixture artist",
                "anchor": "wikidata",
                "identities": {"wikidata": "Q34424"},
            }
        },
        "sources": {
            "label": {
                "kind": "label_csv",
                "original_provider": "Test fixture",
                "timezone": "UTC",
                "channel": "spotify",
                "scope": "fixture",
                "permission": {
                    "reference": "fixture",
                    "retention_terms": "temporary test files",
                    "storage": True,
                    "handoff": handoff,
                    "descriptive": True,
                    "forecasting": forecasting,
                    "model_training": False,
                },
            }
        },
        "inputs": [
            {
                "file": "source.csv",
                "source": "label",
                "artist": "a",
                "date_column": "Date",
                "metrics": {"streams": {"column": "Streams", "definition": DEFINITIONS["streams"]}},
            }
        ],
    }
    collection = collect(ImportSpec.model_validate_json(json.dumps(spec)), root)
    export_dataset(collection, root / "bundle")
    return root / "bundle"


def client_for(dataset: Path | None) -> TestClient:
    return TestClient(
        create_app(Settings.model_construct(dataset_dir=DATA, real_dataset_dir=dataset))
    )


@pytest.fixture(scope="module")
def bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_export(tmp_path_factory.mktemp("real"))


@pytest.fixture(scope="module")
def api(bundle: Path) -> Iterator[TestClient]:
    with client_for(bundle) as client:
        yield client


def artist_id(bundle: Path) -> str:
    return load_real_dataset(bundle).artists[0].artist_id


def test_import_links_to_roster_identity(api: TestClient, bundle: Path) -> None:
    found = api.get(f"{PREFIX}/real/artists/search?q=Fixture&live=false").json()
    assert [item["artist"]["artist_id"] for item in found["items"]] == [artist_id(bundle)]
    profile = found["items"][0]
    assert profile["historical_data_available"] is True
    assert profile["capabilities"]["streams_forecasting"]["status"] == "available"
    assert profile["capabilities"]["listeners_forecasting"]["status"] == "unavailable"
    assert profile["capabilities"]["lifecycle"]["reason"] == "real_data_method_unvalidated"
    # The roster entry for the same Wikidata item is replaced by the imported identity.
    old = wikidata_artist_id("Q34424")
    assert old == artist_id(bundle)
    coverage = api.get(f"{PREFIX}/real/dataset/coverage").json()["dataset"]
    assert coverage["status"] == "available"
    assert (coverage["imported_artists"], coverage["exposed_artist_days"]) == (1, DAYS - 1)


def test_history_keeps_gaps_and_respects_cutoff(api: TestClient, bundle: Path) -> None:
    url = f"{PREFIX}/real/artists/{artist_id(bundle)}/history"
    page = api.get(f"{url}?as_of=2025-04-11&limit=180").json()
    assert page["total"] == len(page["items"]) == 100
    assert max(item["date"] for item in page["items"]) <= "2025-04-11"
    assert "2025-04-11" not in {item["date"] for item in page["items"]}
    assert all(item["listeners"] is None for item in page["items"])


def test_forecast_is_local_and_uses_only_the_prefix(
    api: TestClient, bundle: Path, tmp_path: Path
) -> None:
    url = f"{PREFIX}/real/artists/{artist_id(bundle)}/forecast"
    result = api.get(f"{url}?as_of=2025-05-01&horizon_days=7").json()
    assert result["availability"]["status"] == "available"
    assert result["model"] in {"ets", "seasonal_naive", "moving_average", "naive"}
    assert [point["date"] for point in result["points"]][0] == "2025-05-02"
    assert len(result["points"]) == 7
    assert all(point["lower_bound"] is None for point in result["points"])
    assert result["prediction_interval_reason"] == "no_real_data_calibration"
    # Observations after the cutoff do not change the forecast.
    poisoned = build_export(tmp_path / "poisoned", poison_after=date(2025, 5, 1))
    with client_for(poisoned) as client:
        again = client.get(f"{url}?as_of=2025-05-01&horizon_days=7").json()
    assert again["points"] == result["points"]


def test_unavailable_states_are_explicit(api: TestClient, bundle: Path) -> None:
    base = f"{PREFIX}/real/artists/{artist_id(bundle)}"
    listeners = api.get(f"{base}/forecast?metric=listeners").json()
    assert listeners["availability"]["status"] == "unavailable"
    assert listeners["points"] == []
    early = api.get(f"{base}/forecast?as_of=2025-01-05").json()
    assert early["availability"]["reason"] == "insufficient_history"
    trend = api.get(f"{base}/intelligence?window_days=30").json()["trend"]
    assert trend["source"] == "derived" and trend["observed_stream_days"] == 30
    assert api.get(f"{PREFIX}/real/artists/vybe-001").status_code == 422
    assert api.get(f"{PREFIX}/real/artists/vybe-real-{'0' * 32}").status_code == 404


def test_permissions_are_enforced(tmp_path: Path) -> None:
    with client_for(build_export(tmp_path / "private", handoff=False)) as client:
        status = client.get(f"{PREFIX}/real/dataset/coverage").json()["dataset"]
        assert (status["status"], status["imported_artists"]) == ("rejected", 0)
    bundle = build_export(tmp_path / "descriptive", forecasting=False)
    with client_for(bundle) as client:
        url = f"{PREFIX}/real/artists/{artist_id(bundle)}"
        assert client.get(f"{url}/history").json()["total"] > 0
        forecast = client.get(f"{url}/forecast").json()
        assert forecast["availability"]["reason"] == "forecasting_not_authorized_or_metric_missing"


def test_tampered_export_is_rejected(tmp_path: Path) -> None:
    bundle = build_export(tmp_path)
    (bundle / "artists.json").write_text("[]", encoding="utf-8")
    with client_for(bundle) as client:
        status = client.get(f"{PREFIX}/real/dataset/coverage").json()["dataset"]
        assert status["status"] == "rejected"


def test_real_data_does_not_change_synthetic_responses(bundle: Path) -> None:
    routes = [
        f"{PREFIX}/artists?limit=3",
        f"{PREFIX}/rankings/breakout?limit=3",
        f"{PREFIX}/artists/vybe-001/forecast?horizon_days=14",
        f"{PREFIX}/dataset/summary",
    ]
    checksum = sha256(DATA / "metrics.parquet")
    with client_for(None) as plain, client_for(bundle) as with_real:
        for route in routes:
            assert plain.get(route).json() == with_real.get(route).json()
    assert sha256(DATA / "metrics.parquet") == checksum


def test_search_handles_provider_failures_and_ambiguity(monkeypatch: pytest.MonkeyPatch) -> None:
    def respond(status: int, payload: object) -> None:
        def fake(url: str, **_: object) -> httpx.Response:
            return httpx.Response(status, json=payload, request=httpx.Request("GET", url))

        monkeypatch.setattr(httpx, "get", fake)

    entries = [
        {"id": "Q1", "label": "Twin", "description": "British rock band"},
        {"id": "Q2", "label": "Twin", "description": "American rapper"},
        {"id": "Q3", "label": "Twin", "description": "album by a band"},
    ]
    respond(200, {"search": entries})
    provider = WikidataSearch("test")
    status, matches = provider.search("Twin", 5)
    assert status == "available"
    assert [item.provider_ids["wikidata"] for item in matches] == ["Q1", "Q2"]
    assert all(item.match_status == "candidate" for item in matches)
    assert provider.search("twin", 5)[0] == "available"  # cached
    assert provider.search("other", 5)[0] == "rate_limited"
    respond(500, {})
    assert WikidataSearch("test").search("Twin", 5) == ("unavailable", [])
    respond(429, {})
    assert WikidataSearch("test").search("Twin", 5) == ("rate_limited", [])


def test_benchmark_without_and_with_history(bundle: Path) -> None:
    roster = load_roster(ROSTER, 50, 50)
    empty = execute(roster, None, 180, (7,))
    cell = empty["cohorts"]["niche"]["streams"]["7"]
    assert empty["status"] == "no_evaluable_authorized_history"
    assert cell["successful_forecast_artists"] == 0
    assert cell["models"]["local_ets_with_fallback"]["wape"] is None
    result = execute(roster, load_real_dataset(bundle), 180, (7,))
    cell = result["cohorts"]["mainstream"]["streams"]["7"]
    assert cell["successful_forecast_artists"] == 1
    assert cell["models"]["local_ets_with_fallback"]["wape"] is not None
