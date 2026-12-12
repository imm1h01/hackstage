import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.dataset import load_dataset
from app.intelligence import unified
from app.main import create_app
from scripts.benchmark_forecasting import close
from scripts.generate_integration_kit import INTEGRATION, PREFIX, ROOT, UNIFIED_EXAMPLES

DATA = ROOT / "data/synthetic"
ARTIST = f"{PREFIX}/artists/vybe-016"
PROFILE = ARTIST + "/intelligence"
CATALOG = f"{PREFIX}/catalog/overview"
CAPABILITIES = f"{PREFIX}/system/capabilities"


@pytest.fixture(scope="module")
def api() -> Iterator[TestClient]:
    with TestClient(
        create_app(Settings.model_construct(dataset_dir=DATA, telemetry_enabled=True))
    ) as client:
        yield client


def test_default_profile_does_not_invoke_optional_engines(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Default profile invoked an optional analytical section")

    for symbol in ("_forecast", "_similarity", "_market"):
        monkeypatch.setattr(unified.UnifiedService, symbol, unexpected)
    monkeypatch.setattr(unified.RecommendationService, "response", unexpected)
    payload = api.get(PROFILE, params={"window_days": 14}).raise_for_status().json()
    assert payload["artist_id"] == payload["artist"]["artist_id"]
    assert payload["requested_sections"] == ["activity", "trend_dna", "breakout", "lifecycle"]
    assert payload["sections"]["activity"]["data"]["expected_observations"] == 14
    assert payload["sections"]["forecast"] == {
        "status": "not_requested",
        "reason": None,
        "data": None,
    }


def test_full_sections_match_standalone_contracts(api: TestClient) -> None:
    profile = api.get(PROFILE, params={"include": "full"}).raise_for_status().json()
    assert profile["availability"] == "available"
    standalone = {
        "trend_dna": "trend-dna",
        "breakout": "breakout",
        "lifecycle": "lifecycle",
        "signals": "signals",
        "anomalies": "anomalies",
        "forecast": "forecast?horizon_days=14",
        "similarity": "similar?limit=5",
        "recommendations": "recommendations",
    }
    for name, path in standalone.items():
        section = profile["sections"][name]
        assert section["status"] == "available"
        assert section["data"] == api.get(f"{ARTIST}/{path}").raise_for_status().json(), name
    genre = profile["artist"]["genre"]
    detail = api.get(f"{PREFIX}/market/genres/{genre}").raise_for_status().json()
    market = profile["sections"]["market"]["data"]
    assert market == {key: detail["item"][key] for key in market}


def test_temporal_context_and_requested_horizon_are_shared(api: TestClient) -> None:
    cutoff = "2025-04-01"
    payload = (
        api.get(
            PROFILE,
            params=[
                ("as_of", cutoff),
                ("window_days", 14),
                ("horizon_days", 7),
                ("interval_level", 95),
                ("include", "activity"),
                ("include", "trend_dna"),
                ("include", "lifecycle"),
                ("include", "forecast"),
                ("include", "recommendations"),
            ],
        )
        .raise_for_status()
        .json()
    )
    sections = payload["sections"]
    assert sections["activity"]["data"]["end_date"] == cutoff
    for name in ("trend_dna", "lifecycle", "recommendations"):
        result = sections[name]["data"]
        assert result["as_of"] == cutoff and result["window_days"] == 14
    forecast = sections["forecast"]["data"]
    assert forecast["artist_id"] == payload["artist_id"]
    assert forecast["as_of"] == cutoff and forecast["horizon_days"] == 7
    assert len(forecast["forecast_points"]) == 7
    assert forecast["prediction_intervals"]["nominal_level"] == 95
    assert forecast["evaluation_metrics"] is None
    assert forecast["reliability"]["historical_accuracy"]["wape"] is None
    assert forecast["reliability"]["evidence_timing"]["timing"] == "postdates_as_of"
    assert sections["recommendations"]["data"]["forecast_evidence"] is None


def test_partial_and_insufficient_sections(api: TestClient) -> None:
    result = api.get(PROFILE + "?as_of=2025-06-30&include=activity&include=forecast").json()
    assert result["availability"] == "partial"
    assert result["sections"]["activity"]["data"]["observed_observations"] == 29
    assert result["sections"]["forecast"]["status"] == "unavailable"
    assert result["sections"]["forecast"]["reason"] == "as_of_after_latest_observation"
    early = api.get(
        PROFILE + "?as_of=2024-12-01&include=activity&include=forecast&include=trend_dna"
    ).json()
    assert early["availability"] == "insufficient_data"
    assert early["sections"]["activity"]["data"]["observed_streams"] is None
    assert early["sections"]["forecast"]["reason"] == "as_of_before_first_observation"
    json.dumps(early, allow_nan=False)


@pytest.mark.parametrize("cutoff", ["0001-01-01", "9999-12-31"])
def test_unrepresentable_forecast_calendar_is_explicit(api: TestClient, cutoff: str) -> None:
    payload = (
        api.get(PROFILE, params={"as_of": cutoff, "include": "forecast"}).raise_for_status().json()
    )
    assert payload["sections"]["forecast"] == {
        "status": "unavailable",
        "reason": "forecast_calendar_out_of_range",
        "data": None,
    }


def test_missing_forecast_bundle_preserves_explicit_standalone_fallback(tmp_path: Path) -> None:
    settings = Settings.model_construct(
        dataset_dir=DATA, forecast_artifact_dir=tmp_path / "missing"
    )
    with TestClient(create_app(settings)) as client:
        payload = (
            client.get(PROFILE + "?include=activity&include=forecast").raise_for_status().json()
        )
        forecast = client.get(ARTIST + "/forecast?horizon_days=14").raise_for_status().json()
        info = client.get(CAPABILITIES).raise_for_status().json()
    assert payload["sections"]["forecast"]["data"] == forecast
    assert "forecast_artifacts_missing" in payload["warnings"]
    assert forecast["model_selection"]["scope"] == "a_priori_default"
    assert forecast["prediction_intervals"]["available"] is False
    assert info["forecast_artifacts"] == "missing" and not info["forecast_snapshot_available"]
    assert info["modules"]["forecasting"]["status"] == "degraded"


def test_catalog_totals_and_growth_match_balanced_artist_days(api: TestClient) -> None:
    payload = api.get(CATALOG + "?as_of=2025-03-31&window_days=14").raise_for_status().json()
    dataset = load_dataset(DATA)
    april = dataset.metrics.filter(pl.col("date").is_between(date(2025, 3, 18), date(2025, 3, 31)))
    previous = april.filter(pl.col("date") <= date(2025, 3, 24))["streams"].sum() / 7
    recent = april.filter(pl.col("date") > date(2025, 3, 24))["streams"].sum() / 7
    activity = payload["activity"]
    assert activity["observed_streams"] == april["streams"].sum()
    assert activity["observed_artist_days"] == dataset.summary.artist_count * 14
    assert activity["comparable_growth_pct"] == pytest.approx(100 * (recent / previous - 1))
    assert sum(payload["genre_artist_counts"].values()) == dataset.summary.artist_count
    assert sum(payload["country_artist_counts"].values()) == dataset.summary.artist_count
    assert all(
        payload[name]["status"] == "not_requested" for name in ("market", "breakout", "lifecycle")
    )


def test_optional_catalog_leaders_and_lifecycle(api: TestClient) -> None:
    result = (
        api.get(CATALOG + "?include=breakout&include=market&include=lifecycle&limit=2")
        .raise_for_status()
        .json()
    )
    assert (
        result["breakout"]["data"] == api.get(f"{PREFIX}/rankings/breakout?limit=2").json()["items"]
    )
    assert (
        result["market"]["data"]
        == api.get(f"{PREFIX}/market/opportunities?limit=2").json()["items"]
    )
    assert sum(result["lifecycle"]["data"].values()) == result["dataset"]["artist_count"]


def test_no_dataset_capabilities_and_availability(tmp_path: Path) -> None:
    with TestClient(
        create_app(Settings.model_construct(dataset_dir=tmp_path / "missing"))
    ) as client:
        caps = client.get(CAPABILITIES).raise_for_status().json()
        assert client.get(PROFILE).status_code == client.get(CATALOG).status_code == 503
    assert caps["backend_available"] and not caps["dataset_available"]
    assert caps["forecast_artifacts"] == "not_configured"
    assert caps["modules"]["forecasting"]["status"] == "unavailable"
    assert "audio_similarity" in caps["unavailable_metrics"]


def test_public_files_are_sufficient_for_unified_profile(tmp_path: Path) -> None:
    for filename in ("artists.json", "metrics.parquet", "manifest.json"):
        (tmp_path / filename).write_bytes((DATA / filename).read_bytes())
    with TestClient(create_app(Settings.model_construct(dataset_dir=tmp_path))) as client:
        result = client.get(PROFILE + "?include=trend_dna&include=market").raise_for_status()
    assert result.json()["availability"] == "available"
    assert "evaluation.parquet" not in result.text


@pytest.mark.parametrize(
    ("route", "status"),
    [
        (PROFILE + "?include=unsupported", 422),
        (PROFILE + "?include=full&include=activity", 400),
        (PROFILE + "?horizon_days=20", 422),
        (PROFILE + "?interval_level=90", 422),
        (PROFILE + "?window_days=8", 422),
        (PROFILE + "?as_of=2025-99-99", 422),
        (PROFILE.replace("vybe-016", "vybe-999"), 404),
        (CATALOG + "?limit=0", 422),
    ],
)
def test_unified_validation(api: TestClient, route: str, status: int) -> None:
    assert api.get(route).status_code == status


def test_cache_key_isolates_cutoff_window_forecast_configuration_and_sections(
    api: TestClient,
) -> None:
    route = f"{PREFIX}/artists/vybe-092/intelligence"
    variants = [
        "?include=activity&include=forecast",
        "?include=forecast&include=activity",
        "?include=forecast",
        "?include=activity&include=forecast&as_of=2025-06-28",
        "?include=activity&include=forecast&window_days=60",
        "?include=activity&include=forecast&horizon_days=7",
        "?include=activity&include=forecast&interval_level=95",
    ]
    telemetry = f"{PREFIX}/telemetry/summary"
    before = api.get(telemetry).json()["caches"]["unified_artist"]
    results = [api.get(route + variant).raise_for_status().json() for variant in variants]
    after = api.get(telemetry).json()["caches"]["unified_artist"]
    assert results[0] == results[1]
    assert after["hits"] - before["hits"] == 1
    assert after["misses"] - before["misses"] == 6
    assert results[2]["sections"]["activity"]["status"] == "not_requested"
    assert results[3]["as_of"] == "2025-06-28"
    assert results[4]["window_days"] == 60
    assert results[5]["forecast_horizon_days"] == 7
    assert results[6]["interval_level"] == 95


@pytest.mark.parametrize(("filename", "route"), UNIFIED_EXAMPLES.items())
def test_unified_example_matches_live_contract(api: TestClient, filename: str, route: str) -> None:
    actual = api.get(route).raise_for_status().json()
    expected = json.loads((INTEGRATION / "examples" / filename).read_bytes())
    if filename == "artist_intelligence_historical.json":
        assert close(
            actual["sections"]["forecast"].pop("data"),
            expected["sections"]["forecast"].pop("data"),
            live=True,
        )
    if filename == "system_capabilities.json":
        assert actual["modules"]["telemetry"]["status"] == "available"
        assert expected["modules"]["telemetry"]["status"] == "disabled"
        actual["modules"]["telemetry"]["status"] = "disabled"
    assert close(actual, expected)
