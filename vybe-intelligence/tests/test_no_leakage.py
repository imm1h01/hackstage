from datetime import date

import polars as pl

from app.dataset import load_dataset
from app.intelligence.trend_dna import build_trend_dna
from app.schemas.artists import Artist
from app.schemas.features import AnalysisWindow
from scripts.generate_integration_kit import ROOT


def test_historical_analysis_ignores_future_values_identity_and_labels() -> None:
    dataset = load_dataset(ROOT / "data/synthetic")
    artist = dataset.artists[0]
    source = dataset.summary.provenance
    cutoff = date(2025, 3, 31)
    window = AnalysisWindow.DAYS_30
    rows = dataset.metrics.filter(pl.col("artist_id") == artist.artist_id)
    truncated = rows.filter(pl.col("date") <= cutoff)
    expected, expected_events = build_trend_dna(artist, truncated, source, cutoff, window)
    poisoned = rows.with_columns(
        pl.when(pl.col("date") > cutoff)
        .then(100_000_000)
        .otherwise(pl.col("streams"))
        .alias("streams"),
        pl.lit("volatile").alias("profile"),
    )
    renamed = Artist(artist_id="vybe-999", name="Renamed", genre="Other", country="JP")
    actual, events = build_trend_dna(renamed, poisoned, source, cutoff, window)
    assert actual.model_dump(exclude={"artist_id", "artist_name"}) == expected.model_dump(
        exclude={"artist_id", "artist_name"}
    )
    assert [event.model_dump(exclude={"artist_id"}) for event in events] == [
        event.model_dump(exclude={"artist_id"}) for event in expected_events
    ]
