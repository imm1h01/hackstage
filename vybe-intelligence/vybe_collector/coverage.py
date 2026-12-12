from datetime import date, timedelta

from .contract import DEFINITIONS, Metric, Period, Use
from .importer import Collection

TARGET_DAYS = 180
FORECAST_METRICS: tuple[Metric, ...] = ("streams", "listeners")


def calendar(period: Period) -> list[date]:
    return [
        period.start + timedelta(days=index)
        for index in range((period.end - period.start).days + 1)
    ]


def ets_check(values: list[int | None]) -> list[str]:
    window = values[-120:]
    first = next((index for index, value in enumerate(window) if value is not None), len(window))
    window = window[first:]
    if len(window) < 28:
        return ["insufficient_history"]
    reasons = []
    if window.count(None) * 10 > len(window):
        reasons.append("too_many_missing_observations")
    if window[-1] is None:
        reasons.append("latest_observation_missing")
    if len(set(window) - {None}) < 2:
        reasons.append("constant_series")
    return reasons


def relationship_violations(daily: dict[date, dict]) -> dict[str, list[str]]:
    violations = {}
    for lower, upper in (("listeners", "streams"), ("saves", "listeners")):
        violations[f"{lower}_greater_than_{upper}"] = [
            day.isoformat()
            for day, row in sorted(daily.items())
            if row[lower] is not None and row[upper] is not None and row[lower] > row[upper]
        ]
    return violations


def report_for(collection: Collection) -> dict:
    provenance = collection.provenance
    days = calendar(provenance.expected_period)
    metric_sources = provenance.metric_sources()
    partitions = collection.metrics.partition_by("artist_id", as_dict=True)
    artists = []
    for artist in collection.artists:
        part = partitions.get((artist.artist_id,))
        daily = {row["date"]: row for row in part.iter_rows(named=True)} if part is not None else {}
        sources = metric_sources[artist.artist_id]
        violations = relationship_violations(daily)
        coverage = {}
        aligned = {}
        for metric, definition in DEFINITIONS.items():
            values = [daily.get(day, {}).get(metric) for day in days]
            aligned[metric] = values
            missing = [
                day.isoformat() for day, value in zip(days, values, strict=True) if value is None
            ]
            source_id = sources.get(metric)
            source = provenance.sources[source_id] if source_id is not None else None
            uses: tuple[Use, ...] = ("descriptive", "forecasting", "model_training")
            coverage[metric] = {
                "definition": definition,
                "unit": "count",
                "source": source_id,
                "original_provider": source.original_provider if source else None,
                "source_timezone": source.timezone if source else None,
                "aggregation": "source_reported_daily_artist_total" if source else None,
                "observed": len(days) - len(missing),
                "missing": len(missing),
                "missing_dates": missing,
                "derived": 0,
                "permitted_uses": {
                    use: bool(source and source.permission.permits(use)) for use in uses
                },
            }
        forecasts = {}
        has_violations = any(violations.values())
        has_full_context_window = len(days) >= 35 and all(
            None not in values[-35:] for values in aligned.values()
        )
        for metric in FORECAST_METRICS:
            values = aligned[metric]
            target_forecast = coverage[metric]["permitted_uses"]["forecasting"]
            ets_reasons = ets_check(values)
            design_reasons = []
            if len(values) < 28:
                design_reasons.append("origin_before_28th_day")
            if sum(value is not None for value in values[-7:]) < 4:
                design_reasons.append("seven_day_level_unavailable")
            if not has_full_context_window:
                design_reasons.append("full_35_day_context_coverage_unverified")
            if has_violations:
                design_reasons.append("cross_metric_relationship_violations")
            forecasts[metric] = {
                "ets_history_sufficient": not ets_reasons,
                "ets_precheck_reasons": ets_reasons,
                "local_forecasting_eligible": not ets_reasons and target_forecast,
                "forecasting_authorized_for_target": target_forecast,
                "xgboost_input_coverage_precheck_passed": not design_reasons,
                "xgboost_precheck_reasons": design_reasons,
                "xgboost_feature_construction_verified": False,
                "xgboost_forecasting_authorized_for_full_context": all(
                    item["permitted_uses"]["forecasting"] for item in coverage.values()
                ),
                "xgboost_model_training_authorized_for_full_context": all(
                    item["permitted_uses"]["model_training"] for item in coverage.values()
                ),
                "xgboost_serving_eligible": False,
                "xgboost_serving_blocker": "real_data_model_and_feature_pipeline_unverified",
            }
        available = [metric for metric, item in coverage.items() if item["observed"]]
        missing_metrics = [metric for metric in DEFINITIONS if metric not in available]
        artists.append(
            {
                "artist_id": artist.artist_id,
                "observed_days": len(daily),
                "first_observed_date": min(daily).isoformat() if daily else None,
                "last_observed_date": max(daily).isoformat() if daily else None,
                "target_observed_days": TARGET_DAYS,
                "observed_day_target_met": len(daily) >= TARGET_DAYS,
                "missing_dates": [day.isoformat() for day in days if day not in daily],
                "available_metrics": available,
                "missing_metrics": missing_metrics,
                "missing_metadata": [
                    field for field in ("genre", "country") if getattr(artist, field) is None
                ],
                "metrics": coverage,
                "cross_metric_relationship_violations": violations,
                "forecasting": forecasts,
            }
        )
    return {
        "expected_days_per_artist": len(days),
        "observation_count": collection.metrics.height,
        "missing_artist_dates": sum(len(artist["missing_dates"]) for artist in artists),
        "metrics": {
            metric: {
                field: sum(artist["metrics"][metric][field] for artist in artists)
                for field in ("observed", "missing", "derived")
            }
            for metric in DEFINITIONS
        },
        "compatibility": {
            "parquet_columns_and_types": "match",
            "synthetic_loader": "incompatible",
            "public_openapi_artist_and_history": "incompatible",
            "real_ingestion_adapter": "vybe_collector.export.load_real_dataset",
            "semantic_validation": "operator_declared_definitions_and_reported_relationship_checks",
        },
        "artists": artists,
    }
