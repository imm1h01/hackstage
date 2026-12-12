"""Isolated analysis of authorized artist histories with local statistical models."""

import json
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from math import exp
from pathlib import Path
from threading import BoundedSemaphore
from uuid import UUID

import numpy as np
import polars as pl

from app.data.artist_identity_cache import ArtistIdentityCache
from app.data.musicbrainz import PAGE_SIZE, MusicBrainz, mbid
from app.data.niche_catalog import NicheCatalog
from app.data.real_dataset import granted_metrics, load_for_handoff, metric_access
from app.data.wikidata import (
    MUSIC_DESCRIPTION,
    NON_ARTIST_DESCRIPTION,
    QID,
    WikidataSearch,
    wikidata_artist_id,
)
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
MUSICBRAINZ_CONTINUATION = 10_000


class IdentityUnavailable(Exception):
    """A provider failure prevented resolution of a stable discovery ID."""


def fold(value: str) -> str:
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(character)
    )


def wikidata_metadata(identity: RealIdentity, entity: dict) -> RealIdentity:
    identifiers = identity.provider_ids.copy()
    musicbrainz = {
        identifier
        for claim in entity.get("claims", {}).get("P434", [])
        if claim.get("rank") != "deprecated"
        and (identifier := mbid(claim.get("mainsnak", {}).get("datavalue", {}).get("value")))
    }
    if len(musicbrainz) == 1 and "musicbrainz" not in identifiers:
        identifiers["musicbrainz"] = musicbrainz.pop()
    title = entity.get("sitelinks", {}).get("enwiki", {}).get("title")
    return identity.model_copy(
        update={
            "provider_ids": identifiers,
            "wikipedia_title": title or identity.wikipedia_title,
        }
    )


def merge_identity(primary: RealIdentity, other: RealIdentity) -> RealIdentity:
    return primary.model_copy(
        update={
            "provider_ids": {**other.provider_ids, **primary.provider_ids},
            "aliases": list(dict.fromkeys([*primary.aliases, *other.aliases])),
            "artist_type": primary.artist_type or other.artist_type,
            "country": primary.country or other.country,
            "disambiguation": primary.disambiguation or other.disambiguation,
            "wikipedia_title": primary.wikipedia_title or other.wikipedia_title,
            "match_status": (
                "verified_identity"
                if "verified_identity" in {primary.match_status, other.match_status}
                else "candidate"
            ),
        }
    )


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
        musicbrainz: MusicBrainz | None = None,
        identity_cache: ArtistIdentityCache | None = None,
        niche: NicheCatalog | None = None,
    ) -> None:
        # Observed pageview days per artist. A separate metric that never counts as history.
        self.public_interest = public_interest or {}
        self.dataset, self.dataset_status = load_for_handoff(path)
        self.provider = search
        self.musicbrainz = musicbrainz
        self.identity_cache = identity_cache
        self.niche = niche
        self.search_slots = BoundedSemaphore(4)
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

    def find(
        self, artist_id: str, dataset: RealDataset | None, *, linked_metadata: bool = True
    ) -> RealIdentity | None:
        known = self.known(dataset)
        if artist_id in known:
            return known[artist_id]
        if self.niche and (record := self.niche.find(artist_id)):
            return record.artist
        identity = self.provider.find(artist_id)
        cached = self.identity_cache.find(artist_id) if self.identity_cache else None
        if self.musicbrainz and artist_id.startswith("vybe-real-mb-"):
            identifier = str(UUID(artist_id.removeprefix("vybe-real-mb-")))
            status, identity = self.musicbrainz.lookup(identifier)
            if status != "available":
                identity = cached or identity
                if not identity:
                    raise IdentityUnavailable
        qid = (
            artist_id.removeprefix("vybe-real-wd-")
            if artist_id.startswith("vybe-real-wd-")
            else (identity.provider_ids.get("wikidata") if identity else None)
        )
        if qid and (linked_metadata or identity is None):
            fallback = cached or self.provider.find(wikidata_artist_id(qid))
            status, entities = self.provider.details([qid])
            if entity := entities.get(qid):
                if identity is None:
                    labels = entity.get("labels", {})
                    descriptions = entity.get("descriptions", {})
                    name = (labels.get("en") or labels.get("ro") or {}).get("value")
                    description = (descriptions.get("en") or descriptions.get("ro") or {}).get(
                        "value", ""
                    )
                    identity = fallback
                    if (
                        not identity
                        and name
                        and (
                            (
                                MUSIC_DESCRIPTION.search(description)
                                and not NON_ARTIST_DESCRIPTION.search(description)
                            )
                            or entity.get("claims", {}).get("P434")
                        )
                    ):
                        identity = RealIdentity(
                            artist_id=artist_id,
                            name=name,
                            disambiguation=description or None,
                            aliases=[],
                            genre=None,
                            country=None,
                            provider_ids={"wikidata": qid},
                            identity_source="wikidata",
                            match_status="candidate",
                        )
                if identity:
                    identity = wikidata_metadata(identity, entity)
            elif status != "available":
                identity = identity or fallback
                if not identity:
                    raise IdentityUnavailable
        if identity:
            if artist_id.startswith("vybe-real-wd-"):
                identity = identity.model_copy(update={"artist_id": artist_id})
                identifier = mbid(identity.provider_ids.get("musicbrainz"))
                if linked_metadata and identifier and self.musicbrainz:
                    _, details = self.musicbrainz.lookup(identifier)
                    if details and details.provider_ids["musicbrainz"] == identifier:
                        identity = merge_identity(identity, details)
            if (
                identity.artist_id.startswith(("vybe-real-mb-", "vybe-real-wd-"))
                and self.identity_cache
            ):
                self.identity_cache.save([identity], replace=True)
            return self._match_anchor(identity, dataset)
        return None

    def _match_anchor(self, identity: RealIdentity, dataset: RealDataset | None) -> RealIdentity:
        qid = identity.provider_ids.get("wikidata")
        if dataset and qid in self.wikidata_anchors:
            return merge_identity(self.imported[self.wikidata_anchors[qid]], identity)
        if qid and (anchor := self.roster.get(wikidata_artist_id(qid))):
            return merge_identity(anchor, identity)
        if dataset and (identifier := identity.provider_ids.get("musicbrainz")):
            for anchor in self.imported.values():
                if mbid(anchor.provider_ids.get("musicbrainz")) == identifier:
                    return merge_identity(anchor, identity)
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
        if not days and (qid := identity.provider_ids.get("wikidata")):
            days = self.public_interest.get(wikidata_artist_id(qid), 0)
        availability["public_interest_views"] = capability(
            None if days else "public_interest_observations_not_available"
        )
        availability["public_interest_forecasting"] = capability(
            None if days >= ETS_MINIMUM_DAYS else "insufficient_public_interest_history"
        )
        availability["listenbrainz"] = capability(
            "checked_on_artist_selection"
            if mbid(identity.provider_ids.get("musicbrainz"))
            else "verified_musicbrainz_id_unavailable"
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
        folded = fold(query)
        return sorted(
            (
                row
                for row in self.known(dataset).values()
                if any(
                    folded in fold(term)
                    for term in (row.name, *row.aliases, *row.provider_ids.values())
                )
            ),
            key=lambda row: (fold(row.name) != folded, fold(row.name), row.artist_id),
        )

    def search(self, query: str, limit: int, live: bool, offset: int = 0) -> RealSearch:
        dataset = self.active()
        continuing = offset >= MUSICBRAINZ_CONTINUATION
        musicbrainz_offset = offset - MUSICBRAINZ_CONTINUATION if continuing else 0
        statuses = {
            "local": "available",
            "musicbrainz": "not_requested",
            "wikidata": "not_requested",
        }
        local = self._local(query, dataset) if not continuing else []
        wikidata, musicbrainz, total = [], [], 0
        if live and self.search_slots.acquire(blocking=False):
            try:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    wd = pool.submit(self.provider.search, query, 20) if not continuing else None
                    mb = (
                        pool.submit(
                            self.musicbrainz.search,
                            query,
                            musicbrainz_offset,
                            limit if continuing else PAGE_SIZE,
                        )
                        if self.musicbrainz
                        else None
                    )
                    if wd:
                        statuses["wikidata"], wikidata = wd.result()
                    if mb:
                        statuses["musicbrainz"], musicbrainz, total = mb.result()
                related = [row.provider_ids["wikidata"] for row in wikidata] if musicbrainz else []
                if related:
                    _, entities = self.provider.details(related)
                    wikidata = [
                        wikidata_metadata(row, entity)
                        if (entity := entities.get(row.provider_ids["wikidata"]))
                        else row
                        for row in wikidata
                    ]
            finally:
                self.search_slots.release()
        elif live:
            statuses.update(musicbrainz="busy", wikidata="busy")
        items = {}
        keys = {}
        for matched, relevance in [
            *((row, 0) for row in local),
            *(
                (
                    row.model_copy(
                        update={"artist_id": f"vybe-real-wd-{row.provider_ids['wikidata']}"}
                    ),
                    0,
                )
                for row in wikidata
            ),
            *musicbrainz,
        ]:
            identity = self._match_anchor(matched, dataset)
            # A matching name is never a deduplication key.
            identifiers = {
                (provider, identifier)
                for provider, identifier in identity.provider_ids.items()
                if provider in {"wikidata", "musicbrainz"}
            }
            hits = {keys[key] for key in identifiers if key in keys} | (
                {identity.artist_id} & items.keys()
            )
            canonical = next(iter(hits)) if len(hits) == 1 else identity.artist_id
            if canonical in items:
                existing, previous = items[canonical]
                identity = merge_identity(existing, identity)
                relevance = max(previous, relevance)
            items[canonical] = (identity, relevance)
            for key in identifiers:
                keys.setdefault(key, canonical)
        folded = fold(query)

        def rank(item: tuple[RealIdentity, int]) -> tuple:
            row, relevance = item
            name, aliases = fold(row.name), [fold(alias) for alias in row.aliases]
            if name == folded:
                match = 0
            elif folded in aliases:
                match = 1
            elif any(folded in term for term in (name, *aliases)):
                match = 2
            else:
                match = 3
            return match, -relevance, row.match_status != "verified_identity", name, row.artist_id

        ranked = sorted(items.values(), key=rank)
        start = 0 if continuing else offset
        next_offset = None
        if start + limit < len(ranked):
            next_offset = start + limit
        elif total > (musicbrainz_offset + (limit if continuing else PAGE_SIZE)):
            next_offset = (
                MUSICBRAINZ_CONTINUATION + musicbrainz_offset + (limit if continuing else PAGE_SIZE)
            )
        elif continuing and statuses["musicbrainz"] != "available":
            next_offset = offset
        visible = [identity for identity, _ in ranked[start : start + limit]]
        if self.identity_cache:
            self.identity_cache.save(
                [
                    identity
                    for identity in visible
                    if identity.artist_id.startswith(("vybe-real-mb-", "vybe-real-wd-"))
                ]
            )
        return RealSearch(
            query=query,
            provider_status=statuses["wikidata"],
            providers=statuses,
            next_offset=next_offset,
            ambiguous=len(items) > 1,
            items=[self.profile(identity, dataset) for identity in visible],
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
