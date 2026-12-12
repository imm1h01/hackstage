"""Point-in-time statistics for the observed artist catalog."""

from collections import Counter
from datetime import date
from functools import lru_cache

import numpy as np
import polars as pl
from numpy.typing import NDArray

from app.intelligence.analysis import AnalysisService
from app.intelligence.features.definitions import FEATURE_VERSION
from app.intelligence.lifecycle.service import LifecycleService
from app.schemas.artists import Artist
from app.schemas.features import AnalysisWindow
from app.schemas.market import (
    CatalogCohort,
    CatalogConcentration,
    CatalogScore,
    CohortDetail,
    CohortDimension,
    Distribution,
    MarketDefinitions,
    MarketScope,
    MarketSignal,
    MarketTrendPoint,
    MarketTrends,
    OpportunityContribution,
)
from app.schemas.telemetry import CacheSummary

type Values = NDArray[np.float64]
VERSION = "market-radar-1.0.0"
MIN_SCORE_ARTISTS = 5
MIN_COVERAGE = 0.80
WEIGHTS = {"aggregate_growth": 0.30, "positive_growth_breadth": 0.30, "median_breakout": 0.40}
GROWTH_SCALE = 25.0
GROWTH_SIGNAL_PCT = 10.0
BROAD_GROWTH_THRESHOLD = 0.70
BREAKOUT_THRESHOLD = 50.0
CONCENTRATION_THRESHOLD = 0.50

SIGNAL_RULES = {
    "broad_catalog_growth": "Aggregate growth >= 10% and positive growth breadth >= 70%.",
    "broad_positive_momentum": "Positive growth breadth >= 70%.",
    "promising_artist_cohort": "Median descriptive Breakout score >= 50.",
    "concentrated_growth": "Aggregate growth > 0% and the largest artist contributes at least "
    "50% of summed positive changes in average daily streams.",
    "declining_catalog_segment": "Aggregate stream growth <= -10%.",
    "insufficient_evidence": "At least one eligibility rule for the opportunity score failed.",
}


def definitions() -> MarketDefinitions:
    return MarketDefinitions(
        methodology_version=VERSION,
        minimum_score_artists=MIN_SCORE_ARTISTS,
        minimum_cohort_coverage=MIN_COVERAGE,
        score_weights=WEIGHTS,
        metrics={
            "streams": "Observed daily stream events, additive across catalog artist rows.",
            "listeners_and_saves": "Artist observations used by Trend DNA. The radar "
            "publishes stream totals only.",
            "artist_country": "Roster country metadata for the artist.",
            "trend_dna_and_breakout": "Artist-level descriptive scores at the same cutoff.",
        },
        unavailable_metrics={
            "cross_platform_spread": "Comparable channel observations are unavailable.",
            "market_saturation_risk": "Independent market saturation observations are unavailable.",
            "market_fit": "Independent genre-market interest and market activity are unavailable.",
            "market_region": "The roster only identifies artist country.",
            "audience_demand_and_industry_share": "Audience location, deduplicated listeners "
            "and the industry denominator are unavailable.",
            "forecast_context": "Catalog forecasts are outside the current radar methodology.",
        },
        methods={
            "cohort": "Each artist has one primary genre and one country. The same complete-window "
            "artists contribute to both comparison halves.",
            "growth": "Compare total daily mean streams over equal first and last halves, omitting "
            "the center day of odd windows. Individual growth requires a positive previous mean.",
            "trends": "Daily observed totals include all contributors. Comparable totals use the "
            "fixed complete-window cohort. Missing observations stay missing.",
            "catalog_concentration": "Sum of squared stream shares among complete-window artists "
            "over the full window, on a 0–1 scale.",
            "opportunity_score": "Weighted mean of 50 + 50*tanh(growth_pct/25), 100 times positive "
            "growth breadth, and median Breakout score. All three are required.",
            "score_eligibility": "At least five complete artists, 80% complete roster coverage, "
            "five positive growth baselines and five Breakout scores covering at least 80% "
            "of complete artists.",
            "interpretation": "Descriptive opportunity and risk signals for the observed catalog. "
            "The 0–100 opportunity score describes relative evidence within that catalog.",
        },
        signal_rules=SIGNAL_RULES,
    )


def distribution(values: Values) -> Distribution:
    finite = values[np.isfinite(values)]
    if not finite.size:
        return Distribution(count=0, p25=None, median=None, p75=None)
    p25, median, p75 = np.quantile(finite, [0.25, 0.50, 0.75])
    return Distribution(count=len(finite), p25=p25, median=median, p75=p75)


def growth_pct(previous: float, recent: float) -> float | None:
    return 100 * (recent / previous - 1) if previous > 0 else None


def comparison_means(values: Values, window: int) -> tuple[Values, Values]:
    """Means over equal earlier and later calendar halves, excluding an odd center day."""
    half = window // 2
    return values[:, :half].mean(axis=1), values[:, -half:].mean(axis=1)


def concentration(totals: Values) -> CatalogConcentration:
    total = float(totals.sum())
    shares = np.sort(totals / total)[::-1] if total > 0 else np.array([])
    return CatalogConcentration(
        eligible_artists=len(totals),
        eligible_streams=total if totals.size else None,
        top_artist_share=float(shares[0]) if shares.size else None,
        top_three_share=float(np.clip(shares[:3].sum(), 0, 1)) if shares.size else None,
        hhi=float(np.clip(np.dot(shares, shares), 0, 1)) if shares.size else None,
    )


def opportunity_score(
    aggregate: float | None,
    breadth: float | None,
    breakout: Distribution,
    cohort_coverage: float,
    eligible: int,
    growth_count: int,
) -> CatalogScore:
    raw = (aggregate, breadth, breakout.median)
    scores = (
        None if aggregate is None else float(50 + 50 * np.tanh(aggregate / GROWTH_SCALE)),
        None if breadth is None else 100 * breadth,
        breakout.median,
    )
    coverage = sum(
        weight for weight, value in zip(WEIGHTS.values(), scores, strict=True) if value is not None
    )
    reason = None
    if eligible < MIN_SCORE_ARTISTS:
        reason = "insufficient_complete_artists"
    elif cohort_coverage < MIN_COVERAGE:
        reason = "insufficient_cohort_coverage"
    elif growth_count < MIN_SCORE_ARTISTS or aggregate is None or breadth is None:
        reason = "insufficient_positive_baselines"
    elif (
        breakout.median is None
        or breakout.count < MIN_SCORE_ARTISTS
        or breakout.count / eligible < MIN_COVERAGE
    ):
        reason = "insufficient_breakout_coverage"
    contributions = [
        OpportunityContribution(
            feature=name,
            raw_value=value,
            score=score,
            configured_weight=weight,
            effective_weight=weight if reason is None else None,
            contribution=score * weight if reason is None and score is not None else None,
        )
        for (name, weight), value, score in zip(WEIGHTS.items(), raw, scores, strict=True)
    ]
    total = float(np.clip(sum(item.contribution or 0.0 for item in contributions), 0, 100))
    return CatalogScore(
        base_score=total if reason is None else None,
        final_score=total if reason is None else None,
        coverage=coverage,
        eligible_artists=eligible,
        contributions=contributions,
        unavailable_reason=reason,
    )


def representatives(values: Values, artists: list[Artist], *, positive: bool = False) -> list[str]:
    ranked = sorted(
        (
            (-float(value), artist.artist_id)
            for value, artist in zip(values, artists, strict=True)
            if np.isfinite(value) and (not positive or value > 0)
        ),
    )
    return [artist_id for _, artist_id in ranked[:3]]


def discovery_signals(
    artists: list[Artist],
    deltas: Values,
    breakout: Values,
    aggregate: float | None,
    breadth: float | None,
    largest_share: float | None,
    score: CatalogScore,
    coverage: float,
) -> list[MarketSignal]:
    if score.unavailable_reason is not None:
        return [
            MarketSignal(
                category="insufficient_evidence",
                kind="evidence",
                evidence={"complete_artists": len(artists), "cohort_coverage": coverage},
                representative_artist_ids=[],
            )
        ]
    assert aggregate is not None and breadth is not None
    records = []
    leaders = representatives(deltas, artists, positive=True)
    if breadth >= BROAD_GROWTH_THRESHOLD:
        records.append(
            MarketSignal(
                category="broad_catalog_growth"
                if aggregate >= GROWTH_SIGNAL_PCT
                else "broad_positive_momentum",
                kind="opportunity",
                evidence={"aggregate_growth_pct": aggregate, "positive_growth_breadth": breadth},
                representative_artist_ids=leaders,
            )
        )
    median_breakout = distribution(breakout).median
    if median_breakout is not None and median_breakout >= BREAKOUT_THRESHOLD:
        records.append(
            MarketSignal(
                category="promising_artist_cohort",
                kind="opportunity",
                evidence={"median_breakout": median_breakout},
                representative_artist_ids=representatives(breakout, artists),
            )
        )
    if aggregate > 0 and largest_share is not None and largest_share >= CONCENTRATION_THRESHOLD:
        records.append(
            MarketSignal(
                category="concentrated_growth",
                kind="risk",
                evidence={
                    "top_positive_change_share": largest_share,
                    "aggregate_growth_pct": aggregate,
                },
                representative_artist_ids=leaders,
            )
        )
    if aggregate <= -GROWTH_SIGNAL_PCT:
        records.append(
            MarketSignal(
                category="declining_catalog_segment",
                kind="risk",
                evidence={"aggregate_growth_pct": aggregate, "positive_growth_breadth": breadth},
                representative_artist_ids=representatives(-deltas, artists, positive=True),
            )
        )
    return records


def stream_grid(
    metrics: pl.DataFrame, artist_indices: dict[str, int], cutoff: date, window: int
) -> Values:
    result = np.full((len(artist_indices), window), np.nan)
    if not {"date", "artist_id", "streams"} <= set(metrics.columns):
        return result
    first = cutoff.toordinal() - window + 1
    rows = (
        metrics.filter(pl.col("date").is_between(date.fromordinal(max(1, first)), cutoff))
        .select("artist_id", "date", "streams")
        .filter(~pl.struct("artist_id", "date").is_duplicated())
        .filter(pl.col("artist_id").is_in(list(artist_indices)))
    )
    if rows.is_empty():
        return result
    values = rows["streams"].cast(pl.Float64, strict=False).to_numpy()
    usable = np.isfinite(values) & (values >= 0)
    days = (rows["date"].to_numpy() - np.datetime64(cutoff)).astype(int) + window - 1
    indices = np.array([artist_indices[artist_id] for artist_id in rows["artist_id"]])
    result[indices[usable], days[usable]] = values[usable]
    return result


class MarketService:
    def __init__(
        self, analysis: AnalysisService, lifecycle: LifecycleService, dataset_revision: str
    ) -> None:
        self.analysis = analysis
        self.lifecycle = lifecycle
        self.dataset_revision = dataset_revision
        self.telemetry = analysis.telemetry
        self.artists = list(analysis.dataset.artists)
        self.indices = {artist.artist_id: i for i, artist in enumerate(self.artists)}
        self.supports_features = {"streams", "listeners", "saves"} <= set(
            analysis.dataset.metrics.columns
        )
        self._grid = lru_cache(maxsize=12)(self._load_grid)
        self._cohort = lru_cache(maxsize=128)(self._summarize)

    def scope(self, as_of: date | None, window: AnalysisWindow) -> MarketScope:
        dataset = self.analysis.dataset.summary
        cutoff = as_of or dataset.end_date
        return MarketScope(
            as_of=cutoff,
            window_days=window,
            provenance=dataset.provenance,
            methodology_version=VERSION,
            start_date=date.fromordinal(max(1, cutoff.toordinal() - window + 1)),
        )

    def filter(self, genre: str | None, country: str | None) -> tuple[int, ...]:
        return tuple(
            i
            for i, artist in enumerate(self.artists)
            if (genre is None or artist.genre.casefold() == genre.casefold())
            and (country is None or artist.country.casefold() == country.casefold())
        )

    def groups(
        self, dimension: CohortDimension, indices: tuple[int, ...]
    ) -> dict[str, tuple[int, ...]]:
        labels: dict[str, str] = {}
        groups: dict[str, list[int]] = {}
        for i in indices:
            name = self.artists[i].genre if dimension == "genre" else self.artists[i].country
            label = labels.setdefault(name.casefold(), name)
            groups.setdefault(label, []).append(i)
        return {name: tuple(members) for name, members in groups.items()}

    def _load_grid(self, revision: str, version: str, cutoff: date, window: int) -> Values:
        return stream_grid(self.analysis.dataset.metrics, self.indices, cutoff, window)

    def _values(self, cutoff: date, window: AnalysisWindow, members: tuple[int, ...]) -> Values:
        return self._grid(self.dataset_revision, VERSION, cutoff, window)[list(members)]

    def summary(
        self, dimension: CohortDimension, name: str, members: tuple[int, ...], scope: MarketScope
    ) -> CatalogCohort:
        return self._cohort(
            self.dataset_revision,
            VERSION,
            FEATURE_VERSION,
            self.analysis.config.version,
            dimension,
            name,
            members,
            scope.as_of,
            scope.window_days,
        )

    def _summarize(
        self,
        revision: str,
        version: str,
        feature_version: str,
        scoring_version: str,
        dimension: CohortDimension,
        name: str,
        members: tuple[int, ...],
        cutoff: date,
        window: AnalysisWindow,
    ) -> CatalogCohort:
        with self.telemetry.time("market_cohort"):
            return self._aggregate(dimension, name, members, cutoff, window)

    def _aggregate(
        self,
        dimension: CohortDimension,
        name: str,
        members: tuple[int, ...],
        cutoff: date,
        window: AnalysisWindow,
    ) -> CatalogCohort:
        values = self._values(cutoff, window, members)
        observed = np.isfinite(values)
        complete = observed.all(axis=1)
        matched = values[complete]
        selected = [self.artists[i] for i, usable in zip(members, complete, strict=True) if usable]
        count = len(selected)
        coverage = count / len(members) if members else 0
        previous, recent = comparison_means(matched, window)
        deltas = recent - previous
        previous_total = float(previous.sum()) if count else None
        recent_total = float(recent.sum()) if count else None
        aggregate = growth_pct(previous_total, recent_total) if count else None
        growth = 100 * (recent[previous > 0] / previous[previous > 0] - 1)
        growing = int((growth > 0).sum())
        declining = int((growth < 0).sum())
        breadth = growing / len(growth) if len(growth) else None
        positive = deltas[deltas > 0]
        top_share = float(positive.max() / positive.sum()) if positive.size else None
        features, breakout = self._artist_scores(selected, cutoff, window)
        breakout_dist = distribution(breakout)
        score = opportunity_score(aggregate, breadth, breakout_dist, coverage, count, len(growth))
        observed_days = int(observed.any(axis=0).sum())
        total = float(np.nansum(values)) if observed_days else None
        warnings = (
            ["synthetic_catalog"]
            if self.analysis.dataset.summary.provenance.source == "synthetic"
            else []
        )
        if coverage < 1:
            warnings.append("incomplete_observations")
        if count and previous_total == 0:
            warnings.append("zero_previous_activity")
        if score.unavailable_reason is not None:
            warnings.append(score.unavailable_reason)
        return CatalogCohort(
            dimension=dimension,
            cohort=name,
            artist_count=len(members),
            eligible_artist_count=count,
            observation_coverage=float(observed.mean()) if observed.size else 0,
            cohort_coverage=coverage,
            observed_streams=total,
            observed_day_count=observed_days,
            average_daily_observed_streams=total / observed_days if observed_days else None,
            previous_daily_streams=previous_total,
            recent_daily_streams=recent_total,
            aggregate_growth_pct=aggregate,
            artist_growth_pct=distribution(growth),
            positive_growth_breadth=breadth,
            growing_artists=growing,
            declining_artists=declining,
            median_momentum=distribution(features[:, 0]).median,
            median_acceleration=distribution(features[:, 1]).median,
            median_trend_persistence=distribution(features[:, 2]).median,
            breakout_scores=breakout_dist,
            top_positive_change_share=top_share,
            catalog_concentration=concentration(matched.sum(axis=1)),
            opportunity_score=score,
            signals=discovery_signals(
                selected, deltas, breakout, aggregate, breadth, top_share, score, coverage
            ),
            warnings=warnings,
        )

    def _artist_scores(
        self, artists: list[Artist], cutoff: date, window: AnalysisWindow
    ) -> tuple[Values, Values]:
        features = np.full((len(artists), 3), np.nan)
        breakout = np.full(len(artists), np.nan)
        if self.supports_features:
            for i, artist in enumerate(artists):
                trend, _ = self.analysis.feature_profile(artist.artist_id, window, cutoff)
                by_name = {feature.name: feature.score for feature in trend.features}
                features[i] = [
                    by_name.get(name) for name in ("momentum", "acceleration", "trend_persistence")
                ]
                breakout[i] = self.analysis.breakout(artist.artist_id, window, cutoff).final_score
        return features, breakout

    def detail(
        self, summary: CatalogCohort, members: tuple[int, ...], scope: MarketScope
    ) -> CohortDetail:
        with self.telemetry.time("market_lifecycle_context"):
            states = Counter()
            values = self._values(scope.as_of, scope.window_days, members)
            for i, usable in zip(members, np.isfinite(values).any(axis=1), strict=True):
                state = "insufficient_data"
                if usable:
                    state = (
                        self.lifecycle.timeline(
                            self.artists[i].artist_id, scope.window_days, scope.as_of, "streams"
                        )
                        .at(scope.as_of, scope.window_days)
                        .current_state
                    )
                states[state] += 1
            genres = self.groups("genre", members)
            return CohortDetail(
                **summary.model_dump(),
                genre_artist_counts={
                    name: len(members) for name, members in sorted(genres.items())
                },
                lifecycle_distribution=dict(sorted(states.items())),
            )

    def trends(
        self, genre: str | None, country: str | None, members: tuple[int, ...], scope: MarketScope
    ) -> MarketTrends:
        with self.telemetry.time("market_trends"):
            values = self._values(scope.as_of, scope.window_days, members)
            mask = np.isfinite(values)
            comparable = values[mask.all(axis=1)]
            contributing = mask.sum(axis=0)
            totals = np.nansum(values, axis=0)
            comparable_totals = comparable.sum(axis=0)
            first = scope.as_of.toordinal() - scope.window_days + 1
            points = []
            for offset, raw_count in enumerate(contributing):
                if first + offset < 1:
                    continue
                count, total = int(raw_count), float(totals[offset])
                points.append(
                    MarketTrendPoint(
                        date=date.fromordinal(first + offset),
                        contributing_artists=count,
                        observed_streams=total if count else None,
                        average_streams_per_contributing_artist=total / count if count else None,
                        coverage=count / len(members) if members else 0,
                        missing_observations=len(members) - count,
                        incomplete=count < len(members) or not members,
                        comparable_streams=float(comparable_totals[offset])
                        if comparable.size
                        else None,
                    )
                )
            return MarketTrends(
                **scope.model_dump(),
                genre=genre,
                country=country,
                artist_count=len(members),
                comparable_artist_count=len(comparable),
                points=points,
            )

    def cache_summary(self) -> dict[str, CacheSummary]:
        result = {}
        for label, cache in (("market_stream_grid", self._grid), ("market_cohort", self._cohort)):
            info = cache.cache_info()
            total = info.hits + info.misses
            result[label] = CacheSummary(
                hits=info.hits,
                misses=info.misses,
                hit_rate=info.hits / total if total else None,
                entries=info.currsize,
                capacity=info.maxsize,
            )
        return result
