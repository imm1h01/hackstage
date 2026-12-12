import csv
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from scripts.generate_integration_kit import EXAMPLES, INTEGRATION, PREFIX, ROOT


@pytest.fixture
def dataset_client() -> Iterator[TestClient]:
    settings = Settings(dataset_dir=ROOT / "data/synthetic")
    with TestClient(create_app(settings)) as client:
        yield client


def test_artist_pagination_filtering_and_stable_ids(dataset_client: TestClient) -> None:
    first_page = dataset_client.get(f"{PREFIX}/artists", params={"limit": 1})
    second_page = dataset_client.get(f"{PREFIX}/artists", params={"limit": 1, "offset": 1})
    assert first_page.status_code == second_page.status_code == 200
    assert first_page.json()["total"] == 120
    first = first_page.json()["items"][0]
    assert first["artist_id"] == "vybe-001"
    assert second_page.json()["items"][0]["artist_id"] == "vybe-002"
    filtered = dataset_client.get(
        f"{PREFIX}/artists",
        params={
            "genre": first["genre"].lower(),
            "country": first["country"].lower(),
            "q": first["name"].lower(),
        },
    ).json()
    assert filtered["total"] == 1
    assert filtered["items"] == [first]
    assert dataset_client.get(f"{PREFIX}/artists?limit=0").status_code == 422


def test_artist_profile_and_history(dataset_client: TestClient) -> None:
    path = f"{PREFIX}/artists/vybe-001"
    response = dataset_client.get(path)
    assert response.status_code == 200
    assert response.json()["provenance"]["source"] == "synthetic"
    assert set(response.json()["artist"]) == {"artist_id", "name", "genre", "country"}
    assert dataset_client.get(f"{PREFIX}/artists/vybe-999").status_code == 404

    history = dataset_client.get(
        f"{path}/history",
        params={"start_date": "2025-01-03", "end_date": "2025-01-05", "limit": 2, "offset": 1},
    )
    assert history.status_code == 200
    assert history.json()["total"] == 3
    assert [row["date"] for row in history.json()["items"]] == ["2025-01-04", "2025-01-05"]
    assert dataset_client.get(f"{path}/history").json()["total"] == 180
    assert dataset_client.get(f"{path}/history?start_date=invalid").status_code == 422
    assert (
        dataset_client.get(f"{path}/history?start_date=2025-01-05&end_date=2025-01-03").status_code
        == 400
    )


def test_summary_and_system_availability(dataset_client: TestClient) -> None:
    summary = dataset_client.get(f"{PREFIX}/dataset/summary").json()
    assert (summary["artist_count"], summary["observation_count"]) == (120, 21_600)
    assert (summary["days_per_artist"], summary["profile_count"]) == (180, 8)
    assert summary["provenance"]["source"] == "synthetic"
    system = dataset_client.get(f"{PREFIX}/system/info").json()
    assert system["data_mode"] == "synthetic"
    assert system["modules"] == ["artist_dataset"]


def test_missing_dataset_preserves_system_and_returns_service_unavailable(
    client: TestClient,
) -> None:
    assert client.get(f"{PREFIX}/health").status_code == 200
    assert client.get(f"{PREFIX}/system/info").json()["data_mode"] == "not_configured"
    for path in ("/artists", "/exports/artists.json", "/exports/metrics.csv"):
        response = client.get(f"{PREFIX}{path}")
        assert response.status_code == 503
        assert response.json() == {"detail": "Synthetic dataset is not configured"}


def test_public_exports_include_provenance_without_evaluation_labels(
    dataset_client: TestClient,
) -> None:
    artists = dataset_client.get(f"{PREFIX}/exports/artists.json")
    assert artists.status_code == 200
    assert artists.json()["provenance"]["source"] == "synthetic"
    roster = artists.json()["artists"]
    assert len(roster) == len({artist["artist_id"] for artist in roster}) == 120
    assert all(set(artist) == {"artist_id", "name", "genre", "country"} for artist in roster)

    metrics = dataset_client.get(f"{PREFIX}/exports/metrics.csv")
    assert metrics.status_code == 200
    assert metrics.headers["content-type"].startswith("text/csv")
    rows = csv.DictReader(metrics.text.splitlines())
    assert rows.fieldnames == [
        "artist_id",
        "date",
        "streams",
        "listeners",
        "saves",
        "source",
        "dataset_id",
        "generator_version",
    ]
    materialized = list(rows)
    assert len(materialized) == 21_600
    assert {row["source"] for row in materialized} == {"synthetic"}
    assert {row["dataset_id"] for row in materialized} == {
        artists.json()["provenance"]["dataset_id"]
    }
    history = dataset_client.get(f"{PREFIX}/artists/vybe-001/history?limit=1").json()["items"][0]
    assert all(materialized[0][field] == str(value) for field, value in history.items())


@pytest.mark.parametrize(("filename", "route"), EXAMPLES.items())
def test_frontend_examples_match_responses(
    dataset_client: TestClient, filename: str, route: str
) -> None:
    response = dataset_client.get(route)
    assert response.status_code == 200
    json.dumps(response.json(), allow_nan=False)
    assert (
        json.loads((INTEGRATION / "examples" / filename).read_text(encoding="utf-8"))
        == response.json()
    )


def test_openapi_snapshot(dataset_client: TestClient) -> None:
    spec = dataset_client.get("/openapi.json").json()
    assert spec == json.loads((INTEGRATION / "openapi.json").read_text(encoding="utf-8"))
    csv_response = spec["paths"][f"{PREFIX}/exports/metrics.csv"]["get"]["responses"]["200"]
    assert set(csv_response["content"]) == {"text/csv"}
    assert not (
        {"Manifest", "Evaluation", "EvaluationLabel"} & spec["components"]["schemas"].keys()
    )


def test_api_serves_public_data_without_private_labels(tmp_path: Path) -> None:
    directory = tmp_path / "public-only"
    directory.mkdir()
    for filename in ("manifest.json", "artists.json", "metrics.parquet"):
        (directory / filename).write_bytes((ROOT / "data/synthetic" / filename).read_bytes())
    with TestClient(create_app(Settings(dataset_dir=directory))) as client:
        assert client.get(f"{PREFIX}/artists").json()["total"] == 120
