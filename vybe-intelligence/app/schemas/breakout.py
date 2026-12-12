from datetime import date
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat

from app.schemas.artists import Artist, ArtistId, DatasetRecord, Provenance
from app.schemas.features import (
    AnalysisWindow,
    Feature,
    FeatureName,
    QualityStatus,
    Score,
    ScoreDirection,
)

type Fraction = Annotated[FiniteFloat, Field(ge=0, le=1)]
type Availability = Literal["available", "unadjusted", "unavailable"]
type Category = Literal[
    "low_potential", "moderate_potential", "promising", "high_potential", "exceptional_signals"
]
type RankingKind = Literal["breakout", "momentum"]


class BreakoutContext(DatasetRecord):
    dataset_id: str
    data_source: Literal["synthetic"]
    provenance: Provenance
    as_of: date
    window_days: AnalysisWindow
    feature_version: str
    scoring_version: str
    methodology_type: Literal["descriptive_heuristic"] = "descriptive_heuristic"


class Contribution(DatasetRecord):
    feature: FeatureName
    original_value: Score | None
    scoring_input: Score | None
    configured_weight: Fraction
    effective_weight: Fraction | None
    weighted_contribution: Score | None
    maximum_contribution: Score | None
    weighted_shortfall: Score | None
    availability: Literal["available", "unavailable"]
    score_direction: ScoreDirection
    evidence: dict[str, FiniteFloat]
    explanation: str


class Fragility(DatasetRecord):
    base_score: Score | None
    penalty: Score | None
    maximum_penalty: Score
    final_score: Score | None
    available: bool
    evidence: dict[FeatureName, Score | None]
    explanation: str


class Risk(DatasetRecord):
    id: str
    availability: Literal["present", "not_detected", "unavailable"]
    severity: Literal["moderate", "high"] | None
    evidence: dict[str, FiniteFloat]
    supporting_features: list[FeatureName]
    explanation: str


class DataConfidence(DatasetRecord):
    available_features: list[FeatureName]
    missing_features: list[FeatureName]
    weighted_feature_coverage: Fraction
    required_weighted_coverage: Fraction
    missing_essential_features: list[FeatureName]
    valid_observations: dict[FeatureName, int]
    expected_days: int
    observed_days: int
    anomaly_baselines: int
    quality: QualityStatus
    penalty_available: bool


class BreakoutProfile(BreakoutContext):
    artist_id: ArtistId
    artist_name: str
    availability: Availability
    category: Category | None
    base_score: Score | None
    final_score: Score | None
    contributions: list[Contribution]
    strongest_contributors: list[FeatureName]
    largest_weaknesses: list[FeatureName]
    fragility: Fragility
    risk_factors: list[Risk]
    data_confidence: DataConfidence
    warnings: list[str]


class RankingEntry(DatasetRecord):
    rank: int
    artist: Artist
    score: Score
    base_score: Score | None
    final_score: Score | None
    category: Category | None
    weighted_feature_coverage: Fraction
    quality: QualityStatus


class Ranking(BreakoutContext):
    ranking: RankingKind
    items: list[RankingEntry]
    eligible_count: int
    excluded_count: int
    matching_count: int
    exclusion_counts: dict[str, int]
    minimum_feature_coverage: Fraction
    limit: int
    offset: int


class HistoryPoint(DatasetRecord):
    date: date
    base_score: Score | None
    final_score: Score | None
    penalty: Score | None
    category: Category | None
    weighted_feature_coverage: Fraction
    availability: Availability
    warnings: list[str]


class BreakoutHistory(BreakoutContext):
    artist_id: ArtistId
    start_date: date
    end_date: date
    interval_days: int
    points: list[HistoryPoint]


class SensitivityPoint(DatasetRecord):
    feature: FeatureName
    direction: Literal["increase", "decrease"]
    original_feature_value: Score
    modified_feature_value: Score
    actual_perturbation: FiniteFloat
    original_score: Score | None
    hypothetical_score: Score | None
    score_delta: FiniteFloat | None
    original_penalty: Score | None
    hypothetical_penalty: Score | None
    penalty_delta: FiniteFloat | None
    hypothetical_availability: Availability


class Sensitivity(BreakoutContext):
    artist_id: ArtistId
    perturbation: Score
    availability: Availability
    scenarios: list[SensitivityPoint]
    interpretation: str


class ComparedArtist(DatasetRecord):
    artist: Artist
    breakout: BreakoutProfile
    features: list[Feature]


class ComparisonDifference(DatasetRecord):
    left_artist_id: ArtistId
    right_artist_id: ArtistId
    final_score_delta: FiniteFloat | None


class ArtistComparison(BreakoutContext):
    artists: list[ComparedArtist]
    differences: list[ComparisonDifference]


class CategoryBand(DatasetRecord):
    category: Category
    lower_bound: Score
    upper_bound: Score
    upper_inclusive: bool


class ScoringDefinitions(DatasetRecord):
    scoring_version: str
    feature_version: str
    methodology_type: Literal["descriptive_heuristic"] = "descriptive_heuristic"
    weights: dict[FeatureName, Fraction]
    essential_features: list[FeatureName]
    minimum_weighted_coverage: Fraction
    maximum_fragility_penalty: Score
    low_volume_prior_streams: FiniteFloat
    categories: list[CategoryBand]
    formulas: dict[str, str]
    interpretation: str
