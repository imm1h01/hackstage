from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.generate_integration_kit import PREFIX, ROOT


@pytest.mark.parametrize("days", [7, 14, 30, 60, 90])
def test_window_query_and_exact_historical_bounds(days: int) -> None:
    with TestClient(create_app(Settings(dataset_dir=ROOT / "data/synthetic"))) as client:
        response = client.get(
            f"{PREFIX}/artists/vybe-001/trend-dna",
            params={"window_days": days, "as_of": "2025-03-31"},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["window_days"] == days
    assert body["as_of"] == body["analysis_end_date"] == "2025-03-31"
    assert body["data_quality"]["observed_days"] == days
    assert all(feature["window_days"] == days for feature in body["features"])


def test_feature_routes_errors_and_missing_context() -> None:
    path = f"{PREFIX}/artists/vybe-001/features"
    with TestClient(create_app(Settings(dataset_dir=ROOT / "data/synthetic"))) as client:
        for query in ("window_days=15", "as_of=2025-02-31", "as_of=20250101"):
            assert client.get(f"{path}?{query}").status_code == 422
        assert client.get(f"{PREFIX}/artists/vybe-999/trend-dna").status_code == 404
        response = client.get(path).json()
        assert response["window_days"] == 30
        assert response["data_source"] == "synthetic"
        features = {feature["name"]: feature for feature in response["features"]}
        assert (
            features["cross_platform_spread"]["unavailable_reason"] == "missing_comparable_channels"
        )
        assert features["saturation_risk"]["score_direction"] == "higher_is_riskier"
        assert features["market_fit"]["raw_value"] is None
        earlier = client.get(f"{path}?as_of=2024-12-01").json()
        assert earlier["data_quality"]["status"] == "unavailable"
        assert all(feature["score"] is None for feature in earlier["features"])
        later = client.get(f"{path}?as_of=2025-07-02").json()
        assert later["as_of"] == "2025-07-02"
        assert later["data_quality"]["missing_days"] == 3


def test_feature_summary_filters_and_pages() -> None:
    with TestClient(create_app(Settings(dataset_dir=ROOT / "data/synthetic"))) as client:
        artists = client.get(f"{PREFIX}/artists?genre=indie&country=us&limit=120").json()
        first = client.get(f"{PREFIX}/features/summary?genre=indie&market=us&limit=1").json()
        second = client.get(
            f"{PREFIX}/features/summary?genre=indie&market=us&limit=1&offset=1"
        ).json()
        assert client.get(f"{PREFIX}/features/summary?limit=51").status_code == 422
    assert first["total"] == second["total"] == artists["total"]
    assert [first["items"][0]["artist_id"], second["items"][0]["artist_id"]] == [
        artist["artist_id"] for artist in artists["items"][:2]
    ]


def test_api_can_calculate_with_only_public_artifacts(tmp_path: Path) -> None:
    dataset = ROOT / "data/synthetic"
    for filename in ("manifest.json", "artists.json", "metrics.parquet"):
        (tmp_path / filename).write_bytes((dataset / filename).read_bytes())

    path = f"{PREFIX}/artists/vybe-001"
    with TestClient(create_app(Settings(dataset_dir=tmp_path))) as client:
        profile = client.get(f"{path}/trend-dna").json()
        features = client.get(f"{path}/features").json()
        signals = client.get(f"{path}/signals").json()
        events = client.get(f"{path}/anomalies").json()["anomalies"]
        assert features["features"] == profile["features"]
        assert signals["signals"] == profile["signals"]
        assert all(event["provenance"]["source"] == "synthetic" for event in events)
        assert list(events) == sorted(events, key=lambda event: event["date"])


def test_definitions_available_without_dataset(client: TestClient) -> None:
    assert len(client.get(f"{PREFIX}/features/definitions").json()["definitions"]) == 12
    assert client.get(f"{PREFIX}/artists/vybe-001/features").status_code == 503
