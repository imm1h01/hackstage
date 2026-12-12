from datetime import date
from typing import Literal

from pydantic import FiniteFloat

from app.schemas.artists import Artist, DatasetRecord, Provenance
from app.schemas.breakout import Fraction
from app.schemas.features import AnalysisWindow, FeatureName, QualityStatus, Score, ScoreDirection
from app.schemas.lifecycle import LifecycleState

type SimilarityMode = Literal["behavioral", "trajectory", "hybrid"]


class BehavioralFeature(DatasetRecord):
    name: FeatureName
    weight: Fraction
    score_direction: ScoreDirection


class SimilarityDefinitions(DatasetRecord):
    methodology_version: str
    feature_version: str
    modes: dict[SimilarityMode, str]
    hybrid_weights: dict[SimilarityMode, Fraction]
    behavioral_features: list[BehavioralFeature]
    minimum_comparable_features: int
    minimum_feature_coverage: Fraction
    minimum_paired_days: int
    minimum_trajectory_coverage: Fraction
    trajectory_metric: Literal["streams"]
    trajectory_correlation_weight: Fraction
    trajectory_log_distance_scale: FiniteFloat
    trajectory_minimum_log_std: FiniteFloat
    score_interpretation: str
    map_method: str
    limitations: list[str]


class SimilarityScope(DatasetRecord):
    provenance: Provenance
    as_of: date
    window_days: AnalysisWindow
    methodology_version: str
    feature_version: str


class SimilarityArtist(DatasetRecord):
    artist: Artist
    data_quality: QualityStatus
    lifecycle_state: LifecycleState | None
    breakout_score: Score | None


class FeatureComparison(BehavioralFeature):
    left_score: Score
    right_score: Score
    left_raw_value: FiniteFloat | None
    right_raw_value: FiniteFloat | None
    raw_unit: str
    score_difference: FiniteFloat
    absolute_score_difference: Score
    explanation: str


class TrajectoryEvidence(DatasetRecord):
    metric: Literal["streams"]
    expected_days: int
    paired_days: int
    coverage: Fraction
    pearson_correlation: FiniteFloat | None
    centered_log_rmse: FiniteFloat | None
    left_median_streams: FiniteFloat | None
    right_median_streams: FiniteFloat | None


class SimilarityEvidence(DatasetRecord):
    mode: SimilarityMode
    overall_similarity: Score | None
    behavioral_similarity: Score | None
    trajectory_similarity: Score | None
    comparable_feature_count: int
    feature_coverage: Fraction
    trajectory: TrajectoryEvidence
    strongest_shared_characteristics: list[FeatureComparison]
    largest_observed_differences: list[FeatureComparison]
    unavailable_reason: str | None
    warnings: list[str]


class ArtistSimilarity(SimilarityScope):
    left: SimilarityArtist
    right: SimilarityArtist
    similarity: SimilarityEvidence
    comparable_features: list[FeatureComparison]


class SimilarArtistMatch(DatasetRecord):
    rank: int
    artist: SimilarityArtist
    similarity: SimilarityEvidence


class SimilarArtists(SimilarityScope):
    query_artist: SimilarityArtist
    mode: SimilarityMode
    items: list[SimilarArtistMatch]
    matching_count: int
    eligible_count: int
    excluded_count: int
    exclusion_counts: dict[str, int]
    limit: int
    offset: int


class SimilarityCoordinate(SimilarityArtist):
    x: FiniteFloat
    y: FiniteFloat


class SimilarityMap(SimilarityScope):
    items: list[SimilarityCoordinate]
    catalog_count: int
    excluded_count: int
    explained_variance_ratio: list[Fraction]
    unavailable_reason: str | None
