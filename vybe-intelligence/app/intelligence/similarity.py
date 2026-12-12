"""Causal similarity of synthetic activity metrics, with stable, versioned scoring."""

from collections import Counter
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from math import ceil

import numpy as np
from numpy.typing import NDArray

from app.intelligence.analysis import AnalysisService
from app.intelligence.features.definitions import DEFINITIONS, FEATURE_VERSION
from app.intelligence.forecasting.store import aligned_values
from app.intelligence.lifecycle.service import LifecycleService
from app.schemas.artists import Artist
from app.schemas.features import AnalysisWindow, Feature, FeatureName
from app.schemas.similarity import (
    ArtistSimilarity,
    BehavioralFeature,
    FeatureComparison,
    SimilarArtistMatch,
    SimilarArtists,
    SimilarityArtist,
    SimilarityCoordinate,
    SimilarityDefinitions,
    SimilarityEvidence,
    SimilarityMap,
    SimilarityMode,
    SimilarityScope,
    TrajectoryEvidence,
)
from app.schemas.telemetry import CacheSummary

type Vector = NDArray[np.float64]
VERSION = "artist-similarity-1.0.0"
WEIGHTS: dict[FeatureName, int] = {
    "momentum": 10,
    "acceleration": 10,
    "trend_persistence": 10,
    "consistency": 20,
    "virality": 15,
    "engagement_quality": 18,
    "audience_loyalty_proxy": 17,
}
FEATURE_WEIGHTS = np.array(list(WEIGHTS.values()))
MIN_FEATURES = 4
MIN_FEATURE_WEIGHT = 60
MIN_PAIRED_DAYS = 5
MIN_PAIRED_COVERAGE = 0.75
MIN_LOG_STD = 1e-8
CORRELATION_WEIGHT = 0.70
LOG_DISTANCE_SCALE = 0.25
BEHAVIOR_WEIGHT = 0.60
TRAJECTORY_WEIGHT = 0.40
SHARED_MAX_GAP = 10


def definitions() -> SimilarityDefinitions:
    return SimilarityDefinitions(
        methodology_version=VERSION,
        feature_version=FEATURE_VERSION,
        modes={
            "behavioral": "100 minus weighted RMS distance between usable Trend DNA scores.",
            "trajectory": "100 times the sum of 0.7*((Pearson+1)/2) and "
            "0.3*exp(-centered_log_rmse/0.25), using paired calendar days.",
            "hybrid": "0.6 times behavioral plus 0.4 times trajectory. Both must be available.",
        },
        hybrid_weights={"behavioral": BEHAVIOR_WEIGHT, "trajectory": TRAJECTORY_WEIGHT},
        behavioral_features=[
            BehavioralFeature(
                name=name, weight=weight / 100, score_direction=DEFINITIONS[name].score_direction
            )
            for name, weight in WEIGHTS.items()
        ],
        minimum_comparable_features=MIN_FEATURES,
        minimum_feature_coverage=MIN_FEATURE_WEIGHT / 100,
        minimum_paired_days=MIN_PAIRED_DAYS,
        minimum_trajectory_coverage=MIN_PAIRED_COVERAGE,
        trajectory_metric="streams",
        trajectory_correlation_weight=CORRELATION_WEIGHT,
        trajectory_log_distance_scale=LOG_DISTANCE_SCALE,
        trajectory_minimum_log_std=MIN_LOG_STD,
        score_interpretation="Descriptive similarity on a bounded 0–100 scale. "
        "Higher values indicate closer measured behavior or shape.",
        map_method="Complete-case PCA of weighted standardized behavioral scores. "
        "The 2D projection approximates behavioral differences and has no geographic meaning.",
        limitations=[
            "All observations are synthetic. The scores do not estimate probabilities or outcomes.",
            "Audio, verified audience overlap, cross-platform spread, saturation and market fit "
            "are unavailable.",
            "Trajectory similarity measures paired stream shape. Median levels are context only.",
            "Lifecycle, Breakout, genre, country and identity are excluded from numerical scores.",
        ],
    )


def behavioral(left: Vector, right: Vector) -> tuple[float | None, int, float]:
    usable = np.isfinite(left) & np.isfinite(right)
    weights = FEATURE_WEIGHTS[usable]
    count = int(usable.sum())
    overlap = int(weights.sum())
    if count < MIN_FEATURES or overlap < MIN_FEATURE_WEIGHT:
        return None, count, overlap / 100
    squared = (left[usable] - right[usable]) ** 2
    score = 100 - np.sqrt(np.average(squared, weights=weights))
    return float(np.clip(score, 0, 100)), count, overlap / 100


def trajectory(
    left: Vector, right: Vector, window: int
) -> tuple[float | None, TrajectoryEvidence, str | None]:
    usable = np.isfinite(left) & np.isfinite(right) & (left >= 0) & (right >= 0)
    lhs, rhs = left[usable], right[usable]
    count = len(lhs)
    evidence = TrajectoryEvidence(
        metric="streams",
        expected_days=window,
        paired_days=count,
        coverage=count / window,
        pearson_correlation=None,
        centered_log_rmse=None,
        left_median_streams=float(np.median(lhs)) if count else None,
        right_median_streams=float(np.median(rhs)) if count else None,
    )
    if count < max(MIN_PAIRED_DAYS, ceil(window * MIN_PAIRED_COVERAGE)):
        return None, evidence, "insufficient_paired_stream_days"
    x, y = np.log1p(lhs), np.log1p(rhs)
    x, y = x - x.mean(), y - y.mean()
    rmse = float(np.sqrt(np.mean((x - y) ** 2)))
    if min(np.std(x), np.std(y)) <= MIN_LOG_STD:
        return None, evidence.model_copy(update={"centered_log_rmse": rmse}), "constant_trajectory"
    correlation = float(np.clip(np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y)), -1, 1))
    score = 100 * (
        CORRELATION_WEIGHT * (correlation + 1) / 2
        + (1 - CORRELATION_WEIGHT) * np.exp(-rmse / LOG_DISTANCE_SCALE)
    )
    return (
        float(np.clip(score, 0, 100)),
        evidence.model_copy(update={"pearson_correlation": correlation, "centered_log_rmse": rmse}),
        None,
    )


def project(matrix: Vector) -> tuple[Vector, list[float]] | None:
    if len(matrix) < 3:
        return None
    varies = np.ptp(matrix, axis=0) > 0
    scale = np.where(varies, matrix.std(axis=0), 1)
    centered = np.where(varies, matrix - matrix.mean(axis=0), 0) / scale
    weighted = centered * np.sqrt(FEATURE_WEIGHTS / 100)
    _, singular, loadings = np.linalg.svd(weighted, full_matrices=False)
    tolerance = singular[0] * max(weighted.shape) * np.finfo(float).eps
    if singular[1] <= tolerance:
        return None
    axes = loadings[:2]
    anchor = np.argmax(np.abs(axes), axis=1)
    signs = np.sign(axes[np.arange(2), anchor])
    coordinates = (weighted @ axes.T) * signs
    variance = singular**2
    return coordinates, (variance[:2] / variance.sum()).tolist()


@dataclass(frozen=True)
class Representation:
    values: Vector
    streams: Vector
    features: tuple[Feature, ...]


@dataclass(frozen=True)
class PairScore:
    overall: float | None
    behavior: float | None
    shape: float | None
    count: int
    coverage: float
    trajectory: TrajectoryEvidence
    reason: str | None
    warnings: list[str]


def compare(
    left: Representation, right: Representation, mode: SimilarityMode, window: int
) -> PairScore:
    behavior, count, coverage = behavioral(left.values, right.values)
    shape, evidence, trajectory_reason = trajectory(left.streams, right.streams, window)
    warnings = ["synthetic_data"]
    if behavior is None:
        warnings.append("insufficient_feature_overlap")
    elif coverage < 1:
        warnings.append("partial_feature_coverage")
    if trajectory_reason is not None:
        warnings.append(trajectory_reason)
    elif evidence.coverage < 1:
        warnings.append("partial_trajectory_coverage")
    if mode == "behavioral":
        overall = behavior
        reason = "insufficient_feature_overlap" if overall is None else None
    elif mode == "trajectory":
        overall, reason = shape, trajectory_reason
    elif behavior is None or shape is None:
        overall, reason = None, "hybrid_component_unavailable"
    else:
        overall, reason = BEHAVIOR_WEIGHT * behavior + TRAJECTORY_WEIGHT * shape, None
    return PairScore(overall, behavior, shape, count, coverage, evidence, reason, warnings)


def feature_evidence(left: Representation, right: Representation) -> list[FeatureComparison]:
    evidence = []
    for lhs, rhs in zip(left.features, right.features, strict=True):
        if lhs.score is None or rhs.score is None:
            continue
        difference = lhs.score - rhs.score
        label = lhs.name.replace("_", " ").capitalize()
        evidence.append(
            FeatureComparison(
                name=lhs.name,
                weight=WEIGHTS[lhs.name] / 100,
                score_direction=lhs.score_direction,
                left_score=lhs.score,
                right_score=rhs.score,
                left_raw_value=lhs.raw_value,
                right_raw_value=rhs.raw_value,
                raw_unit=lhs.raw_unit,
                score_difference=difference,
                absolute_score_difference=abs(difference),
                explanation=f"{label} scores are {lhs.score:.1f} and {rhs.score:.1f} "
                f"out of 100 ({abs(difference):.1f} points apart).",
            )
        )
    return evidence


def explain(
    mode: SimilarityMode, score: PairScore, features: list[FeatureComparison]
) -> SimilarityEvidence:
    ordered = sorted(features, key=lambda item: (item.absolute_score_difference, item.name))
    different = sorted(features, key=lambda item: (-item.absolute_score_difference, item.name))
    return SimilarityEvidence(
        mode=mode,
        overall_similarity=score.overall,
        behavioral_similarity=score.behavior,
        trajectory_similarity=score.shape,
        comparable_feature_count=score.count,
        feature_coverage=score.coverage,
        trajectory=score.trajectory,
        strongest_shared_characteristics=[
            item for item in ordered if item.absolute_score_difference <= SHARED_MAX_GAP
        ][:3],
        largest_observed_differences=[
            item for item in different if item.absolute_score_difference > SHARED_MAX_GAP
        ][:3],
        unavailable_reason=score.reason,
        warnings=score.warnings,
    )


class SimilarityService:
    def __init__(
        self, analysis: AnalysisService, lifecycle: LifecycleService, dataset_revision: str
    ) -> None:
        self.analysis = analysis
        self.lifecycle = lifecycle
        self.dataset_revision = dataset_revision
        self.telemetry = analysis.telemetry
        self._representation = lru_cache(maxsize=768)(self._build)

    def representation(self, artist_id: str, scope: SimilarityScope) -> Representation:
        return self._representation(
            self.dataset_revision,
            VERSION,
            FEATURE_VERSION,
            artist_id,
            scope.as_of,
            scope.window_days,
        )

    def _build(
        self,
        dataset_revision: str,
        version: str,
        feature_version: str,
        artist_id: str,
        cutoff: date,
        window: AnalysisWindow,
    ) -> Representation:
        trend, _ = self.analysis.feature_profile(artist_id, window, cutoff)
        lookup = {item.name: item for item in trend.features}
        features = tuple(lookup[name] for name in WEIGHTS)
        values = np.array([np.nan if item.score is None else item.score for item in features])
        start = date.fromordinal(max(1, cutoff.toordinal() - window + 1))
        streams = aligned_values(self.analysis.rows[(artist_id,)], "streams", start, cutoff)
        return Representation(values, streams, features)

    def scope(self, as_of: date | None, window: AnalysisWindow) -> SimilarityScope:
        summary = self.analysis.dataset.summary
        return SimilarityScope(
            provenance=summary.provenance,
            as_of=as_of or summary.end_date,
            window_days=window,
            methodology_version=VERSION,
            feature_version=FEATURE_VERSION,
        )

    def describe(self, artist: Artist, scope: SimilarityScope) -> SimilarityArtist:
        window, cutoff = scope.window_days, scope.as_of
        trend, _ = self.analysis.feature_profile(artist.artist_id, window, cutoff)
        breakout = self.analysis.breakout(artist.artist_id, window, cutoff)
        point = self.lifecycle.timeline(artist.artist_id, window, cutoff, "streams").at(
            cutoff, window
        )
        return SimilarityArtist(
            artist=artist,
            data_quality=trend.data_quality.status,
            lifecycle_state=None
            if point.current_state == "insufficient_data"
            else point.current_state,
            breakout_score=breakout.final_score,
        )

    def pair(
        self, left_id: str, right_id: str, mode: SimilarityMode, scope: SimilarityScope
    ) -> ArtistSimilarity:
        with self.telemetry.time("similarity_pair"):
            lhs, rhs = self.representation(left_id, scope), self.representation(right_id, scope)
            score = compare(lhs, rhs, mode, scope.window_days)
            evidence = feature_evidence(lhs, rhs)
            return ArtistSimilarity(
                **scope.model_dump(),
                left=self.describe(self.analysis.artists[left_id], scope),
                right=self.describe(self.analysis.artists[right_id], scope),
                similarity=explain(mode, score, evidence),
                comparable_features=evidence,
            )

    def similar(
        self,
        artist_id: str,
        candidates: list[Artist],
        mode: SimilarityMode,
        scope: SimilarityScope,
        limit: int,
        offset: int,
    ) -> SimilarArtists:
        with self.telemetry.time("similarity_matching"):
            query = self.representation(artist_id, scope)
            exclusions: Counter[str] = Counter()
            eligible = []
            for artist in candidates:
                candidate = self.representation(artist.artist_id, scope)
                score = compare(query, candidate, mode, scope.window_days)
                if score.overall is None:
                    exclusions[score.reason or "comparison_unavailable"] += 1
                    continue
                eligible.append((score.overall, artist, candidate, score))
            eligible.sort(key=lambda result: (-result[0], result[1].artist_id))
            items = [
                SimilarArtistMatch(
                    rank=rank,
                    artist=self.describe(artist, scope),
                    similarity=explain(mode, score, feature_evidence(query, candidate)),
                )
                for rank, (_, artist, candidate, score) in enumerate(
                    eligible[offset : offset + limit], start=offset + 1
                )
            ]
            return SimilarArtists(
                **scope.model_dump(),
                query_artist=self.describe(self.analysis.artists[artist_id], scope),
                mode=mode,
                items=items,
                matching_count=len(candidates),
                eligible_count=len(eligible),
                excluded_count=len(candidates) - len(eligible),
                exclusion_counts=dict(exclusions),
                limit=limit,
                offset=offset,
            )

    def catalog_map(self, scope: SimilarityScope) -> SimilarityMap:
        with self.telemetry.time("similarity_map"):
            roster = self.analysis.dataset.artists
            rows = [
                (artist, self.representation(artist.artist_id, scope).values) for artist in roster
            ]
            complete = [(artist, values) for artist, values in rows if np.all(np.isfinite(values))]
            result = project(np.array([values for _, values in complete]))
            items = []
            variance = []
            if result is not None:
                coordinates, variance = result
                items = [
                    SimilarityCoordinate(**self.describe(artist, scope).model_dump(), x=x, y=y)
                    for (artist, _), (x, y) in zip(complete, coordinates, strict=True)
                ]
            return SimilarityMap(
                **scope.model_dump(),
                items=items,
                catalog_count=len(roster),
                excluded_count=len(roster) - len(items),
                explained_variance_ratio=variance,
                unavailable_reason="insufficient_pca_evidence" if result is None else None,
            )

    def cache_summary(self) -> dict[str, CacheSummary]:
        info = self._representation.cache_info()
        total = info.hits + info.misses
        return {
            "similarity_features": CacheSummary(
                hits=info.hits,
                misses=info.misses,
                hit_rate=info.hits / total if total else None,
                entries=info.currsize,
                capacity=info.maxsize,
            )
        }
