import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings

HEALTH_PATH = "/api/v1/intelligence/health"


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8501",
        "http://127.0.0.1:8501",
    ],
)
def test_allowed_browser_origin(client: TestClient, origin: str) -> None:
    response = client.get(HEALTH_PATH, headers={"Origin": origin})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "Origin" in response.headers["vary"]


@pytest.mark.parametrize(
    ("origin", "expected_status"),
    [("http://localhost:3000", 200), ("https://unlisted.example", 400)],
)
def test_cors_preflight(client: TestClient, origin: str, expected_status: int) -> None:
    response = client.options(
        HEALTH_PATH, headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
    )
    assert response.status_code == expected_status
    assert response.headers.get("access-control-allow-origin") == (
        origin if expected_status == 200 else None
    )


def test_unlisted_origin_get_has_no_cors_grant(client: TestClient) -> None:
    response = client.get(HEALTH_PATH, headers={"Origin": "https://unlisted.example"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_wildcard_origin_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["*"]')
    with pytest.raises(ValidationError, match="explicit HTTP"):
        Settings()
