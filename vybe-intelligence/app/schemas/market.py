from datetime import date
from typing import Literal

from pydantic import FiniteFloat

from app.schemas.artists import ArtistId, DatasetRecord, Provenance
from app.schemas.breakout import Fraction
from app.schemas.features import AnalysisWindow, Score
from app.schemas.lifecycle import LifecycleState

type CohortDimension = Literal["genre", "country"]


class MarketScope(DatasetRecord):
    provenance: Provenance
    methodology_version: str
    as_of: date
    window_days: AnalysisWindow
    start_date: date


class MarketDefinitions(DatasetRecord):
    methodology_version: str
    minimum_score_artists: int
    minimum_cohort_coverage: Fraction
    score_weights: dict[str, Fraction]
    metrics: dict[str, str]
    unavailable_metrics: dict[str, str]
    methods: dict[str, str]
    signal_rules: dict[str, str]


class Distribution(DatasetRecord):
    count: int
    p25: FiniteFloat | None
    median: FiniteFloat | None
    p75: FiniteFloat | None


class CatalogConcentration(DatasetRecord):
    eligible_artists: int
    eligible_streams: FiniteFloat | None
    top_artist_share: Fraction | None
    top_three_share: Fraction | None
    hhi: Fraction | None


class OpportunityContribution(DatasetRecord):
    feature: str
    raw_value: FiniteFloat | None
    score: Score | None
    configured_weight: Fraction
    effective_weight: Fraction | None
    contribution: Score | None


class CatalogScore(DatasetRecord):
    base_score: Score | None
    final_score: Score | None
    coverage: Fraction
    eligible_artists: int
    contributions: list[OpportunityContribution]
    unavailable_reason: str | None


class MarketSignal(DatasetRecord):
    category: str
    kind: Literal["opportunity", "risk", "evidence"]
    evidence: dict[str, FiniteFloat]
    representative_artist_ids: list[ArtistId]


class CatalogCohort(DatasetRecord):
    dimension: CohortDimension
    cohort: str
    artist_count: int
    eligible_artist_count: int
    observation_coverage: Fraction
    cohort_coverage: Fraction
    observed_streams: FiniteFloat | None
    observed_day_count: int
    average_daily_observed_streams: FiniteFloat | None
    previous_daily_streams: FiniteFloat | None
    recent_daily_streams: FiniteFloat | None
    aggregate_growth_pct: FiniteFloat | None
    artist_growth_pct: Distribution
    positive_growth_breadth: Fraction | None
    growing_artists: int
    declining_artists: int
    median_momentum: Score | None
    median_acceleration: Score | None
    median_trend_persistence: Score | None
    breakout_scores: Distribution
    top_positive_change_share: Fraction | None
    catalog_concentration: CatalogConcentration
    opportunity_score: CatalogScore
    signals: list[MarketSignal]
    warnings: list[str]


class CohortDetail(CatalogCohort):
    genre_artist_counts: dict[str, int]
    lifecycle_distribution: dict[LifecycleState, int]


class MarketCohortDetail(MarketScope):
    item: CohortDetail


class MarketCohortPage(MarketScope):
    items: list[CohortDetail]
    total: int
    limit: int
    offset: int


class MarketOpportunityPage(MarketScope):
    items: list[CatalogCohort]
    total: int
    limit: int
    offset: int


class MarketTrendPoint(DatasetRecord):
    date: date
    contributing_artists: int
    observed_streams: FiniteFloat | None
    average_streams_per_contributing_artist: FiniteFloat | None
    coverage: Fraction
    missing_observations: int
    incomplete: bool
    comparable_streams: FiniteFloat | None


class MarketTrends(MarketScope):
    genre: str | None
    country: str | None
    artist_count: int
    comparable_artist_count: int
    points: list[MarketTrendPoint]
