"""Use the collector's verified snapshot and permission model at the serving boundary."""

import logging
from datetime import date
from pathlib import Path

import polars as pl

from app.schemas.real import RealMetricAccess
from vybe_collector.contract import DEFINITIONS, Metric, Use
from vybe_collector.export import RealDataset, load_real_dataset

logger = logging.getLogger(__name__)


def load_for_handoff(path: Path | None) -> tuple[RealDataset | None, str]:
    if path is None:
        return None, "not_configured"
    try:
        dataset = load_real_dataset(path)
        dataset.require_handoff_permission()
    except (OSError, ValueError, KeyError, pl.exceptions.PolarsError) as error:
        # Validation errors can include local paths or permission references.
        logger.warning("Real artist dataset rejected (%s)", type(error).__name__)
        return None, "rejected"
    return dataset, "available"


def granted_metrics(dataset: RealDataset, artist_id: str, use: Use) -> tuple[Metric, ...]:
    sources = dataset.manifest.provenance.sources
    mapping = dataset.manifest.provenance.metric_sources()[artist_id]
    return tuple(
        metric
        for metric in DEFINITIONS
        if metric in mapping
        and sources[mapping[metric]].permission.handoff
        and sources[mapping[metric]].permission.permits(use)
    )


def metric_access(
    dataset: RealDataset,
    artist_id: str,
    record: dict,
    as_of: date | None = None,
) -> dict[Metric, RealMetricAccess]:
    provenance = dataset.manifest.provenance
    mapping = provenance.metric_sources()[artist_id]
    authorized = granted_metrics(dataset, artist_id, "descriptive")
    prefix = (
        dataset.history(artist_id, authorized, use="descriptive").filter(pl.col("date") <= as_of)
        if as_of is not None and authorized
        else None
    )
    items = {}
    for metric, definition in DEFINITIONS.items():
        source_id = mapping.get(metric)
        source = provenance.sources[source_id] if source_id is not None else None
        permission = source.permission if source else None
        descriptive = bool(permission and permission.handoff and permission.descriptive)
        counts = record["metrics"][metric]
        observed = counts["observed"] if descriptive else None
        missing = counts["missing"] if descriptive else None
        if descriptive and prefix is not None and as_of is not None:
            end = min(as_of, provenance.expected_period.end)
            days = max(0, (end - provenance.expected_period.start).days + 1)
            observed = len(prefix[metric]) - prefix[metric].null_count()
            missing = days - observed
        items[metric] = RealMetricAccess(
            source_id=source_id,
            provider=source.original_provider if source else None,
            timezone=source.timezone if source else None,
            channel=source.channel if source else None,
            scope=source.scope if source else None,
            retain_until=permission.retain_until if permission else None,
            handoff=bool(permission and permission.handoff),
            descriptive=descriptive,
            forecasting=bool(permission and permission.handoff and permission.forecasting),
            model_training=bool(permission and permission.handoff and permission.model_training),
            definition=definition,
            observed_days=observed,
            missing_days=missing,
        )
    return items
