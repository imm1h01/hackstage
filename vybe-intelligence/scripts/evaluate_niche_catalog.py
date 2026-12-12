"""Materialize eligible niche public-interest analytics and evaluate fixed local forecasts."""

import hashlib
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from time import monotonic

import polars as pl

from app.data.musicbrainz import USER_AGENT
from app.data.niche_catalog import NicheCatalog
from app.data.pageviews import LICENSE, METRIC, SCHEMA, LivePageviews, PageviewSnapshot
from app.data.wikidata import WikidataSearch
from app.intelligence.forecasting.baselines import moving_average_path, robust_trend_path
from app.intelligence.public_interest import PublicInterestService
from app.schemas.features import AnalysisWindow
from app.schemas.forecasting import ForecastHorizon
from app.schemas.niche import NicheArtist, ObservedGrowth
from app.schemas.public_interest import PublicInterestIntelligence
from scripts.benchmark_public_interest import MODELS, evaluate_cell
from scripts.build_niche_artist_catalog import json_output, log_failure

NICHE_MODELS = {**MODELS, "moving_average": moving_average_path, "robust_trend": robust_trend_path}


def collect_history(store: NicheCatalog, deadline: float, limit: int) -> None:
    with store.connect() as db:
        without_history = {
            name.removeprefix("no-history:")
            for (name,) in db.execute("SELECT name FROM checkpoint WHERE name LIKE 'no-history:%'")
        }
    entries = [
        row
        for row in store.records()
        if not row.observed_days
        and row.artist.artist_id not in without_history
        and (row.artist.wikipedia_title or row.artist.provider_ids.get("wikidata"))
    ][:limit]
    wiki, live = WikidataSearch(USER_AGENT), LivePageviews(USER_AGENT, days=180)
    service = PublicInterestService(None, live)
    for start in range(0, len(entries), 30):
        if monotonic() >= deadline:
            break
        batch = entries[start : start + 30]
        qids = [
            row.artist.provider_ids["wikidata"] for row in batch if not row.artist.wikipedia_title
        ]
        status, entities = wiki.details(qids) if qids else ("available", {})
        if status != "available":
            log_failure(store, f"wikidata_{status}")
        for row in batch:
            if monotonic() >= deadline:
                break
            qid = row.artist.provider_ids.get("wikidata")
            entity = entities.get(qid) or {}
            title = row.artist.wikipedia_title or entity.get("sitelinks", {}).get("enwiki", {}).get(
                "title"
            )
            if not title:
                if status == "available":
                    with store.connect(write=True) as db:
                        db.execute(
                            "INSERT OR IGNORE INTO checkpoint VALUES (?,?)",
                            (
                                f"no-history:{row.artist.artist_id}",
                                "no_verified_english_sitelink",
                            ),
                        )
                continue
            row.artist.wikipedia_title = title
            provenance, days, reason = live.fetch(title)
            if reason:
                log_failure(store, reason)
                store.save(row)
                continue
            observations = days.select("date", METRIC).rows()
            row.observed_days = len(observations)
            indicators = service.intelligence(row.artist, None, AnalysisWindow.DAYS_30)
            row.analytics = [
                "historical_activity",
                *(
                    name
                    for name, result in indicators.capabilities.items()
                    if result.status == "available"
                ),
            ]
            row.forecast_horizons = [
                int(horizon)
                for horizon in ForecastHorizon
                if service.forecast(row.artist, None, horizon).points
            ]
            if row.forecast_horizons:
                row.analytics.append("forecasting")
            growth = observed_growth(indicators, provenance.period_end, dict(observations))
            if growth:
                row.observed_growth = growth
                row.analytics.append("observed_growth")
            store.save(row, history=(provenance, observations))


def observed_growth(
    indicators: PublicInterestIntelligence,
    end: date,
    values: dict[date, int],
) -> ObservedGrowth | None:
    days = [values.get(end - timedelta(days=offset)) for offset in range(27, -1, -1)]
    if any(value is None for value in days) or any(
        value is None
        for value in (
            indicators.momentum_pct,
            indicators.acceleration_pct_of_median_per_day,
            indicators.consistency,
        )
    ):
        return None
    previous, recent = median(days[:14]), median(days[14:])
    if previous < 20 or recent <= previous:
        return None
    return ObservedGrowth(
        previous_median_daily_views=previous,
        recent_median_daily_views=recent,
        gain_daily_views=recent - previous,
        momentum_pct=indicators.momentum_pct,
        acceleration_pct_of_median_per_day=indicators.acceleration_pct_of_median_per_day,
        consistency=indicators.consistency,
        anomalies=len(indicators.anomalies),
        as_of=end,
    )


def build_snapshot(store: NicheCatalog, records: list[NicheArtist]) -> PageviewSnapshot | None:
    observations, articles, revisions = [], {}, []
    starts, ends = [], []
    for row in records:
        if row.observed_days and (history := store.history(row.artist.artist_id)):
            provenance, days = history
            identifier = row.artist.artist_id
            articles[identifier] = {"title": provenance.article_title, "status": "observed"}
            revisions.append(provenance.revision)
            starts.append(provenance.period_start)
            ends.append(provenance.period_end)
            observations.extend((identifier, day, value) for day, value in days)
    if not observations:
        return None
    revision = hashlib.sha256("|".join(revisions).encode()).hexdigest()
    return PageviewSnapshot(
        {"source": "Wikimedia Analytics", "license": LICENSE},
        pl.DataFrame(observations, schema=SCHEMA, orient="row"),
        revision,
        min(starts),
        min(ends),
        articles,
    )


def analyze(
    store: NicheCatalog,
    deadline: float,
    limit: int,
    output: Path,
    evaluation_limit: int,
) -> str:
    # Reserve part of the run for retrospective work when a batch still has history to fetch.
    history_deadline = monotonic() + 0.6 * (deadline - monotonic())
    collect_history(store, history_deadline, limit)
    records = store.records()
    service = PublicInterestService(None, niche=store)
    for row in records:
        if row.observed_days and "persistence" not in row.analytics and monotonic() < deadline:
            indicators = service.intelligence(row.artist, None, AnalysisWindow.DAYS_30)
            for name in ("persistence", "volatility"):
                if (
                    indicators.capabilities[name].status == "available"
                    and name not in row.analytics
                ):
                    row.analytics.append(name)
            store.save(row)
    sample = [row for row in records if row.observed_days and row.forecast_horizons]
    if evaluation_limit and len(sample) > evaluation_limit:
        tiers = ("ultra_niche", "micro_niche", "emerging", "visibility_unverified")
        groups = [[row for row in sample if row.visibility.tier == tier] for tier in tiers]
        sample = [
            group[index]
            for index in range(max(map(len, groups)))
            for group in groups
            if index < len(group)
        ][:evaluation_limit]
    snapshot = build_snapshot(store, sample)
    results = {
        "metric": METRIC,
        "methodology": (
            "Fixed rolling-origin comparison on matched complete targets. No fitted interval."
        ),
        "artists_checked": len(records),
        "artists_with_history": sum(bool(r.observed_days) for r in records),
        "artists_with_latest_forecast": sum(bool(r.forecast_horizons) for r in records),
        "evaluation_sample_size": len(sample),
        "cohorts": {},
        "retrospectively_evaluated_artists": 0,
    }
    evaluated = set()
    if snapshot:
        results["revision"] = snapshot.revision
        for cohort in ("all", "ultra_niche", "micro_niche", "emerging", "visibility_unverified"):
            group = [
                {"artist_id": row.artist.artist_id, "artist_name": row.artist.name}
                for row in sample
                if cohort in {"all", row.visibility.tier}
            ]
            cells = {}
            for horizon in ForecastHorizon:
                if monotonic() >= deadline:
                    break
                cell = evaluate_cell(group, snapshot, int(horizon), models=NICHE_MODELS)
                eligible = cell["forecasting_eligible_artists"]
                cell["forecast_success_rate"] = (
                    cell["artists_with_completed_forecasts"] / eligible if eligible else None
                )
                cells[str(int(horizon))] = cell
                evaluated.update(item["artist_id"] for item in cell["artists"])
            results["cohorts"][cohort] = cells
    results["retrospectively_evaluated_artists"] = len(evaluated)
    json_output(output, results)
    return "deadline" if monotonic() >= deadline else "batch_complete"
