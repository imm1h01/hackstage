/** ISO 8601 calendar date serialized as YYYY-MM-DD. */
export type ISODate = string;

export type ArtistSection =
  | "activity" | "trend_dna" | "breakout" | "lifecycle" | "signals" | "anomalies"
  | "forecast" | "similarity" | "market" | "recommendations";
export type CatalogSection = "breakout" | "market" | "lifecycle";
export type SectionStatus =
  | "available" | "unavailable" | "not_requested" | "insufficient_data" | "error";
export interface AnalyticalSection<T> {
  status: SectionStatus;
  reason: string | null;
  data: T | null;
}

export interface ActivitySummary {
  start_date: ISODate;
  end_date: ISODate;
  expected_observations: number;
  observed_observations: number;
  coverage: number;
  observed_streams: number | null;
  average_daily_observed_streams: number | null;
  latest_observed_date: ISODate | null;
  latest_observed_streams: number | null;
}

export interface IntelligenceSections {
  activity: AnalyticalSection<ActivitySummary>;
  trend_dna: AnalyticalSection<TrendDNA>;
  breakout: AnalyticalSection<BreakoutProfile>;
  lifecycle: AnalyticalSection<LifecycleProfile>;
  signals: AnalyticalSection<ArtistSignals>;
  anomalies: AnalyticalSection<ArtistAnomalies>;
  forecast: AnalyticalSection<ArtistForecast>;
  similarity: AnalyticalSection<SimilarArtists>;
  market: AnalyticalSection<CatalogCohort>;
  recommendations: AnalyticalSection<ArtistRecommendations>;
}

export interface IntelligenceContext {
  intelligence_version: string;
  provenance: Provenance;
  dataset_id: string;
  dataset_revision: string;
  data_source: "synthetic";
  as_of: ISODate;
  window_days: AnalysisWindow;
}

export interface ArtistIntelligence extends IntelligenceContext {
  artist: Artist;
  artist_id: string;
  artist_name: string;
  forecast_horizon_days: ForecastHorizon;
  interval_level: IntervalLevel;
  availability: "available" | "partial" | "insufficient_data" | "unavailable";
  requested_sections: ArtistSection[];
  sections: IntelligenceSections;
  warnings: string[];
  limitations: string[];
}

export interface CatalogActivity {
  observed_artist_days: number;
  expected_artist_days: number;
  observation_coverage: number;
  observed_streams: number | null;
  observed_day_count: number;
  average_daily_observed_streams: number | null;
  comparable_artist_count: number;
  previous_daily_streams: number | null;
  recent_daily_streams: number | null;
  comparable_growth_pct: number | null;
}

export interface CatalogOverview extends IntelligenceContext {
  dataset: DatasetSummary;
  genre_artist_counts: Record<string, number>;
  country_artist_counts: Record<string, number>;
  activity: CatalogActivity;
  breakout: AnalyticalSection<RankingEntry[]>;
  market: AnalyticalSection<CatalogCohort[]>;
  lifecycle: AnalyticalSection<Partial<Record<LifecycleState, number>>>;
  unavailable_metrics: Record<string, string>;
  limitations: string[];
}

export interface ModuleCapability {
  version: string | null;
  status: "available" | "unavailable" | "degraded" | "disabled";
  experimental: boolean;
}

export interface SystemCapabilities {
  backend_available: true;
  dataset_available: boolean;
  data_source: "synthetic" | null;
  dataset_id: string | null;
  dataset_revision: string | null;
  forecast_artifacts: "available" | "missing" | "incompatible" | "not_configured";
  forecast_snapshot_available: boolean;
  modules: Record<string, ModuleCapability>;
  analysis_windows: AnalysisWindow[];
  forecast_horizons: ForecastHorizon[];
  forecast_metrics: ForecastMetricName[];
  interval_levels: IntervalLevel[];
  similarity_modes: SimilarityMode[];
  default_artist_sections: ArtistSection[];
  artist_sections: ArtistSection[];
  catalog_sections: CatalogSection[];
  unavailable_metrics: Record<string, string>;
}

export type RecommendationCategory =
  | "artist_discovery" | "growth_monitoring" | "momentum_validation" | "audience_engagement"
  | "viral_event_followup" | "growth_sustainability" | "recovery_monitoring"
  | "comparable_artist_research" | "genre_opportunity" | "risk_management" | "data_collection";
export type RecommendationPriority = "high" | "medium" | "low";
export type RecommendationUrgency = "soon" | "next_review" | "routine";
export type RecommendationKind = "opportunity" | "risk" | "monitoring" | "evidence";
export type RecommendationEvidenceValue = number | string | boolean;
export type RecommendationEvidenceSource =
  | "trend_dna" | "breakout" | "lifecycle" | "anomaly" | "market" | "similarity"
  | "forecast" | "coverage";
export type RecommendationActionCode =
  | "review_artist" | "monitor_activity" | "validate_persistence" | "audit_engagement"
  | "review_post_event" | "investigate_decline" | "monitor_recovery" | "compare_artists"
  | "review_genre" | "collect_observations" | "validate_forecast";

export interface EvidenceDatum {
  metric: string;
  value: RecommendationEvidenceValue;
  unit: string;
  source: RecommendationEvidenceSource;
  reference_date: ISODate | null;
}

export interface RuleCondition {
  metric: string;
  operator: "gte" | "lte" | "lt" | "eq";
  threshold: RecommendationEvidenceValue;
}

export interface SuggestedAction {
  code: RecommendationActionCode;
  instruction: string;
  requires_validation: boolean;
}

export interface RecommendationRule {
  rule_id: string;
  rule_version: string;
  category: RecommendationCategory;
  kind: RecommendationKind;
  title: string;
  description: string;
  suggested_action: SuggestedAction;
  priority: RecommendationPriority;
  urgency: RecommendationUrgency;
  time_horizon_days: number;
  minimum_stream_coverage: number;
  required_conditions: RuleCondition[];
  limitations: string[];
}

export interface Recommendation extends RecommendationRule {
  recommendation_id: string;
  artist_id: string;
  rationale: string;
  evidence: EvidenceDatum[];
  related_signals: string[];
  related_risks: string[];
  related_artist_ids: string[];
  data_quality: QualityStatus;
  availability: "available";
}

export interface RecommendationRisk {
  recommendation_id: string;
  rule_id: string;
  title: string;
  priority: RecommendationPriority;
  evidence: EvidenceDatum[];
}

export interface RecommendationForecast {
  horizon_days: number;
  as_of: ISODate;
  model_id: ForecastModelId | null;
  fallback_used: boolean;
  fallback_reason: string | null;
  interval_level: number;
  predicted_growth_pct: number | null;
  growth_lower_pct: number | null;
  growth_upper_pct: number | null;
  reliable_for_rule: boolean;
  reliability_warnings: ReliabilityWarning[];
  limitations: string[];
}

export interface ComparableResearch {
  artist_id: string;
  similarity: number;
  methodology_version: string;
  shared_characteristics: FeatureComparison[];
  important_differences: FeatureComparison[];
}

export interface ArtistRecommendations {
  artist: Artist;
  provenance: Provenance;
  as_of: ISODate;
  window_days: AnalysisWindow;
  methodology_version: string;
  data_quality: QualityStatus;
  observed_evidence: EvidenceDatum[];
  forecast_evidence: RecommendationForecast | null;
  forecast_unavailable_reason: string | null;
  comparables: ComparableResearch[];
  risks: RecommendationRisk[];
  assumptions: string[];
  limitations: string[];
  items: Recommendation[];
  matched_count: number;
  limit: number;
}

export interface RecommendationDefinitions {
  methodology_version: string;
  rules: RecommendationRule[];
  priority_policy: string;
  conflict_policy: string;
  forecast_policy: string;
  limitations: string[];
}

export interface MarketScope {
  provenance: Provenance;
  methodology_version: string;
  as_of: ISODate;
  window_days: AnalysisWindow;
  start_date: ISODate;
}

export interface MarketDefinitions {
  methodology_version: string;
  minimum_score_artists: number;
  minimum_cohort_coverage: number;
  score_weights: Record<string, number>;
  metrics: Record<string, string>;
  unavailable_metrics: Record<string, string>;
  methods: Record<string, string>;
  signal_rules: Record<string, string>;
}

export interface Distribution {
  count: number;
  p25: number | null;
  median: number | null;
  p75: number | null;
}

export interface CatalogConcentration {
  eligible_artists: number;
  eligible_streams: number | null;
  top_artist_share: number | null;
  top_three_share: number | null;
  hhi: number | null;
}

export interface OpportunityContribution {
  feature: string;
  raw_value: number | null;
  score: number | null;
  configured_weight: number;
  effective_weight: number | null;
  contribution: number | null;
}

export interface CatalogScore {
  base_score: number | null;
  final_score: number | null;
  coverage: number;
  eligible_artists: number;
  contributions: OpportunityContribution[];
  unavailable_reason: string | null;
}

export interface MarketSignal {
  category: string;
  kind: "opportunity" | "risk" | "evidence";
  evidence: Record<string, number>;
  representative_artist_ids: string[];
}

export interface CatalogCohort {
  dimension: "genre" | "country";
  cohort: string;
  artist_count: number;
  eligible_artist_count: number;
  observation_coverage: number;
  cohort_coverage: number;
  observed_streams: number | null;
  observed_day_count: number;
  average_daily_observed_streams: number | null;
  previous_daily_streams: number | null;
  recent_daily_streams: number | null;
  aggregate_growth_pct: number | null;
  artist_growth_pct: Distribution;
  positive_growth_breadth: number | null;
  growing_artists: number;
  declining_artists: number;
  median_momentum: number | null;
  median_acceleration: number | null;
  median_trend_persistence: number | null;
  breakout_scores: Distribution;
  top_positive_change_share: number | null;
  catalog_concentration: CatalogConcentration;
  opportunity_score: CatalogScore;
  signals: MarketSignal[];
  warnings: string[];
}

export interface CohortDetail extends CatalogCohort {
  genre_artist_counts: Record<string, number>;
  lifecycle_distribution: Partial<Record<LifecycleState, number>>;
}

export interface MarketCohortDetail extends MarketScope {
  item: CohortDetail;
}

export interface MarketCohortPage extends MarketScope {
  items: CohortDetail[];
  total: number;
  limit: number;
  offset: number;
}

export interface MarketOpportunityPage extends MarketScope {
  items: CatalogCohort[];
  total: number;
  limit: number;
  offset: number;
}

export interface MarketTrendPoint {
  date: ISODate;
  contributing_artists: number;
  observed_streams: number | null;
  average_streams_per_contributing_artist: number | null;
  coverage: number;
  missing_observations: number;
  incomplete: boolean;
  comparable_streams: number | null;
}

export interface MarketTrends extends MarketScope {
  genre: string | null;
  country: string | null;
  artist_count: number;
  comparable_artist_count: number;
  points: MarketTrendPoint[];
}

export type SimilarityMode = "behavioral" | "trajectory" | "hybrid";

export interface BehavioralFeature {
  name: FeatureName;
  weight: number;
  score_direction: ScoreDirection;
}

export interface SimilarityDefinitions {
  methodology_version: string;
  feature_version: string;
  modes: Record<SimilarityMode, string>;
  hybrid_weights: Partial<Record<SimilarityMode, number>>;
  behavioral_features: BehavioralFeature[];
  minimum_comparable_features: number;
  minimum_feature_coverage: number;
  minimum_paired_days: number;
  minimum_trajectory_coverage: number;
  trajectory_metric: "streams";
  trajectory_correlation_weight: number;
  trajectory_log_distance_scale: number;
  trajectory_minimum_log_std: number;
  score_interpretation: string;
  map_method: string;
  limitations: string[];
}

export interface SimilarityScope {
  provenance: Provenance;
  as_of: ISODate;
  window_days: AnalysisWindow;
  methodology_version: string;
  feature_version: string;
}

export interface SimilarityArtist {
  artist: Artist;
  data_quality: QualityStatus;
  lifecycle_state: LifecycleState | null;
  breakout_score: number | null;
}

export interface FeatureComparison extends BehavioralFeature {
  left_score: number;
  right_score: number;
  left_raw_value: number | null;
  right_raw_value: number | null;
  raw_unit: string;
  score_difference: number;
  absolute_score_difference: number;
  explanation: string;
}

export interface TrajectoryEvidence {
  metric: "streams";
  expected_days: number;
  paired_days: number;
  coverage: number;
  pearson_correlation: number | null;
  centered_log_rmse: number | null;
  left_median_streams: number | null;
  right_median_streams: number | null;
}

export interface SimilarityEvidence {
  mode: SimilarityMode;
  overall_similarity: number | null;
  behavioral_similarity: number | null;
  trajectory_similarity: number | null;
  comparable_feature_count: number;
  feature_coverage: number;
  trajectory: TrajectoryEvidence;
  strongest_shared_characteristics: FeatureComparison[];
  largest_observed_differences: FeatureComparison[];
  unavailable_reason: string | null;
  warnings: string[];
}

export interface ArtistSimilarity extends SimilarityScope {
  left: SimilarityArtist;
  right: SimilarityArtist;
  similarity: SimilarityEvidence;
  comparable_features: FeatureComparison[];
}

export interface SimilarArtistMatch {
  rank: number;
  artist: SimilarityArtist;
  similarity: SimilarityEvidence;
}

export interface SimilarArtists extends SimilarityScope {
  query_artist: SimilarityArtist;
  mode: SimilarityMode;
  items: SimilarArtistMatch[];
  matching_count: number;
  eligible_count: number;
  excluded_count: number;
  exclusion_counts: Record<string, number>;
  limit: number;
  offset: number;
}

export interface SimilarityCoordinate extends SimilarityArtist {
  x: number;
  y: number;
}

export interface SimilarityMap extends SimilarityScope {
  items: SimilarityCoordinate[];
  catalog_count: number;
  excluded_count: number;
  explained_variance_ratio: number[];
  unavailable_reason: string | null;
}

export interface Provenance {
  source: "synthetic";
  dataset_id: string;
  generator_version: string;
  description: string;
}

export interface Artist {
  artist_id: string;
  name: string;
  genre: string;
  country: string;
}

export interface Observation {
  artist_id: string;
  date: ISODate;
  streams: number;
  listeners: number;
  saves: number;
}

export interface Page<T> {
  provenance: Provenance;
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type ArtistPage = Page<Artist>;
export type ArtistHistory = Page<Observation>;

export interface ArtistProfile {
  provenance: Provenance;
  artist: Artist;
}

export interface ArtistExport {
  provenance: Provenance;
  artists: Artist[];
}

export interface DatasetSummary {
  provenance: Provenance;
  artist_count: number;
  observation_count: number;
  days_per_artist: number;
  profile_count: number;
  start_date: ISODate;
  end_date: ISODate;
}

export interface ErrorResponse {
  detail: string;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
}

export interface SystemInfoResponse {
  name: string;
  version: string;
  environment: string;
  modules: string[];
  data_mode: "not_configured" | "synthetic";
}

export type AnalysisWindow = 7 | 14 | 30 | 60 | 90;
export type QualityStatus = "sufficient" | "limited" | "unavailable";
export type ScoreDirection =
  | "higher_is_stronger"
  | "higher_is_riskier"
  | "higher_is_more_unusual";
export type FeatureName =
  | "momentum"
  | "acceleration"
  | "consistency"
  | "virality"
  | "engagement_quality"
  | "cross_platform_spread"
  | "audience_loyalty_proxy"
  | "growth_sustainability"
  | "saturation_risk"
  | "market_fit"
  | "trend_persistence"
  | "anomaly_score";

export interface FeatureDefinition {
  name: FeatureName;
  raw_unit: string;
  description: string;
  methodology: string;
  normalization: string;
  score_direction: ScoreDirection;
  required_inputs: string[];
}

export interface Feature extends FeatureDefinition {
  raw_value: number | null;
  score: number | null;
  window_days: AnalysisWindow;
  valid_observations: number;
  data_quality: QualityStatus;
  unavailable_reason: string | null;
  warnings: string[];
  evidence: Record<string, number>;
  evidence_dates: ISODate[];
}

export interface MetricQuality {
  valid: number;
  missing: number;
  invalid: number;
  constant: boolean;
}

export interface DataQuality {
  status: QualityStatus;
  expected_days: number;
  observed_days: number;
  missing_days: number;
  anomaly_baselines: number;
  metrics: Record<string, MetricQuality>;
}

export interface AnomalyEvent {
  artist_id: string;
  date: ISODate;
  metric: "streams";
  observed_value: number;
  expected_baseline: number;
  deviation: number;
  robust_z: number;
  severity: number;
  direction: "positive" | "negative";
  detection_method: string;
  provenance: Provenance;
}

export interface Signal {
  id: string;
  severity: "info" | "warning" | "high";
  supporting_features: FeatureName[];
  values: Record<string, number>;
  explanation: string;
}

export interface AnalysisContext {
  artist_id: string;
  artist_name: string;
  as_of: ISODate;
  window_days: AnalysisWindow;
  analysis_start_date: ISODate;
  analysis_end_date: ISODate;
  feature_version: string;
  data_source: "synthetic";
  dataset_id: string;
  data_quality: DataQuality;
  warnings: string[];
}

export interface ArtistFeatures extends AnalysisContext {
  features: Feature[];
}

export interface TrendDNA extends ArtistFeatures {
  signals: Signal[];
}

export interface ArtistSignals extends AnalysisContext {
  signals: Signal[];
}

export interface ArtistAnomalies extends AnalysisContext {
  anomalies: AnomalyEvent[];
}

export interface FeatureDefinitions {
  feature_version: string;
  definitions: FeatureDefinition[];
}

export type FeatureSummary = Page<TrendDNA>;

export type BreakoutAvailability = "available" | "unadjusted" | "unavailable";
export type BreakoutCategory =
  | "low_potential"
  | "moderate_potential"
  | "promising"
  | "high_potential"
  | "exceptional_signals";

export interface BreakoutContext {
  dataset_id: string;
  data_source: "synthetic";
  provenance: Provenance;
  as_of: ISODate;
  window_days: AnalysisWindow;
  feature_version: string;
  scoring_version: string;
  methodology_type: "descriptive_heuristic";
}

export interface Contribution {
  feature: FeatureName;
  original_value: number | null;
  scoring_input: number | null;
  configured_weight: number;
  effective_weight: number | null;
  weighted_contribution: number | null;
  maximum_contribution: number | null;
  weighted_shortfall: number | null;
  availability: "available" | "unavailable";
  score_direction: ScoreDirection;
  evidence: Record<string, number>;
  explanation: string;
}

export interface Fragility {
  base_score: number | null;
  penalty: number | null;
  maximum_penalty: number;
  final_score: number | null;
  available: boolean;
  evidence: Partial<Record<FeatureName, number | null>>;
  explanation: string;
}

export interface Risk {
  id: string;
  availability: "present" | "not_detected" | "unavailable";
  severity: "moderate" | "high" | null;
  evidence: Record<string, number>;
  supporting_features: FeatureName[];
  explanation: string;
}

export interface DataConfidence {
  available_features: FeatureName[];
  missing_features: FeatureName[];
  weighted_feature_coverage: number;
  required_weighted_coverage: number;
  missing_essential_features: FeatureName[];
  valid_observations: Partial<Record<FeatureName, number>>;
  expected_days: number;
  observed_days: number;
  anomaly_baselines: number;
  quality: QualityStatus;
  penalty_available: boolean;
}

export interface BreakoutProfile extends BreakoutContext {
  artist_id: string;
  artist_name: string;
  availability: BreakoutAvailability;
  category: BreakoutCategory | null;
  base_score: number | null;
  final_score: number | null;
  contributions: Contribution[];
  strongest_contributors: FeatureName[];
  largest_weaknesses: FeatureName[];
  fragility: Fragility;
  risk_factors: Risk[];
  data_confidence: DataConfidence;
  warnings: string[];
}

export interface RankingEntry {
  rank: number;
  artist: Artist;
  score: number;
  base_score: number | null;
  final_score: number | null;
  category: BreakoutCategory | null;
  weighted_feature_coverage: number;
  quality: QualityStatus;
}

export interface Ranking extends BreakoutContext {
  ranking: "breakout" | "momentum";
  items: RankingEntry[];
  eligible_count: number;
  excluded_count: number;
  matching_count: number;
  exclusion_counts: Record<string, number>;
  minimum_feature_coverage: number;
  limit: number;
  offset: number;
}

export interface HistoryPoint {
  date: ISODate;
  base_score: number | null;
  final_score: number | null;
  penalty: number | null;
  category: BreakoutCategory | null;
  weighted_feature_coverage: number;
  availability: BreakoutAvailability;
  warnings: string[];
}

export interface BreakoutHistory extends BreakoutContext {
  artist_id: string;
  start_date: ISODate;
  end_date: ISODate;
  interval_days: number;
  points: HistoryPoint[];
}

export interface SensitivityPoint {
  feature: FeatureName;
  direction: "increase" | "decrease";
  original_feature_value: number;
  modified_feature_value: number;
  actual_perturbation: number;
  original_score: number | null;
  hypothetical_score: number | null;
  score_delta: number | null;
  original_penalty: number | null;
  hypothetical_penalty: number | null;
  penalty_delta: number | null;
  hypothetical_availability: BreakoutAvailability;
}

export interface Sensitivity extends BreakoutContext {
  artist_id: string;
  perturbation: number;
  availability: BreakoutAvailability;
  scenarios: SensitivityPoint[];
  interpretation: string;
}

export interface ComparedArtist {
  artist: Artist;
  breakout: BreakoutProfile;
  features: Feature[];
}

export interface ComparisonDifference {
  left_artist_id: string;
  right_artist_id: string;
  final_score_delta: number | null;
}

export interface ArtistComparison extends BreakoutContext {
  artists: ComparedArtist[];
  differences: ComparisonDifference[];
}

export interface CategoryBand {
  category: BreakoutCategory;
  lower_bound: number;
  upper_bound: number;
  upper_inclusive: boolean;
}

export interface ScoringDefinitions {
  scoring_version: string;
  feature_version: string;
  methodology_type: "descriptive_heuristic";
  weights: Partial<Record<FeatureName, number>>;
  essential_features: FeatureName[];
  minimum_weighted_coverage: number;
  maximum_fragility_penalty: number;
  low_volume_prior_streams: number;
  categories: CategoryBand[];
  formulas: Record<string, string>;
  interpretation: string;
}

export interface LatencySummary {
  count: number;
  mean_ms: number | null;
  max_ms: number | null;
}

export interface CacheSummary {
  hits: number;
  misses: number;
  hit_rate: number | null;
  entries: number;
  capacity: number;
}

export interface TelemetrySummary {
  uptime_seconds: number;
  request_count: number;
  error_count: number;
  error_rate: number | null;
  http_latency: LatencySummary;
  requests_by_route: Record<string, number>;
  operations: Record<string, LatencySummary>;
  caches: Record<string, CacheSummary>;
  lifecycle_outcomes: Record<string, number>;
  dataset_status: "validated_public_snapshot" | "not_configured";
  dataset_load_ms: number | null;
  feature_version: string;
  scoring_version: string;
  forecasting_version: string;
  forecast_outcomes: Record<
    "selected_model" | "a_priori_default" | "fallback" | "unavailable" | "error",
    number
  >;
  forecast_artifact_status: "available" | "missing" | "incompatible" | "not_configured";
  forecast_artifact_load_ms: number | null;
  active_forecast_models: string[];
}

export type LifecycleState =
  | "dormant" | "emerging" | "rising" | "accelerating" | "viral" | "peak"
  | "stable" | "declining" | "recovery" | "insufficient_data" | "uncertain";
export type ActivityMetric = "streams" | "listeners";
export type AnalysisMode = "point_in_time" | "retrospective";
export type TrendDirection = "positive" | "negative" | "flat" | "insufficient";

export interface Coverage {
  status: QualityStatus;
  expected: number;
  observed: number;
  missing: number;
  invalid: number;
  duplicate_dates: number;
}

export interface LifecycleContext {
  artist_id: string;
  artist_name: string;
  dataset_id: string;
  data_source: "synthetic";
  provenance: Provenance;
  as_of: ISODate;
  window_days: AnalysisWindow;
  analysis_start_date: ISODate;
  analysis_end_date: ISODate;
  lifecycle_version: string;
  feature_version: string;
  primary_metric: ActivityMetric;
  metric_unit: "streams_per_day" | "listeners_per_day";
}

export interface ActivityPoint {
  observed_value: number | null;
  trailing_mean_7: number | null;
  trailing_median_7: number | null;
  ewma_7: number | null;
}

export interface TrendEvidence {
  short_slope: number | null;
  medium_slope: number | null;
  long_slope: number | null;
  acceleration: number | null;
  divergence: number | null;
  growth_pct: number | null;
  residual_dispersion: number | null;
  raw_residual_dispersion: number | null;
  positive_persistence: number | null;
  negative_persistence: number | null;
  consistency: number | null;
}

export interface LifecyclePoint {
  date: ISODate;
  current_state: LifecycleState;
  candidate_state: LifecycleState;
  previous_state: LifecycleState | null;
  state_entry_date: ISODate | null;
  state_confirmation_date: ISODate | null;
  days_in_current_state: number;
  left_censored: boolean;
  trend_direction: TrendDirection;
  trend_strength: number | null;
  trend_velocity: number | null;
  trend_acceleration: number | null;
  activity: ActivityPoint;
  evidence: TrendEvidence;
  data_quality: Coverage;
  rationale: string;
  warnings: string[];
}

export interface Transition {
  id: string;
  previous_state: LifecycleState;
  new_state: LifecycleState;
  onset_date: ISODate;
  confirmation_date: ISODate;
  triggering_metrics: ActivityMetric;
  evidence: TrendEvidence;
  rationale: string;
  data_quality: Coverage;
}

export interface ChangePoint {
  id: string;
  artist_id: string;
  estimated_change_date: ISODate;
  detection_date: ISODate;
  method: string;
  metric: ActivityMetric;
  previous_baseline: number;
  subsequent_baseline: number;
  magnitude_pct: number;
  direction: "increase" | "decrease";
  evidence: Record<string, number>;
  analysis_mode: AnalysisMode;
  data_quality: QualityStatus;
}

export interface Regime {
  start_date: ISODate;
  end_date: ISODate;
  duration_days: number;
  observation_count: number;
  mean_activity: number;
  median_activity: number;
  trend_slope: number | null;
  relative_growth_pct: number | null;
  dispersion: number;
  classification:
    | "stable" | "positive_growth" | "negative_growth" | "high_volatility"
    | "elevated_activity" | "reduced_activity";
  evidence: Record<string, number>;
  change_point_ids: string[];
}

export interface Peak {
  peak_date: ISODate;
  confirmation_date: ISODate | null;
  observed_value: number;
  baseline: number;
  prominence: number;
  peak_to_baseline_ratio: number | null;
  subsequent_decline_fraction: number | null;
  status: "candidate" | "confirmed";
}

export interface ViralEvent {
  onset_date: ISODate;
  detection_date: ISODate;
  end_date: ISODate | null;
  peak_date: ISODate;
  peak_activity: number;
  baseline: number;
  peak_to_baseline_ratio: number | null;
  initial_robust_z: number;
  duration_days: number;
  excess_activity: number;
  observed_days_above_baseline: number;
  status: "ongoing" | "closed";
  kind: "isolated_spike" | "temporary_elevation" | "sustained_elevation" | "structural_growth";
  post_peak_observations: number;
  observed_peak_decline_fraction: number | null;
  retention_ratio: number | null;
  observed_decay_slope: number | null;
  observed_half_life_days: number | null;
  fitted_decay_r_squared: number | null;
}

export interface Drawdown {
  basis: "trailing_median_7";
  peak_date: ISODate | null;
  peak_activity: number | null;
  current_fraction: number | null;
  maximum_fraction: number | null;
  maximum_date: ISODate | null;
  days_below_peak: number;
  distance_from_peak: number | null;
  decline_persistence: number | null;
}

export interface Recovery {
  status: "candidate" | "confirmed";
  onset_date: ISODate;
  confirmation_date: ISODate | null;
  previous_peak: number;
  previous_trough: number;
  current_activity: number;
  recovered_activity: number;
  recovered_fraction: number;
  duration_days: number;
  persistence: number;
}

export interface LifecycleProfile extends LifecycleContext, LifecyclePoint {
  analysis_mode: "point_in_time";
  transition_count: number;
  last_transition_date: ISODate | null;
  recent_transitions: Transition[];
  recent_change_points: ChangePoint[];
  running_max_date: ISODate | null;
  running_max_activity: number | null;
  peak_candidate: Peak | null;
  confirmed_peaks: Peak[];
  viral_event_summary: ViralEvent[];
  repeated_viral_events: boolean;
  drawdown: Drawdown;
  recovery: Recovery | null;
}

export interface LifecycleHistory extends LifecycleContext {
  analysis_mode: "point_in_time";
  start_date: ISODate;
  end_date: ISODate;
  interval_days: number;
  points: LifecyclePoint[];
}

export interface ArtistTransitions extends LifecycleContext { transitions: Transition[] }
export interface ArtistChangePoints extends LifecycleContext {
  analysis_mode: AnalysisMode;
  change_points: ChangePoint[];
}
export interface ArtistRegimes extends LifecycleContext {
  analysis_mode: AnalysisMode;
  regimes: Regime[];
}
export interface ArtistViralEvents extends LifecycleContext { events: ViralEvent[] }

export interface LifecycleDefinitions {
  lifecycle_version: string;
  feature_version: string;
  thresholds: Record<string, number>;
  descriptions: Partial<Record<LifecycleState, string>>;
  methods: Record<string, string>;
}

export interface DiscoveryEntry {
  artist: Artist;
  state: LifecycleState;
  confirmation_date: ISODate | null;
  trend_velocity: number | null;
}

export interface FeedEntry {
  artist: Artist;
  transition: Transition;
}

export interface LifecycleSummary {
  provenance: Provenance;
  as_of: ISODate;
  window_days: AnalysisWindow;
  metric: ActivityMetric;
  lifecycle_version: string;
  total_matching: number;
  classified_count: number;
  unavailable_count: number;
  counts: Partial<Record<LifecycleState, number>>;
  percentages: Partial<Record<LifecycleState, number>>;
  recently_rising: DiscoveryEntry[];
  recently_accelerating: DiscoveryEntry[];
  detected_viral: DiscoveryEntry[];
  confirmed_recoveries: DiscoveryEntry[];
  deteriorating: DiscoveryEntry[];
  recent_feed: FeedEntry[];
}

export interface TransitionFeed {
  provenance: Provenance;
  as_of: ISODate;
  window_days: AnalysisWindow;
  metric: ActivityMetric;
  lifecycle_version: string;
  total: number;
  limit: number;
  offset: number;
  items: FeedEntry[];
}

// Task 05 predictive forecasting. All values are experimental model output on synthetic data.
export type ArtifactStatusName = "available" | "missing" | "incompatible";
export type DirectionClass = "up" | "flat" | "down";
export type EvaluationPeriod = "development" | "final_holdout";
export type ForecastHorizon = 7 | 14 | 30;
export type ForecastMetricName = "streams" | "listeners";
export type ForecastModelId =
  | "naive" | "seasonal_naive" | "moving_average_7" | "robust_trend"
  | "ets" | "ridge_global" | "xgboost_global" | "ensemble_ets_xgboost";
export type IntervalLevel = 80 | 95;
export type ModelFamilyName = "baseline" | "statistical" | "machine_learning" | "ensemble";
export type RankingOrder = "expected_growth" | "conservative_growth";
export type HorizonRole = "short_term" | "suggested_discovery_horizon" | "experimental_long_horizon";
export type EvidenceTiming = "available_at_as_of" | "postdates_as_of" | "not_available";
export type ReliabilityWarning =
  | "synthetic_validation_only"
  | "evaluation_unavailable"
  | "holdout_evaluation_postdates_as_of"
  | "limited_evaluation_origins"
  | "experimental_long_horizon"
  | "wide_prediction_interval"
  | "weak_historical_breakout_precision";

/** When the retrospective holdout evidence became available relative to as_of. */
export interface EvidenceTimingRecord {
  timing: EvidenceTiming;
  evaluation_target_end: ISODate | null;
  explanation: string;
}

/** Catalog-level final-holdout accuracy for the model used. Null when unavailable at as_of. */
export interface ForecastAccuracyEvidence {
  available: boolean;
  unavailable_reason: string | null;
  evaluation_scope: "catalog_aggregate_per_metric_and_horizon";
  evaluation_dataset_type: "canonical_synthetic_final_holdout";
  model_id: ForecastModelId | null;
  evaluation_origin_count: number | null;
  evaluation_forecast_count: number | null;
  wape: number | null;
  macro_wape: number | null;
  mase: number | null;
  median_mase: number | null;
  naive_mase: number | null;
  relative_mase_reduction_vs_naive: number | null;
  directional_accuracy: number | null;
  always_flat_directional_accuracy: number | null;
}

export interface IntervalCalibrationEvidence {
  available: boolean;
  unavailable_reason: string | null;
  nominal_interval_level: number;
  empirical_interval_coverage: number | null;
  end_block_empirical_coverage: number | null;
  evaluated_daily_points: number | null;
  interval_relative_width: number | null;
  /** This forecast's own mean (upper - lower) / max(point, 1); available at as_of. */
  forecast_interval_relative_width: number | null;
  coverage_semantics: string;
}

export interface RankingEvidence {
  available: boolean;
  unavailable_reason: string | null;
  ordering: string;
  evaluation_dataset_type: "canonical_synthetic_final_holdout";
  evaluation_origin_count: number | null;
  breakout_event_definition: string;
  precision_at_10: number | null;
  recall_at_10: number | null;
  spearman: number | null;
  best_reference_ordering: string | null;
  best_reference_precision_at_10: number | null;
}

/** Separate evidence components. Not a confidence score. */
export interface ForecastReliability {
  reliability_version: string;
  input_data_status: QualityStatus;
  evidence_timing: EvidenceTimingRecord;
  historical_accuracy: ForecastAccuracyEvidence;
  interval_calibration: IntervalCalibrationEvidence;
  historical_ranking: RankingEvidence;
  horizon_role: HorizonRole;
  suggested_discovery_horizon_days: number;
  point_forecast_semantics: string;
  validation_limitations: string[];
  reliability_warnings: ReliabilityWarning[];
  interpretation: string;
}

export interface RankingReliability {
  reliability_version: string;
  evidence_timing: EvidenceTimingRecord;
  historical_ranking: RankingEvidence;
  horizon_role: HorizonRole;
  suggested_discovery_horizon_days: number;
  ranking_value_semantics: string;
  validation_limitations: string[];
  reliability_warnings: ReliabilityWarning[];
  interpretation: string;
}

export interface ArtifactRecord {
  metric: ForecastMetricName;
  model_id: ForecastModelId;
  training_start: ISODate;
  training_cutoff: ISODate;
  training_rows: number;
  path: string;
  sha256: string;
  loaded: boolean;
}

export interface ArtistForecast {
  artist_id: string;
  artist_name: string;
  metric: ForecastMetricName;
  metric_unit: string;
  metric_semantics: string;
  dataset_id: string;
  data_source: "synthetic";
  provenance: Provenance;
  forecasting_version: string;
  experimental: true;
  as_of: ISODate;
  horizon_days: number;
  forecast_start_date: ISODate;
  forecast_end_date: ISODate;
  feature_schema_version: string;
  availability: "available" | "unavailable";
  unavailable_reason: string | null;
  model_id: ForecastModelId | null;
  model_version: string | null;
  model_family: ModelFamilyName | null;
  training_cutoff: ISODate | null;
  training_cutoff_semantics: string | null;
  model_selection: ModelSelection;
  historical_baseline: HistoricalBaseline;
  forecast_points: ForecastPoint[];
  forecast_summary: ForecastSummary | null;
  prediction_intervals: PredictionIntervals;
  evaluation_metrics: EvaluationMetrics | null;
  data_quality: ForecastDataQuality;
  warnings: string[];
  interpretation: string;
  reliability: ForecastReliability;
}

export interface ArtistForecastEvaluation {
  artist_id: string;
  artist_name: string;
  metric: ForecastMetricName;
  metric_unit: string;
  metric_semantics: string;
  dataset_id: string;
  data_source: "synthetic";
  provenance: Provenance;
  forecasting_version: string;
  experimental: true;
  horizon_days: number;
  period: "final_holdout";
  analysis_mode: "retrospective";
  availability: "available" | "unavailable";
  unavailable_reason: string | null;
  selected_model: ForecastModelId | null;
  origins: OriginEvaluation[];
  catalog_metrics: EvaluationMetrics | null;
  interpretation: string;
}

export interface AttemptedModel {
  model_id: ForecastModelId;
  status: "used" | "failed" | "not_attempted";
  reason: string | null;
}

export interface CandidateScore {
  model_id: ForecastModelId;
  development_macro_mase: number | null;
  development_coverage: number;
}

export interface EvaluationMetrics {
  period: "final_holdout";
  scope: "catalog_aggregate";
  model_id: ForecastModelId;
  horizon_days: number;
  series: number;
  mae: number | null;
  rmse: number | null;
  wape: number | null;
  macro_wape: number | null;
  mase: number | null;
  directional_accuracy: number | null;
  bias: number | null;
  percentage_bias: number | null;
  naive_mase: number | null;
}

export interface EvaluationPoint {
  date: ISODate;
  days_ahead: number;
  predicted_value: number;
  lower_bound: number | null;
  upper_bound: number | null;
  actual_value: number;
}

export interface ForecastDataQuality {
  status: QualityStatus;
  history_days: number;
  observed_days: number;
  missing_days: number;
  recent_window_days: number;
  recent_observed_days: number;
}

export interface ForecastLeaderboard {
  metric: ForecastMetricName;
  horizon_days: number;
  period: EvaluationPeriod;
  dataset_id: string;
  data_source: "synthetic";
  forecasting_version: string;
  ranking_metric: "macro_mase";
  origins: ISODate[];
  eligible_cells: number;
  common_cells: number;
  selected_model: ForecastModelId;
  always_flat_directional_accuracy: number | null;
  actual_direction_counts: Record<DirectionClass, number>;
  entries: LeaderboardEntry[];
  interpretation: string;
}

export interface ForecastPoint {
  date: ISODate;
  days_ahead: number;
  predicted_value: number;
  lower_bound: number | null;
  upper_bound: number | null;
}

export interface ForecastSummary {
  horizon_days: number;
  end_of_horizon_value: number;
  mean_predicted_daily_value: number;
  total_predicted_value: number | null;
  total_unavailable_reason: string | null;
  end_block_start_date: ISODate;
  end_block_end_date: ISODate;
  end_block_mean: number;
  end_block_lower: number | null;
  end_block_upper: number | null;
  expected_growth_pct: number | null;
  growth_lower_pct: number | null;
  growth_upper_pct: number | null;
  growth_unavailable_reason: string | null;
  growth_definition: string;
}

export interface ForecastingDefinitions {
  forecasting_version: string;
  feature_schema_version: string;
  calibration_version: string;
  selection_rule_version: string;
  ranking_version: string;
  horizons: number[];
  interval_levels: number[];
  metrics: MetricDescription[];
  models: ModelDescription[];
  fallback_chain: ForecastModelId[];
  a_priori_default: ForecastModelId;
  split: SplitDefinition | null;
  feature_groups: Record<string, string[]>;
  formulas: Record<string, string>;
  interval_interpretation: string;
  selection_rule: string;
  leakage_controls: string[];
  limitations: string[];
  reliability_version: string;
  reliability_rules: Record<string, string>;
  suggested_discovery_horizon_days: number;
  recommended_display_interval_level: number;
  output_semantics: Record<string, string>;
}

export interface ForecastingModels {
  forecasting_version: string;
  feature_schema_version: string;
  calibration_version: string;
  selection_rule_version: string;
  dataset_id: string | null;
  artifact_status: ArtifactStatusName;
  artifact_issues: string[];
  selection_cutoff: ISODate | null;
  supported_metrics: MetricDescription[];
  horizons: number[];
  interval_levels: number[];
  models: ModelDescription[];
  artifacts: ArtifactRecord[];
  fallback_chain: ForecastModelId[];
  a_priori_default: ForecastModelId;
  serving_snapshot: ServingSnapshotRecord;
  dependencies: Record<string, string>;
}

export interface ForecastingSummary {
  metric: ForecastMetricName;
  horizon_days: number;
  as_of: ISODate;
  dataset_id: string;
  data_source: "synthetic";
  forecasting_version: string;
  artifact_status: ArtifactStatusName;
  artist_count: number;
  available_count: number;
  unavailable_count: number;
  unavailable_reasons: Record<string, number>;
  models_used: Record<string, number>;
  fallback_count: number;
  interval_available_count: number;
  expected_growth_pct: GrowthDistribution | null;
  growth_direction_counts: Record<DirectionClass, number>;
  experimental: true;
}

export interface GrowthDistribution {
  minimum: number;
  lower_quartile: number;
  median: number;
  upper_quartile: number;
  maximum: number;
}

export interface HistoricalBaseline {
  start_date: ISODate;
  end_date: ISODate;
  days: number;
  observed_days: number;
  mean_daily_value: number | null;
  latest_value: number | null;
  latest_date: ISODate | null;
  definition: string;
}

export interface LeaderboardEntry {
  rank: number;
  model_id: ForecastModelId;
  family: ModelFamilyName;
  selected: boolean;
  series: number;
  points: number;
  coverage: number;
  mae: number | null;
  rmse: number | null;
  wape: number | null;
  macro_wape: number | null;
  mase: number | null;
  median_mase: number | null;
  bias: number | null;
  percentage_bias: number | null;
  directional_accuracy: number | null;
  interval_80_daily_coverage: number | null;
  interval_95_daily_coverage: number | null;
}

export interface MetricDescription {
  metric: ForecastMetricName;
  unit: string;
  semantics: string;
  additive_total: boolean;
}

export interface ModelDescription {
  model_id: ForecastModelId;
  family: ModelFamilyName;
  version: string;
  complexity_rank: number;
  description: string;
  requires_artifact: boolean;
  selected_for: string[];
}

export interface ModelSelection {
  scope: "global_per_metric_and_horizon" | "a_priori_default";
  selected_model: ForecastModelId | null;
  preferred_model: ForecastModelId;
  used_model: ForecastModelId | null;
  fallback_used: boolean;
  fallback_reason: string | null;
  attempted_models: AttemptedModel[];
  validation_metric: string | null;
  selection_reason: string | null;
  evaluation_cells: number | null;
  candidates: CandidateScore[];
  selection_cutoff: ISODate | null;
  rule_version: string;
  explanation: string;
}

export interface OriginEvaluation {
  forecast_origin: ISODate;
  model_id: ForecastModelId;
  baseline_mean_daily_value: number | null;
  points: EvaluationPoint[];
  mae: number;
  wape: number | null;
  mase: number | null;
  naive_mae: number | null;
  naive_mase: number | null;
  predicted_direction: DirectionClass | null;
  actual_direction: DirectionClass | null;
  interval_level: number;
  interval_hits: number | null;
}

export interface PredictionIntervals {
  available: boolean;
  nominal_level: number;
  kind: "prediction_interval";
  calibration_method: string;
  calibration_version: string;
  calibration_cutoff: ISODate | null;
  calibration_samples_min: number | null;
  artist_scale: number | null;
  average_width: number | null;
  holdout_daily_empirical_coverage: number | null;
  holdout_end_block_empirical_coverage: number | null;
  holdout_mean_relative_width: number | null;
  unavailable_reason: string | null;
  interpretation: string;
}

export interface PredictiveRanking {
  metric: ForecastMetricName;
  metric_unit: string;
  horizon_days: number;
  as_of: ISODate;
  dataset_id: string;
  data_source: "synthetic";
  provenance: Provenance;
  forecasting_version: string;
  ranking_version: string;
  order_by: RankingOrder;
  minimum_activity: number;
  interval_level: number;
  items: PredictiveRankingEntry[];
  eligible_count: number;
  matching_count: number;
  excluded_count: number;
  exclusion_counts: Record<string, number>;
  limit: number;
  offset: number;
  ranking_definition: string;
  experimental: true;
  interpretation: string;
  reliability: RankingReliability;
}

export interface PredictiveRankingEntry {
  rank: number;
  artist: Artist;
  model_id: ForecastModelId;
  ranking_value: number;
  expected_growth_pct: number;
  conservative_growth_pct: number | null;
  baseline_mean_daily_value: number;
  predicted_end_block_mean: number;
  end_block_lower: number | null;
  end_block_upper: number | null;
  predicted_total: number | null;
  descriptive_breakout_score: number | null;
  descriptive_breakout_category: BreakoutCategory | null;
  data_quality: QualityStatus;
  explanation: string;
  warnings: string[];
}

export interface ServingSnapshotRecord {
  available: boolean;
  as_of: ISODate | null;
  entries: number;
  path: string | null;
  sha256: string | null;
  issues: string[];
  semantics: string;
}

export interface SplitDefinition {
  dataset_start: ISODate;
  dataset_end: ISODate;
  development_origins: ISODate[];
  development_target_end: ISODate;
  holdout_origins: Record<string, ISODate[]>;
  selection_cutoff: ISODate;
}

// Real artists use catalog IDs or provider-qualified MusicBrainz and Wikidata IDs.
export type RealMetric = "streams" | "listeners" | "saves";
export type RealForecastMetric = "streams" | "listeners";

export interface RealIdentity {
  artist_id: string;
  name: string;
  provider_ids: Record<string, string>;
  aliases: string[];
  genre: string | null;
  country: string | null;
  identity_source: "collector" | "wikidata" | "musicbrainz";
  match_status: "verified_identity" | "candidate";
  artist_type: string | null;
  disambiguation: string | null;
  wikipedia_title: string | null;
}

export interface RealMetricAccess {
  source_id: string | null;
  provider: string | null;
  timezone: string | null;
  channel: string | null;
  scope: string | null;
  retain_until: ISODate | null;
  descriptive: boolean;
  forecasting: boolean;
  model_training: boolean;
  handoff: boolean;
  definition: string;
  observed_days: number | null;
  missing_days: number | null;
}

export interface RealCapability {
  status: "available" | "unavailable";
  reason: string | null;
}

export interface RealProfile {
  artist: RealIdentity;
  dataset_id: string | null;
  revision: string | null;
  historical_data_available: boolean;
  capabilities: Record<string, RealCapability>;
  /** Empty when no authorized history has been imported for this artist. */
  metrics: Partial<Record<RealMetric, RealMetricAccess>>;
}

export interface RealArtistPage {
  items: RealProfile[];
  total: number;
  limit: number;
  offset: number;
}

export type RealSearchProviderStatus = "available" | "not_requested" | "rate_limited" | "busy" | "unavailable";

export interface RealSearch {
  query: string;
  provider: "wikidata";
  provider_status: RealSearchProviderStatus;
  providers: Record<string, RealSearchProviderStatus>;
  next_offset: number | null;
  ambiguous: boolean;
  items: RealProfile[];
}

export interface ListeningItem {
  mbid: string;
  name: string;
  listens: number;
}

export interface ArtistListening {
  source: "ListenBrainz";
  artist_mbid: string | null;
  retrieved_at: string | null;
  availability: RealCapability;
  total_listens: number | null;
  unique_listeners: number | null;
  top_tracks: ListeningItem[] | null;
  top_release_groups: ListeningItem[] | null;
}

export type NicheTier = "ultra_niche" | "micro_niche" | "emerging" | "visibility_unverified";

export interface NichePlatformLink {
  url: string;
  provider_id: string | null;
  source: string;
  verification: "musicbrainz_artist_relationship";
  verified_at: string;
}

/** The artist's public streaming profile, matched by exact name. */
export interface StreamingProfile {
  source: "Deezer";
  provider_id: number | null;
  match: "exact_name" | "not_found";
  exact_matches: number;
  followers: number | null;
  releases: number | null;
  first_release: ISODate | null;
  latest_release: ISODate | null;
  /** Labels of the newest releases, newest first. */
  labels: string[];
  genres: string[];
  measured_at: string;
}

/** vybe-local-niche-1: followers compared with the artists in the artist's own country chart. */
export interface LocalVisibility {
  followers: number;
  reference_followers: number;
  reference_chart: string | null;
  reference_fallback: boolean;
  /** 100 without followers, 0 at or above the country reference. */
  niche_score: number;
  known: boolean;
  methodology: "vybe-local-niche-1";
}

export type EligibilityExclusion = "deceased" | "disbanded" | "no_streaming_profile" | "signed" | "known_locally" | "established";

/** vybe-eligibility-1: whether VYBE evaluates an underground catalog artist, and why not. */
export interface Eligibility {
  status: "eligible" | "excluded" | "unverified";
  reasons: EligibilityExclusion[];
  life: "alive" | "active" | "deceased" | "disbanded" | "unknown";
  signed_label: string | null;
  first_release_year: number | null;
  assessed_at: string;
  methodology: "vybe-eligibility-1";
}

export interface NicheArtist {
  artist: RealIdentity;
  area: string | null;
  region: string;
  genres: string[];
  releases: { mbid: string; title: string; date: string | null; recording_mbid: string | null; source: string }[];
  platforms: Record<string, NichePlatformLink | null>;
  platform_coverage: "complete" | "partial";
  visibility: {
    source: "ListenBrainz";
    measured_at: string | null;
    total_listens: number | null;
    unique_listeners: number | null;
    tier: NicheTier;
    methodology: "listenbrainz-cumulative-v1";
  };
  observed_days: number;
  forecast_horizons: (7 | 14 | 30)[];
  analytics: string[];
  active: boolean;
  capabilities: Record<string, RealCapability>;
  observed_growth: {
    metric: "public_interest_views";
    recent_median_daily_views: number;
    previous_median_daily_views: number;
    gain_daily_views: number;
    momentum_pct: number;
    acceleration_pct_of_median_per_day: number;
    consistency: number;
    anomalies: number;
    as_of: ISODate;
  } | null;
  acquisition_source: string;
  streaming: StreamingProfile | null;
  local_visibility: LocalVisibility | null;
  eligibility: Eligibility | null;
  updated_at: string;
}

export interface NichePage {
  items: NicheArtist[];
  total: number;
  catalog_total: number;
  next_offset: number | null;
  countries: string[];
  regions: string[];
  genres: string[];
}

export interface RealObservation {
  date: ISODate;
  streams: number | null;
  listeners: number | null;
  saves: number | null;
}

export interface RealHistory {
  source: "real_observed";
  artist_id: string;
  dataset_id: string | null;
  as_of: ISODate | null;
  availability: RealCapability;
  metrics: Partial<Record<RealMetric, RealMetricAccess>>;
  items: RealObservation[];
  total: number;
  limit: number;
  offset: number;
}

export interface RealAnomaly {
  date: ISODate;
  observed_streams: number;
  expected_streams: number;
  robust_z: number;
}

export interface RealTrend {
  source: "derived";
  as_of: ISODate;
  window_days: number;
  observed_stream_days: number;
  momentum_pct: number | null;
  acceleration_pct_of_median_per_day: number | null;
  consistency: number | null;
  anomaly_eligible_days: number;
  anomalies: RealAnomaly[];
  limitations: string[];
}

export interface RealIntelligence {
  profile: RealProfile;
  as_of: ISODate | null;
  window_days: number;
  trend: RealTrend | null;
}

export interface RealForecast {
  source: "forecast";
  artist_id: string;
  dataset_id: string | null;
  as_of: ISODate | null;
  metric: RealForecastMetric;
  horizon_days: number;
  availability: RealCapability;
  model: string | null;
  ets_configuration: string | null;
  fallback_used: boolean;
  fallback_reason: string | null;
  points: { date: ISODate; value: number; lower_bound: null; upper_bound: null }[];
  prediction_interval_reason: "no_real_data_calibration";
}

export interface RealDatasetStatus {
  status: "available" | "not_configured" | "rejected";
  dataset_id: string | null;
  revision: string | null;
  collected_at: string | null;
  period_start: ISODate | null;
  period_end: ISODate | null;
  imported_artists: number;
  metadata_only_artists: number;
  exposed_artist_days: number;
  history_metrics: RealMetric[];
  forecast_metrics: RealForecastMetric[];
  forecastable_artists: number;
  limitations: string[];
}

export interface RealCoverage {
  dataset: RealDatasetStatus;
  artists: RealArtistPage;
}

// Public interest: Wikipedia pageviews. Never streams, listeners or saves.
export interface PublicInterestProvenance {
  source: string;
  license: string;
  project: string;
  access: string;
  agent: string;
  article_title: string | null;
  collected_at: string;
  period_start: ISODate;
  period_end: ISODate;
  revision: string;
  observed_days: number;
  expected_days: number;
}

export interface PublicInterestBase {
  metric: "public_interest_views";
  artist: RealIdentity;
  provenance: PublicInterestProvenance | null;
  availability: RealCapability;
  limitations: string[];
}

export interface PublicInterestHistory extends PublicInterestBase {
  source: "observed_public_interest";
  as_of: ISODate | null;
  /** null means the provider reported nothing for that day. */
  items: { date: ISODate; public_interest_views: number | null }[];
  total: number;
  limit: number;
  offset: number;
}

export interface PublicInterestIntelligence extends PublicInterestBase {
  source: "derived";
  as_of: ISODate | null;
  window_days: number;
  observed_view_days: number;
  momentum_pct: number | null;
  acceleration_pct_of_median_per_day: number | null;
  consistency: number | null;
  anomaly_eligible_days: number;
  anomalies: { date: ISODate; observed_views: number; expected_views: number; robust_z: number }[];
  capabilities: Record<string, RealCapability>;
}

export interface PublicInterestForecast extends PublicInterestBase {
  source: "forecast";
  as_of: ISODate | null;
  horizon_days: number;
  model: string | null;
  ets_configuration: string | null;
  fallback_used: boolean;
  fallback_reason: string | null;
  points: { date: ISODate; value: number; lower_bound: null; upper_bound: null }[];
  prediction_interval_reason: "no_public_interest_calibration";
}

export interface PublicInterestCoverage {
  metric: "public_interest_views";
  status: "available" | "not_available";
  source: string | null;
  license: string | null;
  revision: string | null;
  period_start: ISODate | null;
  period_end: ISODate | null;
  requested_artists: number;
  artists_with_observations: number;
  observed_artist_days: number;
  expected_artist_days: number;
  limitations: string[];
}

export interface MarketBenchmark {
  status: "available" | "unavailable";
  reason: string | null;
  market: string | null;
  requested_region: string | null;
  source: "ListenBrainz";
  source_url: string;
  metadata_source: "MusicBrainz";
  observed_at: string | null;
  period_start: string | null;
  period_end: string | null;
  benchmark_scope: "global" | "region" | "country";
  benchmark_country: string | null;
  benchmark_region: string | null;
  benchmark_size: number;
  tagged_artist_count: number;
  tagged_listen_count: number;
  geography: "artist_origin";
  listening_scope: "global_listenbrainz_community";
}

export interface PopularArtist {
  name: string;
  rank: number;
  listen_count: number;
  url: string | null;
  country: string | null;
  area: string | null;
  genres: string[];
}

/** @deprecated The VYBE app measures chart fit against its collected Apple Music and Deezer charts. */
export interface RealMarketTrends extends MarketBenchmark {
  artists: PopularArtist[];
  genres: { name: string; artist_count: number; listen_count: number }[];
}

export interface NicheMarketFit {
  artist: RealIdentity;
  genres: string[];
  matched_genres: string[];
  score: number | null;
  reason: string | null;
  matching_artist_count: number;
  matching_listen_count: number;
  visibility: {
    source: "ListenBrainz";
    measured_at: string | null;
    total_listens: number | null;
    unique_listeners: number | null;
    tier: "ultra_niche" | "micro_niche" | "emerging" | "visibility_unverified";
    methodology: "listenbrainz-cumulative-v1";
  };
  observed_growth: {
    metric: "public_interest_views";
    recent_median_daily_views: number;
    previous_median_daily_views: number;
    gain_daily_views: number;
    momentum_pct: number;
    acceleration_pct_of_median_per_day: number;
    consistency: number;
    anomalies: number;
    as_of: ISODate;
  } | null;
  platform_count: number;
  release_count: number;
}

/** @deprecated The VYBE app measures chart fit against its collected Apple Music and Deezer charts. */
export interface RealMarketOpportunities extends MarketBenchmark {
  methodology: "genre-listen-share-v1";
  total: number;
  evaluated_count: number;
  matched_count: number;
  next_offset: number | null;
  items: NicheMarketFit[];
}

/** @deprecated The VYBE app measures chart fit against its collected Apple Music and Deezer charts. */
export interface RealNicheMarketFit extends MarketBenchmark {
  methodology: "genre-listen-share-v1";
  item: NicheMarketFit;
}

export interface NicheCatalogSummary {
  items: {
    id: string;
    name: string;
    genre: string | null;
    genres: string[];
    country: string | null;
    source: "real";
    dataMode: "real_public_interest" | "real_metadata";
    verifiedReleases: number;
    listeners: number | null;
    pageviewGrowth: number | null;
    eligibility: Eligibility["status"] | null;
    followers: number | null;
    localNiche: number | null;
    streamingGenres: string[];
    latestRelease: ISODate | null;
  }[];
}
