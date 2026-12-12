import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.generate_integration_kit import INTEGRATION, LIFECYCLE_EXAMPLES, PREFIX, ROOT


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    settings = Settings.model_construct(dataset_dir=ROOT / "data/synthetic", telemetry_enabled=True)
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.mark.parametrize(("filename", "route"), LIFECYCLE_EXAMPLES.items())
def test_snapshot_matches_live_contract(api: TestClient, filename: str, route: str) -> None:
    response = api.get(route)
    assert response.status_code == 200
    expected = json.loads((INTEGRATION / "examples" / filename).read_bytes())
    assert response.json() == expected


def test_history_matches_separately_calculated_cutoffs(api: TestClient) -> None:
    path = f"{PREFIX}/artists/vybe-010/lifecycle"
    history = api.get(
        f"{path}/history?start_date=2024-12-30&end_date=2025-04-04&interval_days=16"
    ).json()
    assert history["analysis_mode"] == "point_in_time"
    for point in history["points"]:
        actual = api.get(path, params={"as_of": point["date"]}).json()
        assert {field: actual[field] for field in point} == point
    response = api.get(path, params={"as_of": "2027-01-01"})
    assert response.json()["current_state"] == "insufficient_data"
    assert response.json()["data_quality"]["missing"] == 30


def test_modes_limits_unsupported_inputs_and_telemetry(api: TestClient) -> None:
    artist = f"{PREFIX}/artists/vybe-010"
    assert (
        api.get(f"{artist}/lifecycle?metric=listeners").json()["metric_unit"] == "listeners_per_day"
    )
    assert api.get(f"{artist}/lifecycle?metric=saves").status_code == 422
    assert api.get(f"{artist}/lifecycle?window_days=23").status_code == 422
    assert api.get(f"{artist}/lifecycle?as_of=2025-02-31").status_code == 422
    assert api.get(f"{artist}/change-points?analysis_mode=retro").status_code == 422
    retrospective = api.get(f"{artist}/change-points?analysis_mode=retrospective&as_of=2025-04-18")
    assert retrospective.status_code == 200
    assert retrospective.json()["analysis_mode"] == "retrospective"
    assert all(
        point["detection_date"] == "2025-04-18" for point in retrospective.json()["change_points"]
    )
    assert (
        api.get(f"{artist}/lifecycle/history?start_date=2025-01-01&end_date=2025-08-01").status_code
        == 400
    )
    assert (
        api.get(f"{PREFIX}/lifecycle/transitions?as_of=2025-04-17&end_date=2025-04-18").status_code
        == 400
    )
    assert api.get(f"{PREFIX}/artists/vybe-999/lifecycle").status_code == 404
    telemetry = api.get(f"{PREFIX}/telemetry/summary").json()
    assert telemetry["caches"]["lifecycle"]["hits"] > 0
    assert telemetry["operations"]["lifecycle_change_points"]["count"] > 0
    assert telemetry["lifecycle_outcomes"]["unavailable"] > 0


def test_filtered_discovery_and_feed_pagination(api: TestClient) -> None:
    query = {"country": "br", "limit": 1}
    path = f"{PREFIX}/lifecycle/summary"
    first = api.get(path, params=query).json()
    second = api.get(path, params=query | {"offset": 1}).json()
    assert first["total_matching"] > 0
    assert first["counts"] == second["counts"]
    assert sum(first["counts"].values()) == first["total_matching"]
    assert sum(first["percentages"].values()) == pytest.approx(100)
    feed = api.get(f"{PREFIX}/lifecycle/transitions?limit=3").json()
    next_page = api.get(f"{PREFIX}/lifecycle/transitions?limit=3&offset=3").json()
    assert feed["total"] == next_page["total"]
    assert not {
        row["transition"]["id"] + row["artist"]["artist_id"] for row in feed["items"]
    }.intersection(
        row["transition"]["id"] + row["artist"]["artist_id"] for row in next_page["items"]
    )
    dates = [row["transition"]["confirmation_date"] for row in feed["items"] + next_page["items"]]
    assert dates == sorted(dates, reverse=True)


def test_no_private_evaluation_file_required(tmp_path: Path) -> None:
    source = ROOT / "data/synthetic"
    for filename in ("manifest.json", "artists.json", "metrics.parquet"):
        (tmp_path / filename).write_bytes((source / filename).read_bytes())
    with TestClient(create_app(Settings(dataset_dir=tmp_path))) as client:
        response = client.get(f"{PREFIX}/artists/vybe-001/lifecycle")
    assert response.status_code == 200
    assert response.json()["data_source"] == "synthetic"
    json.dumps(response.json(), allow_nan=False)
