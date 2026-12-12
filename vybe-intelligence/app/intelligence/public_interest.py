"""Local analysis of daily Wikipedia pageviews. Public interest is not music consumption."""

from dataclasses import dataclass
from datetime import date, timedelta
from math import exp
from pathlib import Path

import numpy as np
import polars as pl

from app.data.niche_catalog import NicheCatalog
from app.data.pageviews import METRIC, LivePageviews, PageviewSnapshot, load_snapshot
from app.data.wikidata import wikidata_artist_id
from app.intelligence.features.anomalies import anomaly_measurements
from app.intelligence.features.statistics import (
    acceleration_parts,
    consistency_parts,
    interval_directions,
    period_medians,
)
from app.intelligence.forecasting.baselines import ModelFailure, Values
from app.intelligence.forecasting.statistical import ETS_HISTORY_DAYS, fit_ets, prepared_log_series
from app.intelligence.forecasting.store import aligned_values
from app.intelligence.real import capability, fallback_forecast
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ForecastHorizon
from app.schemas.public_interest import (
    PublicInterestAnomaly,
    PublicInterestCoverage,
    PublicInterestForecast,
    PublicInterestHistory,
    PublicInterestIntelligence,
    PublicInterestObservation,
    PublicInterestProvenance,
)
from app.schemas.real import RealForecastPoint, RealIdentity

LIMITATIONS = [
    "Daily human pageviews of one English Wikipedia article: public interest, not listening.",
    "These values do not measure or predict streams, listeners or saves.",
    "Views of redirects and earlier article titles are not included.",
    "Forecasts are experimental, without calibrated intervals.",
]
# Capabilities whose thresholds or models were built for synthetic streaming activity.
UNSUPPORTED = {
    "lifecycle": "lifecycle_thresholds_calibrated_for_stream_activity",
    "breakout": "no_validated_public_interest_method",
    "similarity": "no_validated_public_interest_method",
    "market": "no_validated_public_interest_method",
    "recommendations": "no_validated_public_interest_method",
}


def model_inputs(rows: pl.DataFrame, period_start: date, cutoff: date) -> Values:
    """Calendar-aligned values using only days up to the cutoff."""
    start = date.fromordinal(
        max(period_start.toordinal(), cutoff.toordinal() - ETS_HISTORY_DAYS + 1)
    )
    values = aligned_values(rows, METRIC, start, cutoff)
    prepared_log_series(values)
    return values


@dataclass(frozen=True)
class Visible:
    provenance: PublicInterestProvenance | None
    rows: pl.DataFrame | None
    cutoff: date | None
    reason: str | None


class PublicInterestService:
    def __init__(
        self,
        directory: Path | None,
        live: LivePageviews | None = None,
        niche: NicheCatalog | None = None,
    ) -> None:
        self.live = live
        self.niche = niche
        self.snapshot: PageviewSnapshot | None = None
        if directory is not None:
            try:
                self.snapshot = load_snapshot(directory)
            except (OSError, ValueError, KeyError, TypeError, pl.exceptions.PolarsError):
                self.snapshot = None

    def observed_days(self) -> dict[str, int]:
        articles = self.snapshot.articles if self.snapshot else {}
        return {artist_id: row["observed_days"] for artist_id, row in articles.items()}

    def visible(self, identity: RealIdentity, as_of: date | None) -> Visible:
        if self.niche and (history := self.niche.history(identity.artist_id)):
            provenance, observations = history
            cutoff = as_of or provenance.period_end
            rows = pl.DataFrame(
                observations, schema={"date": pl.Date, METRIC: pl.Int64}, orient="row"
            ).filter(pl.col("date") <= cutoff)
            return Visible(
                provenance, rows, cutoff, None if rows.height else "no_observations_at_cutoff"
            )
        snapshot = self.snapshot
        artist_id = identity.artist_id
        article = snapshot.articles.get(artist_id) if snapshot else None
        if snapshot and (not article or not article["observed_days"]):
            if qid := identity.provider_ids.get("wikidata"):
                artist_id = wikidata_artist_id(qid)
                article = snapshot.articles.get(artist_id)
        if not article or (not article["observed_days"] and identity.wikipedia_title):
            if self.live and identity.wikipedia_title:
                provenance, rows, reason = self.live.fetch(identity.wikipedia_title)
                if reason:
                    return Visible(None, None, as_of, reason)
                cutoff = as_of or provenance.period_end
                rows = rows.filter(pl.col("date") <= cutoff)
                return Visible(
                    provenance, rows, cutoff, None if rows.height else "no_observations_at_cutoff"
                )
            return Visible(
                None,
                None,
                as_of or (snapshot.end if snapshot else None),
                "artist_not_in_public_interest_snapshot"
                if snapshot
                else "public_interest_snapshot_not_available",
            )
        cutoff = as_of or snapshot.end
        provenance = PublicInterestProvenance(
            license=snapshot.manifest["license"],
            project=snapshot.manifest["project"],
            access=snapshot.manifest["access"],
            agent=snapshot.manifest["agent"],
            article_title=article["title"],
            collected_at=snapshot.manifest["collected_at"],
            period_start=snapshot.start,
            period_end=snapshot.end,
            revision=snapshot.revision,
            observed_days=article["observed_days"],
            expected_days=(snapshot.end - snapshot.start).days + 1,
        )
        rows = snapshot.history(artist_id).filter(pl.col("date") <= cutoff)
        reason = None if rows.height else "no_observations_at_cutoff"
        return Visible(provenance, rows, cutoff, reason)

    def history(
        self, identity: RealIdentity, as_of: date | None, limit: int, offset: int
    ) -> PublicInterestHistory:
        view = self.visible(identity, as_of)
        items, total = [], 0
        if view.reason is None:
            # Every calendar day from the period start, so that gaps stay visible as null.
            end = min(view.cutoff, view.provenance.period_end)
            days = pl.date_range(view.provenance.period_start, end, eager=True).to_frame("date")
            grid = days.join(view.rows.select("date", METRIC), on="date", how="left")
            total = grid.height
            items = [
                PublicInterestObservation(**row)
                for row in grid.slice(offset, limit).iter_rows(named=True)
            ]
        return PublicInterestHistory(
            artist=identity,
            provenance=view.provenance,
            availability=capability(view.reason),
            limitations=LIMITATIONS,
            as_of=view.cutoff,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    def intelligence(
        self, identity: RealIdentity, as_of: date | None, window: AnalysisWindow
    ) -> PublicInterestIntelligence:
        view = self.visible(identity, as_of)
        momentum = acceleration = stability = directions = None
        events, eligible, observed = [], 0, 0
        if view.reason is None:
            days = int(window)
            # Anomaly baselines need the 28 days before the analysis window.
            first = view.cutoff - timedelta(days=days + 27)
            values = aligned_values(view.rows, METRIC, first, view.cutoff)
            recent = values[-days:]
            observed = int(np.isfinite(recent).sum())
            momentum = period_medians(recent)
            acceleration = acceleration_parts(recent)
            stability = consistency_parts(recent)
            directions = interval_directions(recent)
            events, eligible = anomaly_measurements(values, view.cutoff, window)
        momentum_pct = (
            100 * (momentum[1] / momentum[0] - 1) if momentum and momentum[0] > 0 else None
        )
        acceleration_pct = (
            100 * (acceleration[1] - acceleration[0]) / (1 + acceleration[2])
            if acceleration
            else None
        )
        consistency = exp(-stability[0] / 0.1) * (1 - 0.5 * stability[1]) if stability else None
        capabilities = {
            name: capability(None if present else "insufficient_data_at_cutoff")
            for name, present in (
                ("momentum", momentum_pct is not None),
                ("acceleration", acceleration_pct is not None),
                ("consistency", consistency is not None),
                ("persistence", directions is not None),
                ("volatility", stability is not None),
                ("anomaly_detection", eligible > 0),
            )
        } | {name: capability(reason) for name, reason in UNSUPPORTED.items()}
        return PublicInterestIntelligence(
            artist=identity,
            provenance=view.provenance,
            availability=capability(view.reason),
            limitations=LIMITATIONS,
            as_of=view.cutoff,
            window_days=window,
            observed_view_days=observed,
            momentum_pct=momentum_pct,
            acceleration_pct_of_median_per_day=acceleration_pct,
            consistency=consistency,
            positive_interval_fraction=directions[0] / sum(directions) if directions else None,
            daily_log_change_volatility=stability[0] if stability else None,
            anomaly_eligible_days=eligible,
            anomalies=[
                PublicInterestAnomaly(
                    date=item.date,
                    observed_views=item.observed,
                    expected_views=item.expected,
                    robust_z=item.robust_z,
                )
                for item in events
            ],
            capabilities=capabilities,
        )

    def forecast(
        self, identity: RealIdentity, as_of: date | None, horizon: ForecastHorizon
    ) -> PublicInterestForecast:
        view = self.visible(identity, as_of)
        model = configuration = fallback = None
        points = []
        reason = view.reason
        if reason is None:
            try:
                if view.cutoff > view.provenance.period_end:
                    raise ModelFailure("cutoff_outside_observed_period")
                values = model_inputs(view.rows, view.provenance.period_start, view.cutoff)
                try:
                    fit = fit_ets(values, int(horizon))
                    model, configuration, path = "ets", fit.configuration, fit.path
                except ModelFailure as error:
                    fallback = error.reason
                    model, path = fallback_forecast(values, int(horizon))
                points = [
                    RealForecastPoint(date=view.cutoff + timedelta(days=step), value=float(value))
                    for step, value in enumerate(path, start=1)
                ]
            except ModelFailure as error:
                reason = error.reason
        return PublicInterestForecast(
            artist=identity,
            provenance=view.provenance,
            availability=capability(reason),
            limitations=LIMITATIONS,
            as_of=view.cutoff,
            horizon_days=horizon,
            model=model,
            ets_configuration=configuration,
            fallback_used=bool(model and fallback),
            fallback_reason=fallback,
            points=points,
        )

    def coverage(self) -> PublicInterestCoverage:
        snapshot = self.snapshot
        records = list(snapshot.articles.values()) if snapshot else []
        expected = (snapshot.end - snapshot.start).days + 1 if snapshot else 0
        return PublicInterestCoverage(
            status="available" if snapshot else "not_available",
            source="Wikimedia Analytics API" if snapshot else None,
            license=snapshot.manifest["license"] if snapshot else None,
            revision=snapshot.revision if snapshot else None,
            period_start=snapshot.start if snapshot else None,
            period_end=snapshot.end if snapshot else None,
            requested_artists=len(records),
            artists_with_observations=sum(row["observed_days"] > 0 for row in records),
            observed_artist_days=snapshot.views.height if snapshot else 0,
            expected_artist_days=expected * len(records),
            limitations=LIMITATIONS,
        )
