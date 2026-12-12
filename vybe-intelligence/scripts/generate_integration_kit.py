import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "integration"
PREFIX = "/api/v1/intelligence"
EXAMPLES = {
    "artists.json": f"{PREFIX}/artists?limit=3",
    "artist_profile.json": f"{PREFIX}/artists/vybe-001",
    "artist_history.json": f"{PREFIX}/artists/vybe-001/history?limit=3",
    "dataset_summary.json": f"{PREFIX}/dataset/summary",
    "artist_features.json": f"{PREFIX}/artists/vybe-001/features",
    "trend_dna.json": f"{PREFIX}/artists/vybe-001/trend-dna",
    "artist_signals.json": f"{PREFIX}/artists/vybe-001/signals",
    "artist_anomalies.json": f"{PREFIX}/artists/vybe-002/anomalies?window_days=90",
    "feature_definitions.json": f"{PREFIX}/features/definitions",
    "feature_summary.json": f"{PREFIX}/features/summary?limit=2",
    "breakout.json": f"{PREFIX}/artists/vybe-001/breakout",
    "breakout_rankings.json": f"{PREFIX}/rankings/breakout?limit=3",
    "momentum_rankings.json": f"{PREFIX}/rankings/momentum?limit=3",
    "breakout_history.json": (
        f"{PREFIX}/artists/vybe-001/breakout/history?start_date=2025-03-01&end_date=2025-03-22"
    ),
    "breakout_sensitivity.json": f"{PREFIX}/artists/vybe-001/breakout/sensitivity",
    "artist_comparison.json": f"{PREFIX}/artists/compare?artist_ids=vybe-001&artist_ids=vybe-002",
    "scoring_definitions.json": f"{PREFIX}/scoring/definitions",
}
LIFECYCLE_EXAMPLES = {
    "lifecycle.json": f"{PREFIX}/artists/vybe-001/lifecycle",
    "lifecycle_history.json": (
        f"{PREFIX}/artists/vybe-010/lifecycle/history?start_date=2025-03-20&end_date=2025-05-01"
    ),
    "lifecycle_transitions.json": f"{PREFIX}/artists/vybe-010/lifecycle/transitions",
    "change_points.json": f"{PREFIX}/artists/vybe-010/change-points",
    "regimes.json": f"{PREFIX}/artists/vybe-010/regimes",
    "viral_events.json": f"{PREFIX}/artists/vybe-012/viral-events",
    "lifecycle_definitions.json": f"{PREFIX}/lifecycle/definitions",
    "lifecycle_summary.json": f"{PREFIX}/lifecycle/summary?limit=3",
    "lifecycle_transition_feed.json": f"{PREFIX}/lifecycle/transitions?limit=5",
}

FORECAST_EXAMPLES = {
    "forecast_7d.json": f"{PREFIX}/artists/vybe-001/forecast?horizon_days=7",
    "forecast_14d.json": f"{PREFIX}/artists/vybe-001/forecast?horizon_days=14",
    "forecast_30d.json": f"{PREFIX}/artists/vybe-001/forecast?horizon_days=30",
    "forecast_listeners.json": (
        f"{PREFIX}/artists/vybe-001/forecast?metric=listeners&horizon_days=14&interval_level=95"
    ),
    "forecast_point_in_time.json": (
        f"{PREFIX}/artists/vybe-001/forecast?horizon_days=14&as_of=2025-04-01"
    ),
    "forecast_evaluation.json": f"{PREFIX}/artists/vybe-001/forecast/evaluation?horizon_days=7",
    "forecasting_models.json": f"{PREFIX}/forecasting/models",
    "forecasting_leaderboard.json": f"{PREFIX}/forecasting/leaderboard?horizon_days=7",
    "forecasting_definitions.json": f"{PREFIX}/forecasting/definitions",
    "forecasting_summary.json": f"{PREFIX}/forecasting/summary?horizon_days=30",
    "predictive_breakout_rankings.json": (
        f"{PREFIX}/rankings/predictive-breakout?horizon_days=14&limit=3"
    ),
}
SIMILARITY_EXAMPLES = {
    "similar_artists.json": f"{PREFIX}/artists/vybe-001/similar?limit=3",
    "artist_similarity.json": f"{PREFIX}/artists/vybe-001/similarity/vybe-002",
    "similarity_definitions.json": f"{PREFIX}/similarity/definitions",
    "similarity_map.json": f"{PREFIX}/similarity/map",
}
MARKET_EXAMPLES = {
    "market_genres.json": f"{PREFIX}/market/genres?limit=2",
    "market_genre_detail.json": f"{PREFIX}/market/genres/Indie",
    "market_trends.json": f"{PREFIX}/market/trends?genre=Indie&window_days=14",
    "market_opportunities.json": f"{PREFIX}/market/opportunities?limit=3",
    "market_definitions.json": f"{PREFIX}/market/definitions",
    "market_countries.json": f"{PREFIX}/market/countries?limit=2",
}
RECOMMENDATION_EXAMPLES = {
    "artist_recommendations.json": f"{PREFIX}/artists/vybe-012/recommendations",
    "artist_discovery_recommendations.json": f"{PREFIX}/artists/vybe-076/recommendations",
    "artist_recovery_recommendations.json": (
        f"{PREFIX}/artists/vybe-016/recommendations?as_of=2025-02-11"
    ),
    "recommendation_definitions.json": f"{PREFIX}/recommendations/definitions",
}
UNIFIED_EXAMPLES = {
    "artist_intelligence.json": f"{PREFIX}/artists/vybe-076/intelligence",
    "artist_intelligence_full.json": f"{PREFIX}/artists/vybe-016/intelligence?include=full",
    "artist_intelligence_historical.json": (
        f"{PREFIX}/artists/vybe-001/intelligence?as_of=2025-04-01"
        "&include=activity&include=lifecycle&include=forecast&include=recommendations"
    ),
    "artist_intelligence_partial.json": (
        f"{PREFIX}/artists/vybe-076/intelligence?as_of=2025-06-30&include=activity&include=forecast"
    ),
    "catalog_overview.json": f"{PREFIX}/catalog/overview?include=breakout&include=market&limit=3",
    "system_capabilities.json": f"{PREFIX}/system/capabilities",
}
# No streaming export is configured, so those routes show unavailable states.
# Public-interest examples contain real Wikimedia pageviews from data/public_interest.
REAL_ARTIST = f"{PREFIX}/real/artists/vybe-real-29034778a3dd5ffc89f6fa62ecaea152"
REAL_EXAMPLES = {
    "real_artist_search.json": f"{PREFIX}/real/artists/search?q=Shakira&live=false",
    "real_artists.json": f"{PREFIX}/real/artists?limit=2",
    "real_artist_profile.json": REAL_ARTIST,
    "real_artist_history.json": f"{REAL_ARTIST}/history",
    "real_artist_intelligence.json": f"{REAL_ARTIST}/intelligence",
    "real_artist_forecast.json": f"{REAL_ARTIST}/forecast",
    "real_dataset_coverage.json": f"{PREFIX}/real/dataset/coverage?limit=1",
    "public_interest_coverage.json": f"{PREFIX}/real/public-interest/coverage",
    "public_interest_history.json": f"{REAL_ARTIST}/public-interest?limit=3",
    "public_interest_intelligence.json": f"{REAL_ARTIST}/public-interest/intelligence",
    "public_interest_forecast.json": f"{REAL_ARTIST}/public-interest/forecast",
}
ALL_EXAMPLES = (
    EXAMPLES
    | LIFECYCLE_EXAMPLES
    | FORECAST_EXAMPLES
    | SIMILARITY_EXAMPLES
    | MARKET_EXAMPLES
    | RECOMMENDATION_EXAMPLES
    | UNIFIED_EXAMPLES
    | REAL_EXAMPLES
)


def write_response(destination: Path, payload: object) -> None:
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(f"{encoded}\n", encoding="utf-8", newline="\n")


def main() -> None:
    """Capture OpenAPI and public examples from the committed dataset."""
    settings = Settings.model_construct(dataset_dir=ROOT / "data/synthetic")
    paths = {f"examples/{name}": route for name, route in ALL_EXAMPLES.items()}
    paths["openapi.json"] = "/openapi.json"
    with TestClient(create_app(settings)) as client:
        for filename, route in paths.items():
            response = client.get(route)
            response.raise_for_status()
            write_response(INTEGRATION / filename, response.json())
    with TestClient(create_app(settings.model_copy(update={"telemetry_enabled": True}))) as client:
        for _ in range(2):
            client.get(EXAMPLES["breakout.json"]).raise_for_status()
        response = client.get(f"{PREFIX}/telemetry/summary")
        response.raise_for_status()
        write_response(INTEGRATION / "examples/telemetry_summary.json", response.json())


if __name__ == "__main__":
    main()
