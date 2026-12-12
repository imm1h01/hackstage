from fastapi.testclient import TestClient

HEALTH_PATH = "/api/v1/intelligence/health"


def test_health_returns_ok_status(client: TestClient) -> None:
    assert client.get(HEALTH_PATH).status_code == 200


def test_health_contract(client: TestClient) -> None:
    assert client.get(HEALTH_PATH).json() == {
        "status": "ok",
        "service": "VYBE Intelligence Core",
        "version": "0.1.0",
    }


def test_unknown_route_returns_404(client: TestClient) -> None:
    response = client.get("/api/v1/intelligence/unknown")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
