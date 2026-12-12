from datetime import date
from enum import IntEnum
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat

from app.schemas.artists import ArtistId, DatasetRecord, Provenance

type QualityStatus = Literal["sufficient", "limited", "unavailable"]
type Score = Annotated[FiniteFloat, Field(ge=0, le=100)]
type FeatureName = Literal[
    "momentum",
    "acceleration",
    "consistency",
    "virality",
    "engagement_quality",
    "cross_platform_spread",
    "audience_loyalty_proxy",
    "growth_sustainability",
    "saturation_risk",
    "market_fit",
    "trend_persistence",
    "anomaly_score",
]
type ScoreDirection = Literal["higher_is_stronger", "higher_is_riskier", "higher_is_more_unusual"]


class AnalysisWindow(IntEnum):
    DAYS_7 = 7
    DAYS_14 = 14
    DAYS_30 = 30
    DAYS_60 = 60
    DAYS_90 = 90


class FeatureDefinition(DatasetRecord):
    name: FeatureName
    raw_unit: str
    description: str
    methodology: str
    normalization: str
    score_direction: ScoreDirection
    required_inputs: list[str]


class Feature(FeatureDefinition):
    raw_value: FiniteFloat | None
    score: Score | None
    window_days: AnalysisWindow
    valid_observations: int
    data_quality: QualityStatus
    unavailable_reason: str | None
    warnings: list[str]
    evidence: dict[str, FiniteFloat]
    evidence_dates: list[date]


class MetricQuality(DatasetRecord):
    valid: int
    missing: int
    invalid: int
    constant: bool


class DataQuality(DatasetRecord):
    status: QualityStatus
    expected_days: int
    observed_days: int
    missing_days: int
    anomaly_baselines: int
    metrics: dict[str, MetricQuality]


class AnomalyEvent(DatasetRecord):
    artist_id: ArtistId
    date: date
    metric: Literal["streams"]
    observed_value: FiniteFloat
    expected_baseline: FiniteFloat
    deviation: FiniteFloat
    robust_z: FiniteFloat
    severity: Score
    direction: Literal["positive", "negative"]
    detection_method: str
    provenance: Provenance


class Signal(DatasetRecord):
    id: str
    severity: Literal["info", "warning", "high"]
    supporting_features: list[FeatureName]
    values: dict[str, FiniteFloat]
    explanation: str


class AnalysisContext(DatasetRecord):
    artist_id: ArtistId
    artist_name: str
    as_of: date
    window_days: AnalysisWindow
    analysis_start_date: date
    analysis_end_date: date
    feature_version: str
    data_source: Literal["synthetic"]
    dataset_id: str
    data_quality: DataQuality
    warnings: list[str]


class ArtistFeatures(AnalysisContext):
    features: list[Feature]


class TrendDNA(ArtistFeatures):
    signals: list[Signal]


class ArtistSignals(AnalysisContext):
    signals: list[Signal]


class ArtistAnomalies(AnalysisContext):
    anomalies: list[AnomalyEvent]


class FeatureDefinitions(DatasetRecord):
    feature_version: str
    definitions: list[FeatureDefinition]
