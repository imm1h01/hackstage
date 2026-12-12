from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import polars as pl

from app.dataset import Dataset
from app.intelligence.features.engine import analyze_features
from app.intelligence.forecasting.config import (
    CONTEXT_WINDOW,
    FIRST_ORIGIN_INDEX,
    MAX_HORIZON,
    ForecastMetric,
)
from app.intelligence.forecasting.features import (
    CONTEXT_FEATURES,
    Indices,
    Values,
    design_matrix,
    lifecycle_context,
    series_features,
    trend_dna_context,
)
from app.intelligence.forecasting.machine_learning import Matrix
from app.intelligence.lifecycle.config import DEFAULT as LIFECYCLE_DEFAULT
from app.intelligence.lifecycle.engine import build_timeline
from app.intelligence.lifecycle.preprocessing import prepare_series

STEPS = np.arange(1, MAX_HORIZON + 1, dtype=np.int64)


def aligned_values(rows: pl.DataFrame, metric: str, start: date, cutoff: date) -> Values:
    """Place observations dated start..cutoff on a daily grid. Missing or invalid days are NaN."""
    size = (cutoff - start).days + 1
    values = np.full(max(size, 0), np.nan)
    visible = rows.filter(pl.col("date").is_between(start, cutoff)).filter(
        ~pl.col("date").is_duplicated()
    )
    if not visible.height or size <= 0:
        return values
    offsets = (visible["date"].to_numpy() - np.datetime64(start)).astype(np.int64)
    numeric = visible[metric].cast(pl.Float64, strict=False).to_numpy()
    usable = np.isfinite(numeric) & (numeric >= 0)
    values[offsets[usable]] = numeric[usable]
    return values


@dataclass(frozen=True)
class ArtistHistory:
    artist_id: str
    values: dict[ForecastMetric, Values]
    tables: dict[ForecastMetric, dict[str, Values]]


@dataclass(frozen=True)
class FeatureStore:
    """Per-day point-in-time features for every artist. Row t depends on data dated <= t only."""

    dataset_id: str
    start_date: date
    end_date: date
    metrics: tuple[ForecastMetric, ...]
    artists: tuple[ArtistHistory, ...]

    @property
    def first_ordinal(self) -> int:
        return self.start_date.toordinal()

    def index(self, day: date) -> int:
        return (day - self.start_date).days

    def day(self, index: int) -> date:
        return self.start_date + timedelta(days=index)

    def origin_design(self, metric: ForecastMetric, origin: int) -> Matrix:
        """Direct rows for all artists at one origin: artist-major, then steps 1..30."""
        return np.vstack(
            [
                design_matrix(
                    artist.tables[metric],
                    artist.values[metric],
                    self.first_ordinal,
                    np.array([origin], dtype=np.int64),
                    STEPS,
                )
                for artist in self.artists
            ]
        )


def build_store(
    dataset: Dataset,
    metrics: tuple[ForecastMetric, ...],
    progress: Callable[[int, int], None] | None = None,
) -> FeatureStore:
    """Compute Trend DNA and causal lifecycle context once per artist and day."""
    summary = dataset.summary
    rows_by_artist = dataset.metrics.partition_by("artist_id", as_dict=True)
    histories = []
    for position, artist in enumerate(dataset.artists):
        rows = rows_by_artist[(artist.artist_id,)]
        values = {
            metric: aligned_values(rows, metric, summary.start_date, summary.end_date)
            for metric in metrics
        }
        size = len(next(iter(values.values())))
        dna = {}
        for index in range(FIRST_ORIGIN_INDEX, size):
            day = summary.start_date + timedelta(days=index)
            analysis = analyze_features(
                rows, artist.artist_id, summary.provenance, day, CONTEXT_WINDOW
            )
            dna[index] = trend_dna_context(analysis.features)
        tables = {}
        for metric in metrics:
            series = prepare_series(rows, metric, summary.end_date)
            timeline = build_timeline(
                series, artist.artist_id, metric, CONTEXT_WINDOW, LIFECYCLE_DEFAULT, changes=[]
            )
            table = series_features(values[metric])
            for name in CONTEXT_FEATURES:
                table[name] = np.full(size, np.nan)
            for index, context in dna.items():
                day = summary.start_date + timedelta(days=index)
                combined = context | lifecycle_context(timeline.at(day, CONTEXT_WINDOW))
                for name in CONTEXT_FEATURES:
                    table[name][index] = combined[name]
            tables[metric] = table
        histories.append(ArtistHistory(artist.artist_id, values, tables))
        if progress is not None:
            progress(position + 1, len(dataset.artists))
    return FeatureStore(
        summary.provenance.dataset_id,
        summary.start_date,
        summary.end_date,
        metrics,
        tuple(histories),
    )


@dataclass(frozen=True)
class TrainingDesign:
    features: Matrix
    target: Values
    origin: Indices
    step: Indices
    artist: Indices

    def through(self, cutoff: int) -> tuple[Matrix, Values]:
        """Rows whose target date is on or before the cutoff index. Later targets are purged."""
        keep = self.origin + self.step <= cutoff
        return self.features[keep], self.target[keep]


def training_design(store: FeatureStore, metric: ForecastMetric) -> TrainingDesign:
    """All supervised direct rows with an observed target. Filter with `through(cutoff)`."""
    parts = []
    for position, artist in enumerate(store.artists):
        values = artist.values[metric]
        table = artist.tables[metric]
        origins = np.arange(FIRST_ORIGIN_INDEX, len(values) - 1, dtype=np.int64)
        features = design_matrix(table, values, store.first_ordinal, origins, STEPS)
        origin = np.repeat(origins, len(STEPS))
        step = np.tile(STEPS, len(origins))
        target_index = origin + step
        inside = target_index < len(values)
        target = np.full(len(origin), np.nan)
        target[inside] = np.log1p(values[target_index[inside]]) - table["log_level"][origin[inside]]
        keep = inside & np.isfinite(target)
        parts.append(
            (
                features[keep],
                target[keep],
                origin[keep],
                step[keep],
                np.full(int(keep.sum()), position, dtype=np.int64),
            )
        )
    return TrainingDesign(*(np.concatenate(column) for column in zip(*parts, strict=True)))
