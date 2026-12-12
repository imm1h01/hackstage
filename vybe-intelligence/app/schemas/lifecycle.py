from datetime import date
from typing import Annotated, Literal

from pydantic import FiniteFloat as BaseFiniteFloat
from pydantic import PlainSerializer

from app.schemas.artists import Artist, ArtistId, DatasetRecord, Provenance
from app.schemas.features import AnalysisWindow, QualityStatus
from app.schemas.features import Score as BaseScore

wire_float = PlainSerializer(lambda value: round(value, 8), return_type=float, when_used="json")
type FiniteFloat = Annotated[BaseFiniteFloat, wire_float]
type Score = Annotated[BaseScore, wire_float]

type LifecycleState = Literal[
    "dormant",
    "emerging",
    "rising",
    "accelerating",
    "viral",
    "peak",
    "stable",
    "declining",
    "recovery",
    "insufficient_data",
    "uncertain",
]
type ActivityMetric = Literal["streams", "listeners"]
type AnalysisMode = Literal["point_in_time", "retrospective"]
type TrendDirection = Literal["positive", "negative", "flat", "insufficient"]


class Coverage(DatasetRecord):
    status: QualityStatus
    expected: int
    observed: int
    missing: int
    invalid: int
    duplicate_dates: int


class LifecycleContext(DatasetRecord):
    artist_id: ArtistId
    artist_name: str
    dataset_id: str
    data_source: Literal["synthetic"]
    provenance: Provenance
    as_of: date
    window_days: AnalysisWindow
    analysis_start_date: date
    analysis_end_date: date
    lifecycle_version: str
    feature_version: str
    primary_metric: ActivityMetric
    metric_unit: Literal["streams_per_day", "listeners_per_day"]


class ActivityPoint(DatasetRecord):
    observed_value: FiniteFloat | None
    trailing_mean_7: FiniteFloat | None
    trailing_median_7: FiniteFloat | None
    ewma_7: FiniteFloat | None


class TrendEvidence(DatasetRecord):
    short_slope: FiniteFloat | None
    medium_slope: FiniteFloat | None
    long_slope: FiniteFloat | None
    acceleration: FiniteFloat | None
    divergence: FiniteFloat | None
    growth_pct: FiniteFloat | None
    residual_dispersion: FiniteFloat | None
    raw_residual_dispersion: FiniteFloat | None
    positive_persistence: FiniteFloat | None
    negative_persistence: FiniteFloat | None
    consistency: Score | None


class LifecyclePoint(DatasetRecord):
    date: date
    current_state: LifecycleState
    candidate_state: LifecycleState
    previous_state: LifecycleState | None
    state_entry_date: date | None
    state_confirmation_date: date | None
    days_in_current_state: int
    left_censored: bool
    trend_direction: TrendDirection
    trend_strength: Score | None
    trend_velocity: FiniteFloat | None
    trend_acceleration: FiniteFloat | None
    activity: ActivityPoint
    evidence: TrendEvidence
    data_quality: Coverage
    rationale: str
    warnings: list[str]


class Transition(DatasetRecord):
    id: str
    previous_state: LifecycleState
    new_state: LifecycleState
    onset_date: date
    confirmation_date: date
    triggering_metrics: ActivityMetric
    evidence: TrendEvidence
    rationale: str
    data_quality: Coverage


class ChangePoint(DatasetRecord):
    id: str
    artist_id: ArtistId
    estimated_change_date: date
    detection_date: date
    method: str
    metric: ActivityMetric
    previous_baseline: FiniteFloat
    subsequent_baseline: FiniteFloat
    magnitude_pct: FiniteFloat
    direction: Literal["increase", "decrease"]
    evidence: dict[str, FiniteFloat]
    analysis_mode: AnalysisMode
    data_quality: QualityStatus


class Regime(DatasetRecord):
    start_date: date
    end_date: date
    duration_days: int
    observation_count: int
    mean_activity: FiniteFloat
    median_activity: FiniteFloat
    trend_slope: FiniteFloat | None
    relative_growth_pct: FiniteFloat | None
    dispersion: FiniteFloat
    classification: Literal[
        "stable",
        "positive_growth",
        "negative_growth",
        "high_volatility",
        "elevated_activity",
        "reduced_activity",
    ]
    evidence: dict[str, FiniteFloat]
    change_point_ids: list[str]


class Peak(DatasetRecord):
    peak_date: date
    confirmation_date: date | None
    observed_value: FiniteFloat
    baseline: FiniteFloat
    prominence: FiniteFloat
    peak_to_baseline_ratio: FiniteFloat | None
    subsequent_decline_fraction: FiniteFloat | None
    status: Literal["candidate", "confirmed"]


class ViralEvent(DatasetRecord):
    onset_date: date
    detection_date: date
    end_date: date | None
    peak_date: date
    peak_activity: FiniteFloat
    baseline: FiniteFloat
    peak_to_baseline_ratio: FiniteFloat | None
    initial_robust_z: FiniteFloat
    duration_days: int
    excess_activity: FiniteFloat
    observed_days_above_baseline: int
    status: Literal["ongoing", "closed"]
    kind: Literal[
        "isolated_spike", "temporary_elevation", "sustained_elevation", "structural_growth"
    ]
    post_peak_observations: int
    observed_peak_decline_fraction: FiniteFloat | None
    retention_ratio: FiniteFloat | None
    observed_decay_slope: FiniteFloat | None
    observed_half_life_days: FiniteFloat | None
    fitted_decay_r_squared: FiniteFloat | None


class Drawdown(DatasetRecord):
    basis: Literal["trailing_median_7"] = "trailing_median_7"
    peak_date: date | None
    peak_activity: FiniteFloat | None
    current_fraction: FiniteFloat | None
    maximum_fraction: FiniteFloat | None
    maximum_date: date | None
    days_below_peak: int
    distance_from_peak: FiniteFloat | None
    decline_persistence: FiniteFloat | None


class Recovery(DatasetRecord):
    status: Literal["candidate", "confirmed"]
    onset_date: date
    confirmation_date: date | None
    previous_peak: FiniteFloat
    previous_trough: FiniteFloat
    current_activity: FiniteFloat
    recovered_activity: FiniteFloat
    recovered_fraction: FiniteFloat
    duration_days: int
    persistence: FiniteFloat


class LifecycleProfile(LifecycleContext, LifecyclePoint):
    analysis_mode: Literal["point_in_time"] = "point_in_time"
    transition_count: int
    last_transition_date: date | None
    recent_transitions: list[Transition]
    recent_change_points: list[ChangePoint]
    running_max_date: date | None
    running_max_activity: FiniteFloat | None
    peak_candidate: Peak | None
    confirmed_peaks: list[Peak]
    viral_event_summary: list[ViralEvent]
    repeated_viral_events: bool
    drawdown: Drawdown
    recovery: Recovery | None


class LifecycleHistory(LifecycleContext):
    analysis_mode: Literal["point_in_time"] = "point_in_time"
    start_date: date
    end_date: date
    interval_days: int
    points: list[LifecyclePoint]


class ArtistTransitions(LifecycleContext):
    transitions: list[Transition]


class ArtistChangePoints(LifecycleContext):
    analysis_mode: AnalysisMode
    change_points: list[ChangePoint]


class ArtistRegimes(LifecycleContext):
    analysis_mode: AnalysisMode
    regimes: list[Regime]


class ArtistViralEvents(LifecycleContext):
    events: list[ViralEvent]


class LifecycleDefinitions(DatasetRecord):
    lifecycle_version: str
    feature_version: str
    thresholds: dict[str, FiniteFloat]
    descriptions: dict[LifecycleState, str]
    methods: dict[str, str]


class DiscoveryEntry(DatasetRecord):
    artist: Artist
    state: LifecycleState
    confirmation_date: date | None
    trend_velocity: FiniteFloat | None


class LifecycleSummary(DatasetRecord):
    provenance: Provenance
    as_of: date
    window_days: AnalysisWindow
    metric: ActivityMetric
    lifecycle_version: str
    total_matching: int
    classified_count: int
    unavailable_count: int
    counts: dict[LifecycleState, int]
    percentages: dict[LifecycleState, FiniteFloat]
    recently_rising: list[DiscoveryEntry]
    recently_accelerating: list[DiscoveryEntry]
    detected_viral: list[DiscoveryEntry]
    confirmed_recoveries: list[DiscoveryEntry]
    deteriorating: list[DiscoveryEntry]
    recent_feed: list["FeedEntry"]


class FeedEntry(DatasetRecord):
    artist: Artist
    transition: Transition


class TransitionFeed(DatasetRecord):
    provenance: Provenance
    as_of: date
    window_days: AnalysisWindow
    metric: ActivityMetric
    lifecycle_version: str
    total: int
    limit: int
    offset: int
    items: list[FeedEntry]
