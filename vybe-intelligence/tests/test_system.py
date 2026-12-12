import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

SYSTEM_PATH = "/api/v1/intelligence/system/info"


def test_system_contract(client: TestClient) -> None:
    response = client.get(SYSTEM_PATH)
    assert response.status_code == 200
    assert response.json() == {
        "name": "VYBE Intelligence Core",
        "version": "0.1.0",
        "environment": "development",
        "modules": [],
        "data_mode": "not_configured",
    }


def test_process_settings_override_dotenv(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(
        'APP_NAME="Preview dotenv"\n'
        "APP_VERSION=0.1.7\n"
        "APP_ENV=staging\n"
        "APP_DEBUG=true\n"
        "API_PREFIX=/custom/v1/intelligence\n"
        "HOST=0.0.0.0\n"
        "PORT=8123\n"
        'CORS_ORIGINS=["https://frontend.example"]\n'
        "LOG_LEVEL=WARNING\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("APP_NAME", "Preview Intelligence")
    settings = Settings()
    app = create_app(settings)
    assert (settings.host, settings.port, settings.log_level) == ("0.0.0.0", 8123, "WARNING")
    assert app.debug is True
    with TestClient(app) as preview:
        health = preview.get(
            "/custom/v1/intelligence/health", headers={"Origin": "https://frontend.example"}
        )
        info = preview.get("/custom/v1/intelligence/system/info")
        spec = preview.get("/openapi.json").json()
        assert preview.get(SYSTEM_PATH).status_code == 404
    assert health.json() == {"status": "ok", "service": "Preview Intelligence", "version": "0.1.7"}
    assert health.headers["access-control-allow-origin"] == "https://frontend.example"
    assert info.json() == {
        "name": "Preview Intelligence",
        "version": "0.1.7",
        "environment": "staging",
        "modules": [],
        "data_mode": "not_configured",
    }
    assert spec["info"]["title"] == "Preview Intelligence"
    assert spec["info"]["version"] == "0.1.7"


def test_service_lifespan_without_external_configuration(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="app.main")
    with TestClient(create_app()) as client:
        assert client.get(SYSTEM_PATH).json()["data_mode"] == "not_configured"
    assert "Starting VYBE Intelligence Core 0.1.0 (development)" in caplog.messages
    assert "Stopped VYBE Intelligence Core" in caplog.messages


@pytest.mark.parametrize(
    ("route", "asset", "media_type"),
    [
        ("/docs", "/docs-assets/swagger-ui-bundle.js", "javascript"),
        ("/docs", "/docs-assets/swagger-ui.css", "text/css"),
        ("/redoc", "/docs-assets/redoc.standalone.js", "javascript"),
    ],
)
def test_docs_use_local_assets(client: TestClient, route: str, asset: str, media_type: str) -> None:
    page = client.get(route)
    assert page.status_code == 200
    assert "/openapi.json" in page.text
    assert asset in page.text
    assert "https://" not in page.text
    if route == "/redoc":
        assert f'<script type="module" src="{asset}">' in page.text
        assert 'disable-telemetry="true"' in page.text

    response = client.get(asset)
    assert response.status_code == 200
    assert media_type in response.headers["content-type"]
    assert len(response.content) > 10_000


def test_openapi_exposes_versioned_response_contracts(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["openapi"].startswith("3.")
    assert spec["info"]["title"] == "VYBE Intelligence Core"
    assert spec["info"]["version"] == "0.1.0"
    contracts = {
        "/api/v1/intelligence/health": "HealthResponse",
        SYSTEM_PATH: "SystemInfoResponse",
    }
    assert contracts.keys() <= spec["paths"].keys()
    for path, model in contracts.items():
        assert spec["paths"][path].keys() == {"get"}
        documented_response = spec["paths"][path]["get"]["responses"]["200"]
        schema = documented_response["content"]["application/json"]["schema"]
        assert schema["$ref"] == f"#/components/schemas/{model}"
        component = spec["components"]["schemas"][model]
        assert set(component["required"]) == client.get(path).json().keys()
