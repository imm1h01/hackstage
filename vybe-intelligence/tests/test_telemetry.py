import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.telemetry import TelemetrySummary
from scripts.generate_integration_kit import INTEGRATION, PREFIX, ROOT


def test_telemetry_disabled_by_default(client: TestClient) -> None:
    response = client.get(f"{PREFIX}/telemetry/summary")
    assert response.status_code == 404


def test_telemetry_counts_errors_cache_and_uses_bounded_labels(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = Settings(dataset_dir=ROOT / "data/synthetic", telemetry_enabled=True)
    caplog.set_level("INFO", logger="app.core.telemetry")
    with TestClient(create_app(settings)) as client:
        for _ in range(2):
            assert (
                client.get(f"{PREFIX}/artists/vybe-001/breakout?window_days=30").status_code == 200
            )
        assert client.get(f"{PREFIX}/artists/vybe-999/breakout").status_code == 404
        assert client.get(f"{PREFIX}/no-such-route").status_code == 404
        route = f"{PREFIX}/telemetry/summary"
        first = TelemetrySummary.model_validate(client.get(route).json())
        second = TelemetrySummary.model_validate(client.get(route).json())
    assert first.request_count == second.request_count == 4
    assert first.error_count == 2 and first.error_rate == 0.5
    assert first.caches["breakout"].hits == first.caches["breakout"].misses == 1
    assert first.caches["breakout"].hit_rate == 0.5
    assert first.caches["trend_dna"].misses == first.operations["breakout_uncached"].count == 1
    assert first.dataset_status == "validated_public_snapshot"
    assert sorted(first.requests_by_route.values()) == [1, 3]
    assert all("vybe-" not in label and "?" not in label for label in first.requests_by_route)
    records = [
        json.loads(entry.message) for entry in caplog.records if entry.name == "app.core.telemetry"
    ]
    assert sorted(record["status"] for record in records) == [200, 200, 404, 404]


def test_registry_isolation_and_generated_example() -> None:
    settings = Settings(telemetry_enabled=True)
    with TestClient(create_app(settings)) as first, TestClient(create_app(settings)) as second:
        assert first.get(f"{PREFIX}/health").status_code == 200
        response = second.get(f"{PREFIX}/telemetry/summary").json()
        assert response["request_count"] == 0
        assert response["http_latency"]["mean_ms"] is None
        assert response["dataset_status"] == "not_configured"
    example = TelemetrySummary.model_validate_json(
        (INTEGRATION / "examples/telemetry_summary.json").read_bytes()
    )
    assert example.request_count == 2
    assert example.caches["breakout"].hit_rate == 0.5
