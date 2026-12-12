from datetime import date
from enum import IntEnum
from typing import Annotated, Literal

from pydantic import Field, FiniteFloat

from app.schemas.artists import Artist, ArtistId, DatasetRecord, Provenance
from app.schemas.breakout import Category, Fraction
from app.schemas.features import QualityStatus

type ForecastMetricName = Literal["streams", "listeners"]
type ForecastModelId = Literal[
    "naive",
    "seasonal_naive",
    "moving_average_7",
    "robust_trend",
    "ets",
    "ridge_global",
    "xgboost_global",
    "ensemble_ets_xgboost",
]
type ModelFamilyName = Literal["baseline", "statistical", "machine_learning", "ensemble"]
type NonNegative = Annotated[FiniteFloat, Field(ge=0)]
type ArtifactStatusName = Literal["available", "missing", "incompatible"]
type EvaluationPeriod = Literal["development", "final_holdout"]
type DirectionClass = Literal["up", "flat", "down"]
type RankingOrder = Literal["expected_growth", "conservative_growth"]
type HorizonRole = Literal["short_term", "suggested_discovery_horizon", "experimental_long_horizon"]
type EvidenceTiming = Literal["available_at_as_of", "postdates_as_of", "not_available"]
type ReliabilityWarning = Literal[
    "synthetic_validation_only",
    "evaluation_unavailable",
    "holdout_evaluation_postdates_as_of",
    "limited_evaluation_origins",
    "experimental_long_horizon",
    "wide_prediction_interval",
    "weak_historical_breakout_precision",
]


class ForecastHorizon(IntEnum):
    DAYS_7 = 7
    DAYS_14 = 14
    DAYS_30 = 30


class IntervalLevel(IntEnum):
    PERCENT_80 = 80
    PERCENT_95 = 95


class ForecastPoint(DatasetRecord):
    date: date
    days_ahead: int
    predicted_value: NonNegative
    lower_bound: NonNegative | None
    upper_bound: NonNegative | None


class HistoricalBaseline(DatasetRecord):
    start_date: date
    end_date: date
    days: int
    observed_days: int
    mean_daily_value: NonNegative | None
    latest_value: NonNegative | None
    latest_date: date | None
    definition: str


class ForecastSummary(DatasetRecord):
    horizon_days: int
    end_of_horizon_value: NonNegative
    mean_predicted_daily_value: NonNegative
    total_predicted_value: NonNegative | None
    total_unavailable_reason: str | None
    end_block_start_date: date
    end_block_end_date: date
    end_block_mean: NonNegative
    end_block_lower: NonNegative | None
    end_block_upper: NonNegative | None
    expected_growth_pct: FiniteFloat | None
    growth_lower_pct: FiniteFloat | None
    growth_upper_pct: FiniteFloat | None
    growth_unavailable_reason: str | None
    growth_definition: str


class AttemptedModel(DatasetRecord):
    model_id: ForecastModelId
    status: Literal["used", "failed", "not_attempted"]
    reason: str | None


class CandidateScore(DatasetRecord):
    model_id: ForecastModelId
    development_macro_mase: FiniteFloat | None
    development_coverage: Fraction


class ModelSelection(DatasetRecord):
    scope: Literal["global_per_metric_and_horizon", "a_priori_default"]
    selected_model: ForecastModelId | None
    preferred_model: ForecastModelId
    used_model: ForecastModelId | None
    fallback_used: bool
    fallback_reason: str | None
    attempted_models: list[AttemptedModel]
    validation_metric: str | None
    selection_reason: str | None
    evaluation_cells: int | None
    candidates: list[CandidateScore]
    selection_cutoff: date | None
    rule_version: str
    explanation: str


class PredictionIntervals(DatasetRecord):
    available: bool
    nominal_level: int
    kind: Literal["prediction_interval"] = "prediction_interval"
    calibration_method: str
    calibration_version: str
    calibration_cutoff: date | None
    calibration_samples_min: int | None
    artist_scale: NonNegative | None
    average_width: NonNegative | None
    holdout_daily_empirical_coverage: Fraction | None
    holdout_end_block_empirical_coverage: Fraction | None
    holdout_mean_relative_width: NonNegative | None
    unavailable_reason: str | None
    interpretation: str


class EvaluationMetrics(DatasetRecord):
    period: Literal["final_holdout"]
    scope: Literal["catalog_aggregate"]
    model_id: ForecastModelId
    horizon_days: int
    series: int
    mae: NonNegative | None
    rmse: NonNegative | None
    wape: NonNegative | None
    macro_wape: NonNegative | None
    mase: NonNegative | None
    directional_accuracy: Fraction | None
    bias: FiniteFloat | None
    percentage_bias: FiniteFloat | None
    naive_mase: NonNegative | None


class EvidenceTimingRecord(DatasetRecord):
    timing: EvidenceTiming
    evaluation_target_end: date | None
    explanation: str


class ForecastAccuracyEvidence(DatasetRecord):
    available: bool
    unavailable_reason: str | None
    evaluation_scope: Literal["catalog_aggregate_per_metric_and_horizon"] = (
        "catalog_aggregate_per_metric_and_horizon"
    )
    evaluation_dataset_type: Literal["canonical_synthetic_final_holdout"] = (
        "canonical_synthetic_final_holdout"
    )
    model_id: ForecastModelId | None
    evaluation_origin_count: int | None
    evaluation_forecast_count: int | None
    wape: NonNegative | None
    macro_wape: NonNegative | None
    mase: NonNegative | None
    median_mase: NonNegative | None
    naive_mase: NonNegative | None
    relative_mase_reduction_vs_naive: FiniteFloat | None
    directional_accuracy: Fraction | None
    always_flat_directional_accuracy: Fraction | None


class IntervalCalibrationEvidence(DatasetRecord):
    available: bool
    unavailable_reason: str | None
    nominal_interval_level: int
    empirical_interval_coverage: Fraction | None
    end_block_empirical_coverage: Fraction | None
    evaluated_daily_points: int | None
    interval_relative_width: NonNegative | None
    forecast_interval_relative_width: NonNegative | None
    coverage_semantics: str


class RankingEvidence(DatasetRecord):
    available: bool
    unavailable_reason: str | None
    ordering: str
    evaluation_dataset_type: Literal["canonical_synthetic_final_holdout"] = (
        "canonical_synthetic_final_holdout"
    )
    evaluation_origin_count: int | None
    breakout_event_definition: str
    precision_at_10: Fraction | None
    recall_at_10: Fraction | None
    spearman: FiniteFloat | None
    best_reference_ordering: str | None
    best_reference_precision_at_10: Fraction | None


class ForecastReliability(DatasetRecord):
    reliability_version: str
    input_data_status: QualityStatus
    evidence_timing: EvidenceTimingRecord
    historical_accuracy: ForecastAccuracyEvidence
    interval_calibration: IntervalCalibrationEvidence
    historical_ranking: RankingEvidence
    horizon_role: HorizonRole
    suggested_discovery_horizon_days: int
    point_forecast_semantics: str
    validation_limitations: list[str]
    reliability_warnings: list[ReliabilityWarning]
    interpretation: str


class RankingReliability(DatasetRecord):
    reliability_version: str
    evidence_timing: EvidenceTimingRecord
    historical_ranking: RankingEvidence
    horizon_role: HorizonRole
    suggested_discovery_horizon_days: int
    ranking_value_semantics: str
    validation_limitations: list[str]
    reliability_warnings: list[ReliabilityWarning]
    interpretation: str


class ForecastDataQuality(DatasetRecord):
    status: QualityStatus
    history_days: int
    observed_days: int
    missing_days: int
    recent_window_days: int
    recent_observed_days: int


class ForecastContext(DatasetRecord):
    artist_id: ArtistId
    artist_name: str
    metric: ForecastMetricName
    metric_unit: str
    metric_semantics: str
    dataset_id: str
    data_source: Literal["synthetic"]
    provenance: Provenance
    forecasting_version: str
    experimental: Literal[True] = True


class ArtistForecast(ForecastContext):
    as_of: date
    horizon_days: int
    forecast_start_date: date
    forecast_end_date: date
    feature_schema_version: str
    availability: Literal["available", "unavailable"]
    unavailable_reason: str | None
    model_id: ForecastModelId | None
    model_version: str | None
    model_family: ModelFamilyName | None
    training_cutoff: date | None
    training_cutoff_semantics: str | None
    model_selection: ModelSelection
    historical_baseline: HistoricalBaseline
    forecast_points: list[ForecastPoint]
    forecast_summary: ForecastSummary | None
    prediction_intervals: PredictionIntervals
    evaluation_metrics: EvaluationMetrics | None
    data_quality: ForecastDataQuality
    warnings: list[str]
    interpretation: str
    reliability: ForecastReliability


class EvaluationPoint(DatasetRecord):
    date: date
    days_ahead: int
    predicted_value: NonNegative
    lower_bound: NonNegative | None
    upper_bound: NonNegative | None
    actual_value: NonNegative


class OriginEvaluation(DatasetRecord):
    forecast_origin: date
    model_id: ForecastModelId
    baseline_mean_daily_value: NonNegative | None
    points: list[EvaluationPoint]
    mae: NonNegative
    wape: NonNegative | None
    mase: NonNegative | None
    naive_mae: NonNegative | None
    naive_mase: NonNegative | None
    predicted_direction: DirectionClass | None
    actual_direction: DirectionClass | None
    interval_level: int
    interval_hits: int | None


class ArtistForecastEvaluation(ForecastContext):
    horizon_days: int
    period: Literal["final_holdout"] = "final_holdout"
    analysis_mode: Literal["retrospective"] = "retrospective"
    availability: Literal["available", "unavailable"]
    unavailable_reason: str | None
    selected_model: ForecastModelId | None
    origins: list[OriginEvaluation]
    catalog_metrics: EvaluationMetrics | None
    interpretation: str


class MetricDescription(DatasetRecord):
    metric: ForecastMetricName
    unit: str
    semantics: str
    additive_total: bool


class ModelDescription(DatasetRecord):
    model_id: ForecastModelId
    family: ModelFamilyName
    version: str
    complexity_rank: int
    description: str
    requires_artifact: bool
    selected_for: list[str]


class ArtifactRecord(DatasetRecord):
    metric: ForecastMetricName
    model_id: ForecastModelId
    training_start: date
    training_cutoff: date
    training_rows: int
    path: str
    sha256: str
    loaded: bool


class ServingSnapshotRecord(DatasetRecord):
    available: bool
    as_of: date | None
    entries: int
    path: str | None
    sha256: str | None
    issues: list[str]
    semantics: str


class ForecastingModels(DatasetRecord):
    forecasting_version: str
    feature_schema_version: str
    calibration_version: str
    selection_rule_version: str
    dataset_id: str | None
    artifact_status: ArtifactStatusName
    artifact_issues: list[str]
    selection_cutoff: date | None
    supported_metrics: list[MetricDescription]
    horizons: list[int]
    interval_levels: list[int]
    models: list[ModelDescription]
    artifacts: list[ArtifactRecord]
    fallback_chain: list[ForecastModelId]
    a_priori_default: ForecastModelId
    serving_snapshot: ServingSnapshotRecord
    dependencies: dict[str, str]


class LeaderboardEntry(DatasetRecord):
    rank: int
    model_id: ForecastModelId
    family: ModelFamilyName
    selected: bool
    series: int
    points: int
    coverage: Fraction
    mae: NonNegative | None
    rmse: NonNegative | None
    wape: NonNegative | None
    macro_wape: NonNegative | None
    mase: NonNegative | None
    median_mase: NonNegative | None
    bias: FiniteFloat | None
    percentage_bias: FiniteFloat | None
    directional_accuracy: Fraction | None
    interval_80_daily_coverage: Fraction | None
    interval_95_daily_coverage: Fraction | None


class ForecastLeaderboard(DatasetRecord):
    metric: ForecastMetricName
    horizon_days: int
    period: EvaluationPeriod
    dataset_id: str
    data_source: Literal["synthetic"]
    forecasting_version: str
    ranking_metric: Literal["macro_mase"]
    origins: list[date]
    eligible_cells: int
    common_cells: int
    selected_model: ForecastModelId
    always_flat_directional_accuracy: Fraction | None
    actual_direction_counts: dict[DirectionClass, int]
    entries: list[LeaderboardEntry]
    interpretation: str


class SplitDefinition(DatasetRecord):
    dataset_start: date
    dataset_end: date
    development_origins: list[date]
    development_target_end: date
    holdout_origins: dict[str, list[date]]
    selection_cutoff: date


class ForecastingDefinitions(DatasetRecord):
    forecasting_version: str
    feature_schema_version: str
    calibration_version: str
    selection_rule_version: str
    ranking_version: str
    horizons: list[int]
    interval_levels: list[int]
    metrics: list[MetricDescription]
    models: list[ModelDescription]
    fallback_chain: list[ForecastModelId]
    a_priori_default: ForecastModelId
    split: SplitDefinition | None
    feature_groups: dict[str, list[str]]
    formulas: dict[str, str]
    interval_interpretation: str
    selection_rule: str
    leakage_controls: list[str]
    limitations: list[str]
    reliability_version: str
    reliability_rules: dict[str, str]
    suggested_discovery_horizon_days: int
    recommended_display_interval_level: int
    output_semantics: dict[str, str]


class PredictiveRankingEntry(DatasetRecord):
    rank: int
    artist: Artist
    model_id: ForecastModelId
    ranking_value: FiniteFloat
    expected_growth_pct: FiniteFloat
    conservative_growth_pct: FiniteFloat | None
    baseline_mean_daily_value: NonNegative
    predicted_end_block_mean: NonNegative
    end_block_lower: NonNegative | None
    end_block_upper: NonNegative | None
    predicted_total: NonNegative | None
    descriptive_breakout_score: FiniteFloat | None
    descriptive_breakout_category: Category | None
    data_quality: QualityStatus
    explanation: str
    warnings: list[str]


class PredictiveRanking(DatasetRecord):
    metric: ForecastMetricName
    metric_unit: str
    horizon_days: int
    as_of: date
    dataset_id: str
    data_source: Literal["synthetic"]
    provenance: Provenance
    forecasting_version: str
    ranking_version: str
    order_by: RankingOrder
    minimum_activity: NonNegative
    interval_level: int
    items: list[PredictiveRankingEntry]
    eligible_count: int
    matching_count: int
    excluded_count: int
    exclusion_counts: dict[str, int]
    limit: int
    offset: int
    ranking_definition: str
    experimental: Literal[True] = True
    interpretation: str
    reliability: RankingReliability


class GrowthDistribution(DatasetRecord):
    minimum: FiniteFloat
    lower_quartile: FiniteFloat
    median: FiniteFloat
    upper_quartile: FiniteFloat
    maximum: FiniteFloat


class ForecastingSummary(DatasetRecord):
    metric: ForecastMetricName
    horizon_days: int
    as_of: date
    dataset_id: str
    data_source: Literal["synthetic"]
    forecasting_version: str
    artifact_status: ArtifactStatusName
    artist_count: int
    available_count: int
    unavailable_count: int
    unavailable_reasons: dict[str, int]
    models_used: dict[str, int]
    fallback_count: int
    interval_available_count: int
    expected_growth_pct: GrowthDistribution | None
    growth_direction_counts: dict[DirectionClass, int]
    experimental: Literal[True] = True
