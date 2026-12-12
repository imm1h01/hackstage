"""Isolated analysis of authorized artist histories with local statistical models."""

import json
from datetime import date, timedelta
from math import exp
from pathlib import Path

import numpy as np
import polars as pl

from app.data.real_dataset import granted_metrics, load_for_handoff, metric_access
from app.data.wikidata import QID, WikidataSearch, wikidata_artist_id
from app.intelligence.features.anomalies import anomaly_measurements
from app.intelligence.features.statistics import (
    acceleration_parts,
    consistency_parts,
    period_medians,
)
from app.intelligence.features.windows import prepare_window
from app.intelligence.forecasting.baselines import (
    ModelFailure,
    Values,
    moving_average_path,
    naive_path,
    seasonal_naive_path,
)
from app.intelligence.forecasting.statistical import (
    ETS_HISTORY_DAYS,
    ETS_MINIMUM_DAYS,
    fit_ets,
    prepared_log_series,
)
from app.intelligence.forecasting.store import aligned_values
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ForecastHorizon
from app.schemas.real import (
    RealAnomaly,
    RealArtistPage,
    RealCapability,
    RealDatasetStatus,
    RealForecast,
    RealForecastMetric,
    RealForecastPoint,
    RealHistory,
    RealIdentity,
    RealIntelligence,
    RealObservation,
    RealProfile,
    RealSearch,
    RealTrend,
)
from vybe_collector.contract import DEFINITIONS
from vybe_collector.coverage import FORECAST_METRICS, ets_check
from vybe_collector.export import RealDataset

ROSTER = Path(__file__).resolve().parents[2] / "benchmarks/real_artists_100.json"
LIMITATIONS = [
    "Wikidata provides identity metadata. Daily counts require an authorized collector export.",
    "Real histories are isolated from the synthetic catalog and its models.",
    "Real local forecasts have no calibrated intervals or established real-world reliability.",
]


def capability(reason: str | None = None) -> RealCapability:
    return RealCapability(status="unavailable" if reason else "available", reason=reason)


def identities_from_roster(path: Path) -> dict[str, RealIdentity]:
    if not path.is_file():
        return {}
    rows = json.loads(path.read_bytes())["artists"]
    result = {}
    for item in rows:
        qid = item["provider_identifiers"].get("wikidata")
        if qid is None or not QID.fullmatch(qid):
            continue
        artist_id = wikidata_artist_id(qid)
        if item["artist_id"] != artist_id or artist_id in result:
            raise ValueError("Invalid benchmark artist identity")
        result[artist_id] = RealIdentity(
            artist_id=artist_id,
            name=item["artist_name"],
            provider_ids={"wikidata": qid},
            aliases=[],
            genre=None,
            country=None,
            identity_source="wikidata",
            match_status="verified_identity",
        )
    return result


def forecast_inputs(
    dataset: RealDataset, artist_id: str, metric: RealForecastMetric, cutoff: date
) -> Values:
    period = dataset.manifest.provenance.expected_period
    if not period.start <= cutoff <= period.end:
        raise ModelFailure("cutoff_outside_authorized_period")
    if metric not in granted_metrics(dataset, artist_id, "forecasting"):
        raise ModelFailure("forecasting_not_authorized_or_metric_missing")
    rows = dataset.history(artist_id, (metric,), use="forecasting")
    start = date.fromordinal(
        max(period.start.toordinal(), cutoff.toordinal() - ETS_HISTORY_DAYS + 1)
    )
    values = aligned_values(rows, metric, start, cutoff)
    precheck = ets_check([int(value) if np.isfinite(value) else None for value in values])
    if precheck:
        raise ModelFailure(precheck[0])
    prepared_log_series(values)
    return values


def fallback_forecast(values: Values, horizon: int) -> tuple[str, Values]:
    for name, predict in (
        ("seasonal_naive", seasonal_naive_path),
        ("moving_average", moving_average_path),
        ("naive", naive_path),
    ):
        try:
            return name, predict(values, horizon)
        except ModelFailure:
            continue
    raise ModelFailure("local_models_failed")


class RealCatalog:
    def __init__(
        self,
        path: Path | None,
        search: WikidataSearch,
        *,
        roster_path: Path = ROSTER,
        public_interest: dict[str, int] | None = None,
    ) -> None:
        # Observed pageview days per artist. A separate metric that never counts as history.
        self.public_interest = public_interest or {}
        self.dataset, self.dataset_status = load_for_handoff(path)
        self.provider = search
        self.roster = identities_from_roster(roster_path)
        self.imported = {}
        self.records = {}
        self.wikidata_anchors = {}
        if self.dataset is not None:
            self.imported = {
                row.artist_id: RealIdentity(
                    artist_id=row.artist_id,
                    name=row.name,
                    provider_ids=row.identities,
                    aliases=row.aliases,
                    genre=row.genre,
                    country=row.country,
                    identity_source="collector",
                    match_status="verified_identity",
                )
                for row in self.dataset.artists
            }
            self.records = {row["artist_id"]: row for row in self.dataset.coverage["artists"]}
            self.wikidata_anchors = {
                item.provider_ids["wikidata"]: identity
                for identity, item in self.imported.items()
                if "wikidata" in item.provider_ids
            }

    def active(self) -> RealDataset | None:
        if self.dataset is not None:
            try:
                # Expiry must also be enforced for a process running across midnight.
                self.dataset.require_handoff_permission()
            except ValueError:
                return None
        return self.dataset

    def known(self, dataset: RealDataset | None) -> dict[str, RealIdentity]:
        if dataset is None:
            return self.roster
        return {
            **{
                artist_id: identity
                for artist_id, identity in self.roster.items()
                if identity.provider_ids["wikidata"] not in self.wikidata_anchors
            },
            **self.imported,
        }

    def find(self, artist_id: str, dataset: RealDataset | None) -> RealIdentity | None:
        identity = self.known(dataset).get(artist_id) or self.provider.find(artist_id)
        return self._match_anchor(identity, dataset) if identity else None

    def _match_anchor(self, identity: RealIdentity, dataset: RealDataset | None) -> RealIdentity:
        if dataset and (qid := identity.provider_ids.get("wikidata")) in self.wikidata_anchors:
            return self.imported[self.wikidata_anchors[qid]]
        return identity

    def profile(
        self, identity: RealIdentity, dataset: RealDataset | None, as_of: date | None = None
    ) -> RealProfile:
        record = self.records.get(identity.artist_id) if dataset else None
        metrics = (
            metric_access(dataset, identity.artist_id, record, as_of) if record is not None else {}
        )
        historic = any(item.observed_days for item in metrics.values())
        dataset_id = dataset.manifest.dataset_id if record is not None else None
        availability = {
            "identity": capability(),
            "history": capability(None if historic else "descriptive_history_unavailable"),
        }
        for key in ("trend_dna", "momentum", "acceleration", "consistency", "anomaly_detection"):
            availability[key] = capability(
                "evaluate_at_requested_cutoff"
                if metrics.get("streams") and metrics["streams"].observed_days
                else "streams_history_unavailable"
            )
        for key in ("lifecycle", "breakout", "similarity", "market", "recommendations"):
            availability[key] = capability("real_data_method_unvalidated")
        for metric in FORECAST_METRICS:
            info = record["forecasting"][metric] if record is not None else None
            reason = "authorized_history_not_supplied"
            if info is not None:
                reason = "forecasting_not_authorized_or_metric_missing"
                if info["forecasting_authorized_for_target"]:
                    reason = next(iter(info["ets_precheck_reasons"]), None)
                    if as_of is not None:
                        reason = None
                        try:
                            forecast_inputs(dataset, identity.artist_id, metric, as_of)
                        except ModelFailure as error:
                            reason = error.reason
            availability[f"{metric}_forecasting"] = capability(reason)
        availability["prediction_intervals"] = capability("no_real_data_calibration")
        days = self.public_interest.get(identity.artist_id, 0)
        availability["public_interest_views"] = capability(
            None if days else "public_interest_observations_not_available"
        )
        availability["public_interest_forecasting"] = capability(
            None if days >= ETS_MINIMUM_DAYS else "insufficient_public_interest_history"
        )
        return RealProfile(
            artist=identity,
            dataset_id=dataset_id,
            revision=dataset_id,
            historical_data_available=historic,
            capabilities=availability,
            metrics=metrics,
        )

    def _local(self, query: str, dataset: RealDataset | None) -> list[RealIdentity]:
        folded = query.casefold()
        return sorted(
            (
                row
                for row in self.known(dataset).values()
                if any(
                    folded in term.casefold()
                    for term in (row.name, *row.aliases, *row.provider_ids.values())
                )
            ),
            key=lambda row: (row.name.casefold() != folded, row.name.casefold(), row.artist_id),
        )

    def search(self, query: str, limit: int, live: bool) -> RealSearch:
        dataset = self.active()
        items = {identity.artist_id: identity for identity in self._local(query, dataset)}
        status = "not_requested"
        if live:
            status, matches = self.provider.search(query, limit)
            for matched in matches:
                identity = self._match_anchor(matched, dataset)
                items.setdefault(identity.artist_id, identity)
        return RealSearch(
            query=query,
            provider_status=status,
            ambiguous=len(items) > 1,
            items=[self.profile(identity, dataset) for identity in list(items.values())[:limit]],
        )

    def page(self, query: str | None, limit: int, offset: int) -> RealArtistPage:
        dataset = self.active()
        rows = self._local(query or "", dataset)
        return RealArtistPage(
            items=[self.profile(identity, dataset) for identity in rows[offset : offset + limit]],
            total=len(rows),
            limit=limit,
            offset=offset,
        )

    def _history_rows(self, dataset: RealDataset, artist_id: str) -> pl.DataFrame | None:
        metrics = granted_metrics(dataset, artist_id, "descriptive")
        if not metrics:
            return None
        rows = dataset.history(artist_id, metrics, use="descriptive")
        return rows.filter(pl.any_horizontal(pl.col(metric).is_not_null() for metric in metrics))

    def history(
        self,
        identity: RealIdentity,
        dataset: RealDataset | None,
        as_of: date | None,
        limit: int,
        offset: int,
    ) -> RealHistory:
        profile = self.profile(identity, dataset, as_of)
        cutoff = as_of
        rows = None
        if profile.dataset_id is not None and dataset is not None:
            cutoff = as_of or dataset.manifest.provenance.expected_period.end
            rows = self._history_rows(dataset, identity.artist_id)
            if rows is not None:
                rows = rows.filter(pl.col("date") <= cutoff)
        items = (
            [
                RealObservation(
                    date=row["date"], **{metric: row.get(metric) for metric in DEFINITIONS}
                )
                for row in rows.slice(offset, limit).iter_rows(named=True)
            ]
            if rows is not None
            else []
        )
        total = rows.height if rows is not None else 0
        return RealHistory(
            artist_id=identity.artist_id,
            dataset_id=profile.dataset_id,
            as_of=cutoff,
            availability=capability(
                None if total else "no_authorized_descriptive_history_at_cutoff"
            ),
            metrics=profile.metrics,
            items=items,
            total=total,
            limit=limit,
            offset=offset,
        )

    def intelligence(
        self,
        identity: RealIdentity,
        dataset: RealDataset | None,
        as_of: date | None,
        window: AnalysisWindow,
    ) -> RealIntelligence:
        profile = self.profile(identity, dataset, as_of)
        trend = None
        cutoff = as_of
        if dataset is not None and profile.dataset_id is not None:
            cutoff = as_of or dataset.manifest.provenance.expected_period.end
            rows = self._history_rows(dataset, identity.artist_id)
            if rows is not None and "streams" in rows.columns:
                trend = summarize_trend(rows, cutoff, window)
                for key, available in (
                    ("momentum", trend.momentum_pct is not None),
                    ("acceleration", trend.acceleration_pct_of_median_per_day is not None),
                    ("consistency", trend.consistency is not None),
                    (
                        "trend_dna",
                        any(
                            item is not None
                            for item in (
                                trend.momentum_pct,
                                trend.acceleration_pct_of_median_per_day,
                                trend.consistency,
                            )
                        ),
                    ),
                    ("anomaly_detection", trend.anomaly_eligible_days > 0),
                ):
                    profile.capabilities[key] = capability(
                        None if available else "insufficient_stream_data_at_cutoff"
                    )
        return RealIntelligence(profile=profile, as_of=cutoff, window_days=window, trend=trend)

    def forecast(
        self,
        identity: RealIdentity,
        dataset: RealDataset | None,
        as_of: date | None,
        metric: RealForecastMetric,
        horizon: ForecastHorizon,
    ) -> RealForecast:
        cutoff = as_of
        model = config = fallback = dataset_id = None
        points = []
        reason = "authorized_history_not_supplied"
        if dataset is not None and identity.artist_id in self.imported:
            dataset_id = dataset.manifest.dataset_id
            cutoff = as_of or dataset.manifest.provenance.expected_period.end
            try:
                if cutoff.toordinal() + horizon > date.max.toordinal():
                    raise ModelFailure("forecast_calendar_out_of_range")
                values = forecast_inputs(dataset, identity.artist_id, metric, cutoff)
                try:
                    fit = fit_ets(values, int(horizon))
                    model, config, path = "ets", fit.configuration, fit.path
                except ModelFailure as error:
                    fallback = error.reason
                    model, path = fallback_forecast(values, int(horizon))
                points = [
                    RealForecastPoint(date=cutoff + timedelta(days=index), value=float(value))
                    for index, value in enumerate(path, start=1)
                ]
                reason = None
            except ModelFailure as error:
                reason = error.reason
        return RealForecast(
            artist_id=identity.artist_id,
            dataset_id=dataset_id,
            as_of=cutoff,
            metric=metric,
            horizon_days=horizon,
            availability=capability(reason),
            model=model,
            ets_configuration=config,
            fallback_used=bool(model and fallback),
            fallback_reason=fallback,
            points=points,
        )

    def status(self) -> RealDatasetStatus:
        dataset = self.active()
        counts = {
            metric
            for artist_id, record in self.records.items()
            for metric in (granted_metrics(dataset, artist_id, "descriptive") if dataset else ())
            if record["metrics"][metric]["observed"] > 0
        }
        forecastable = (
            [
                {
                    metric
                    for metric in FORECAST_METRICS
                    if record["forecasting"][metric]["local_forecasting_eligible"]
                }
                for record in self.records.values()
            ]
            if dataset
            else []
        )
        exposure = (
            sum(
                rows.height
                for artist_id in self.imported
                if (rows := self._history_rows(dataset, artist_id)) is not None
            )
            if dataset
            else 0
        )
        dataset_id = dataset.manifest.dataset_id if dataset else None
        return RealDatasetStatus(
            status=self.dataset_status
            if dataset is not None or self.dataset is None
            else "rejected",
            dataset_id=dataset_id,
            revision=dataset_id,
            collected_at=dataset.manifest.provenance.collected_at if dataset else None,
            period_start=dataset.manifest.provenance.expected_period.start if dataset else None,
            period_end=dataset.manifest.provenance.expected_period.end if dataset else None,
            imported_artists=len(self.imported) if dataset else 0,
            metadata_only_artists=sum(
                artist.identity_source == "wikidata" for artist in self.known(dataset).values()
            ),
            exposed_artist_days=exposure,
            history_metrics=sorted(counts),
            forecast_metrics=sorted(set().union(*forecastable)),
            forecastable_artists=sum(bool(row) for row in forecastable),
            limitations=LIMITATIONS,
        )


def summarize_trend(rows: pl.DataFrame, cutoff: date, window: AnalysisWindow) -> RealTrend:
    prepared = prepare_window(rows, cutoff, window, ())
    recent = prepared.recent("streams", window)
    momentum = period_medians(recent)
    acceleration = acceleration_parts(recent)
    stability = consistency_parts(recent)
    events, eligible = anomaly_measurements(prepared.values["streams"], cutoff, window)
    return RealTrend(
        as_of=cutoff,
        window_days=window,
        observed_stream_days=prepared.metrics["streams"].valid,
        momentum_pct=100 * (momentum[1] / momentum[0] - 1)
        if momentum is not None and momentum[0] > 0
        else None,
        acceleration_pct_of_median_per_day=100
        * (acceleration[1] - acceleration[0])
        / (1 + acceleration[2])
        if acceleration is not None
        else None,
        consistency=exp(-stability[0] / 0.1) * (1 - 0.5 * stability[1])
        if stability is not None
        else None,
        anomaly_eligible_days=eligible,
        anomalies=[
            RealAnomaly(
                date=item.date,
                observed_streams=item.observed,
                expected_streams=item.expected,
                robust_z=item.robust_z,
            )
            for item in events
        ],
        limitations=[
            "Derived indicators use shared numerical rules. Real normalization is unvalidated."
        ],
    )
