from datetime import date
from typing import Literal

from pydantic import FiniteFloat

from app.schemas.artists import Artist, ArtistId, DatasetRecord, Provenance
from app.schemas.breakout import Fraction
from app.schemas.features import AnalysisWindow, QualityStatus, Score
from app.schemas.forecasting import ForecastModelId, ReliabilityWarning
from app.schemas.similarity import FeatureComparison

type RecommendationCategory = Literal[
    "artist_discovery",
    "growth_monitoring",
    "momentum_validation",
    "audience_engagement",
    "viral_event_followup",
    "growth_sustainability",
    "recovery_monitoring",
    "comparable_artist_research",
    "genre_opportunity",
    "risk_management",
    "data_collection",
]
type Priority = Literal["high", "medium", "low"]
type Urgency = Literal["soon", "next_review", "routine"]
type FindingKind = Literal["opportunity", "risk", "monitoring", "evidence"]
type EvidenceValue = FiniteFloat | str | bool
type EvidenceSource = Literal[
    "trend_dna", "breakout", "lifecycle", "anomaly", "market", "similarity", "forecast", "coverage"
]
type ActionCode = Literal[
    "review_artist",
    "monitor_activity",
    "validate_persistence",
    "audit_engagement",
    "review_post_event",
    "investigate_decline",
    "monitor_recovery",
    "compare_artists",
    "review_genre",
    "collect_observations",
    "validate_forecast",
]


class EvidenceDatum(DatasetRecord):
    metric: str
    value: EvidenceValue
    unit: str
    source: EvidenceSource
    reference_date: date | None = None


class RuleCondition(DatasetRecord):
    metric: str
    operator: Literal["gte", "lte", "lt", "eq"]
    threshold: EvidenceValue


class SuggestedAction(DatasetRecord):
    code: ActionCode
    instruction: str
    requires_validation: bool = True


class RecommendationRule(DatasetRecord):
    rule_id: str
    rule_version: str
    category: RecommendationCategory
    kind: FindingKind
    title: str
    description: str
    suggested_action: SuggestedAction
    priority: Priority
    urgency: Urgency
    time_horizon_days: int
    minimum_stream_coverage: Fraction
    required_conditions: list[RuleCondition]
    limitations: list[str]


class Recommendation(RecommendationRule):
    recommendation_id: str
    artist_id: ArtistId
    rationale: str
    evidence: list[EvidenceDatum]
    related_signals: list[str]
    related_risks: list[str]
    related_artist_ids: list[ArtistId]
    data_quality: QualityStatus
    availability: Literal["available"] = "available"


class RecommendationRisk(DatasetRecord):
    recommendation_id: str
    rule_id: str
    title: str
    priority: Priority
    evidence: list[EvidenceDatum]


class RecommendationForecast(DatasetRecord):
    horizon_days: int
    as_of: date
    model_id: ForecastModelId | None
    fallback_used: bool
    fallback_reason: str | None
    interval_level: int
    predicted_growth_pct: FiniteFloat | None
    growth_lower_pct: FiniteFloat | None
    growth_upper_pct: FiniteFloat | None
    reliable_for_rule: bool
    reliability_warnings: list[ReliabilityWarning]
    limitations: list[str]


class ComparableResearch(DatasetRecord):
    artist_id: ArtistId
    similarity: Score
    methodology_version: str
    shared_characteristics: list[FeatureComparison]
    important_differences: list[FeatureComparison]


class ArtistRecommendations(DatasetRecord):
    artist: Artist
    provenance: Provenance
    as_of: date
    window_days: AnalysisWindow
    methodology_version: str
    data_quality: QualityStatus
    observed_evidence: list[EvidenceDatum]
    forecast_evidence: RecommendationForecast | None
    forecast_unavailable_reason: str | None
    comparables: list[ComparableResearch]
    risks: list[RecommendationRisk]
    assumptions: list[str]
    limitations: list[str]
    items: list[Recommendation]
    matched_count: int
    limit: int


class RecommendationDefinitions(DatasetRecord):
    methodology_version: str
    rules: list[RecommendationRule]
    priority_policy: str
    conflict_policy: str
    forecast_policy: str
    limitations: list[str]
