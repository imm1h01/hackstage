from collections import Counter
from datetime import date, timedelta

import numpy as np
import polars as pl

from app.intelligence.forecasting.baselines import ModelFailure, Values
from app.intelligence.forecasting.config import (
    A_PRIORI_DEFAULT,
    BREAKOUT_EVENT_GROWTH,
    CALIBRATION_VERSION,
    CONTEXT_WINDOW,
    FALLBACK_CHAIN,
    FEATURE_SCHEMA_VERSION,
    FLAT_BAND,
    FORECASTING_VERSION,
    GROWTH_BLOCK_DAYS,
    HORIZONS,
    INTERVAL_LEVELS,
    METRICS,
    MINIMUM_ACTIVITY,
    MODELS,
    RANKING_VERSION,
    SELECTION_RULE_VERSION,
    SELECTION_TOLERANCE,
    ForecastMetric,
    ModelId,
)
from app.intelligence.forecasting.evaluation import direction, growth_change, mase_scale
from app.intelligence.forecasting.features import (
    CONTEXT_FEATURES,
    SERIES_FEATURES,
    STEP_FEATURES,
    series_features,
)
from app.intelligence.forecasting.intervals import SCALE_FEATURE, SCALE_FLOOR, residual_scale
from app.intelligence.forecasting.reliability import (
    CONSERVATIVE_RANKING_EVALUATION_LEVEL,
    OUTPUT_SEMANTICS,
    POINT_FORECAST_SEMANTICS,
    PREDICTIVE_ORDERINGS,
    RECOMMENDED_DISPLAY_INTERVAL_LEVEL,
    RELIABILITY_VERSION,
    SUGGESTED_DISCOVERY_HORIZON,
    WARNING_RULES,
    best_reference,
    horizon_role,
    relative_width,
    reliability_warnings,
    validation_limitations,
)
from app.intelligence.forecasting.service import (
    RECENT_WINDOW,
    Computation,
    ForecastService,
    additive,
    bounds,
    forecast_dates,
)
from app.intelligence.forecasting.store import aligned_values
from app.schemas.artists import Artist
from app.schemas.forecasting import (
    ArtifactRecord,
    ArtistForecast,
    ArtistForecastEvaluation,
    AttemptedModel,
    CandidateScore,
    EvaluationMetrics,
    EvaluationPoint,
    EvidenceTimingRecord,
    ForecastAccuracyEvidence,
    ForecastDataQuality,
    ForecastingDefinitions,
    ForecastingModels,
    ForecastingSummary,
    ForecastLeaderboard,
    ForecastPoint,
    ForecastReliability,
    ForecastSummary,
    GrowthDistribution,
    HistoricalBaseline,
    IntervalCalibrationEvidence,
    LeaderboardEntry,
    MetricDescription,
    ModelDescription,
    ModelSelection,
    OriginEvaluation,
    PredictionIntervals,
    PredictiveRanking,
    PredictiveRankingEntry,
    RankingEvidence,
    RankingOrder,
    RankingReliability,
    ServingSnapshotRecord,
    SplitDefinition,
)

GROWTH_DEFINITION = (
    "100 * (A / B - 1), where A is the mean predicted value over the last 7 forecast days and B "
    "is the mean observed value over the 7 calendar days ending at as_of. Unavailable when B is "
    "missing or below 1."
)
SNAPSHOT_SEMANTICS = (
    "Candidate paths for every artist at the dataset end, computed offline by the runtime service "
    "itself and bound to the selection, calibration and pooled model checksums. Requests at that "
    "cutoff replay them; any other cutoff, or any mismatch, is computed live."
)
INTERVAL_INTERPRETATION = (
    "Experimental prediction intervals for individual future daily values, not confidence "
    "intervals for a mean. Bounds are point * exp(+/- q * s) on the log1p scale, where q is a "
    "split-conformal quantile of development residuals divided by each series' trailing "
    "28-day log-change volatility s. Nominal coverage is not guaranteed for dependent, shifting "
    "series. Compare nominal levels with the reported holdout empirical coverage."
)
FORECAST_INTERPRETATION = (
    "Experimental forecast from synthetic historical data. Values are model predictions, not "
    "observations, and carry no real-world accuracy claim."
)
SELECTION_RULE = (
    "Per metric and horizon, choose the candidate with the lowest development macro MASE among "
    f"models with at least 95% development coverage. Prefer the simplest model within "
    f"{SELECTION_TOLERANCE:.0%} of that score. Break ties by complexity and then identifier. "
    "Use only development origins whose targets end on or before the selection cutoff."
)
LEAKAGE_CONTROLS = [
    "Features at origin T read observations dated on or before T through trailing windows only.",
    "Pooled models used at T were trained only on rows whose targets are dated on or before the "
    "model training cutoff, and that cutoff is on or before T.",
    "Model selection, XGBoost configuration and interval calibration use development targets "
    "dated on or before the selection cutoff. As-of dates before that cutoff use an a priori "
    "default and no intervals.",
    "Lifecycle features come from the causal forward pass, never from retrospective regimes.",
    "Private behavior labels are never read by training features or by the service.",
    "Forecast caches are keyed by dataset, versions, artifact identity, artist, metric and as_of.",
]
LIMITATIONS = [
    "All data is synthetic. Results do not describe real artists or markets.",
    "The 30-day holdout has one origin, so its metrics have high sampling variance.",
    "Tasks 03 and 04 analysed the same dataset. The holdout is untouched by Task 05 decisions "
    "but not by earlier project work.",
    "Point forecasts approximate conditional medians. Totals are sums of daily point forecasts, "
    "not unbiased expected totals.",
    "Daily listener counts are not additive across days, so listener totals are not reported.",
    "Predictive ranking values are growth estimates, not probabilities of success.",
]


def metric_descriptions() -> list[MetricDescription]:
    return [
        MetricDescription(
            metric=spec.metric,
            unit=spec.unit,
            semantics=spec.semantics,
            additive_total=additive(spec.metric),
        )
        for spec in METRICS.values()
    ]


def model_descriptions(service: ForecastService) -> list[ModelDescription]:
    selected: dict[str, list[str]] = {}
    for metric, horizons in service.bundle.selection.items():
        for horizon, item in horizons.items():
            selected.setdefault(item["selected_model"], []).append(f"{metric}:{horizon}")
    return [
        ModelDescription(
            model_id=spec.model_id,
            family=spec.family,
            version=spec.version,
            complexity_rank=spec.complexity,
            description=spec.description,
            requires_artifact=spec.model_id
            in {"ridge_global", "xgboost_global", "ensemble_ets_xgboost"},
            selected_for=sorted(selected.get(spec.model_id, [])),
        )
        for spec in MODELS.values()
    ]


def optional(value: float | None) -> float | None:
    return None if value is None or not np.isfinite(value) else float(value)


BREAKOUT_EVENT_DEFINITION = (
    f"Realised end-block growth >= {BREAKOUT_EVENT_GROWTH:.0%} with a 7-day baseline >= "
    f"{MINIMUM_ACTIVITY:.0f} per day, fixed before evaluation"
)
COVERAGE_SEMANTICS = (
    "Catalog-level share of final-holdout daily actuals inside the band. Marginal per day: it is "
    "neither a per-artist confidence nor simultaneous coverage of a whole trajectory. High "
    "coverage with a wide band is not necessarily useful."
)
RELIABILITY_INTERPRETATION = (
    "Separate evidence components, not a confidence score. Complete input data does not imply "
    "accuracy. Holdout evidence is shown only when it was available at as_of."
)


def evidence_timing(service: ForecastService, cutoff: date) -> tuple[EvidenceTimingRecord, bool]:
    report = service.bundle.report
    if report is None:
        record = EvidenceTimingRecord(
            timing="not_available",
            evaluation_target_end=None,
            explanation="No frozen final-holdout evaluation report is loaded.",
        )
        return record, False
    end = date.fromisoformat(report["split"]["holdout_last_target"])
    visible = service.bundle.holdout_visible(cutoff)
    return (
        EvidenceTimingRecord(
            timing="available_at_as_of" if visible else "postdates_as_of",
            evaluation_target_end=end,
            explanation="Final-holdout targets end on or before as_of, so this retrospective "
            "evidence existed at as_of."
            if visible
            else "Final-holdout targets end after as_of. The evidence is withheld because it was "
            "not available when this forecast would have been issued.",
        ),
        visible,
    )


def accuracy_evidence(
    service: ForecastService,
    metric: ForecastMetric,
    horizon: int,
    model: ModelId | None,
    visible: bool,
) -> ForecastAccuracyEvidence:
    scores = service.bundle.holdout_scores(metric, horizon)
    reason = None
    if scores is None:
        reason = "evaluation_report_unavailable"
    elif not visible:
        reason = "holdout_evaluation_postdates_as_of"
    elif model is None:
        reason = "forecast_unavailable"
    elif model not in scores["models"]:
        reason = "no_holdout_record_for_model"
    empty = dict.fromkeys(
        (
            "evaluation_origin_count",
            "evaluation_forecast_count",
            "wape",
            "macro_wape",
            "mase",
            "median_mase",
            "naive_mase",
            "relative_mase_reduction_vs_naive",
            "directional_accuracy",
            "always_flat_directional_accuracy",
        )
    )
    if reason is not None or scores is None or model is None:
        return ForecastAccuracyEvidence(
            available=False, unavailable_reason=reason, model_id=model, **empty
        )
    item = scores["models"][model]
    naive = scores["models"].get("naive", {}).get("mase")
    mase = item.get("mase")
    reduction = None if not naive or mase is None else 1 - mase / naive
    return ForecastAccuracyEvidence(
        available=True,
        unavailable_reason=None,
        model_id=model,
        evaluation_origin_count=len(scores["origins"]),
        evaluation_forecast_count=item.get("series"),
        wape=optional(item.get("wape")),
        macro_wape=optional(item.get("macro_wape")),
        mase=optional(mase),
        median_mase=optional(item.get("median_mase")),
        naive_mase=optional(naive),
        relative_mase_reduction_vs_naive=optional(reduction),
        directional_accuracy=optional(item.get("directional_accuracy")),
        always_flat_directional_accuracy=optional(item.get("always_flat_directional_accuracy")),
    )


def interval_evidence(
    service: ForecastService,
    metric: ForecastMetric,
    horizon: int,
    model: ModelId | None,
    level: int,
    visible: bool,
    forecast_width: float | None,
) -> IntervalCalibrationEvidence:
    report = service.bundle.report
    entry = None
    reason = None
    if report is None:
        reason = "evaluation_report_unavailable"
    elif not visible:
        reason = "holdout_evaluation_postdates_as_of"
    elif model is None:
        reason = "forecast_unavailable"
    else:
        entry = report["holdout_intervals"].get(metric, {}).get(str(horizon), {}).get(model)
        entry = None if entry is None else entry.get(str(level))
        if entry is None or not entry.get("available"):
            reason, entry = "no_holdout_interval_record", None
    return IntervalCalibrationEvidence(
        available=entry is not None,
        unavailable_reason=reason,
        nominal_interval_level=level,
        empirical_interval_coverage=None if entry is None else entry["daily_empirical_coverage"],
        end_block_empirical_coverage=None
        if entry is None
        else entry.get("end_block_empirical_coverage"),
        evaluated_daily_points=None if entry is None else entry.get("daily_points"),
        interval_relative_width=None if entry is None else entry.get("mean_relative_width"),
        forecast_interval_relative_width=forecast_width,
        coverage_semantics=COVERAGE_SEMANTICS,
    )


def ranking_evidence(
    service: ForecastService,
    metric: ForecastMetric,
    horizon: int,
    order_by: RankingOrder,
    visible: bool,
    level: int,
) -> RankingEvidence:
    ordering = PREDICTIVE_ORDERINGS[order_by]
    report = service.bundle.report
    item = None
    reason = None
    if report is None:
        reason = "evaluation_report_unavailable"
    elif not visible:
        reason = "holdout_evaluation_postdates_as_of"
    elif order_by == "conservative_growth" and level != CONSERVATIVE_RANKING_EVALUATION_LEVEL:
        reason = "no_holdout_ranking_record_for_interval_level"
    else:
        item = report.get("predictive_ranking", {}).get(metric, {}).get(str(horizon))
        if item is None or ordering not in item["mean_over_origins"]:
            reason, item = "no_holdout_ranking_record", None
    if item is None:
        return RankingEvidence(
            available=False,
            unavailable_reason=reason,
            ordering=ordering,
            evaluation_origin_count=None,
            breakout_event_definition=BREAKOUT_EVENT_DEFINITION,
            precision_at_10=None,
            recall_at_10=None,
            spearman=None,
            best_reference_ordering=None,
            best_reference_precision_at_10=None,
        )
    means = item["mean_over_origins"]
    reference = best_reference(means)
    return RankingEvidence(
        available=True,
        unavailable_reason=None,
        ordering=ordering,
        evaluation_origin_count=len(item["origins"]),
        breakout_event_definition=BREAKOUT_EVENT_DEFINITION,
        precision_at_10=optional(means[ordering].get("precision_at_10")),
        recall_at_10=optional(means[ordering].get("recall_at_10")),
        spearman=optional(means[ordering].get("spearman")),
        best_reference_ordering=None if reference is None else reference[0],
        best_reference_precision_at_10=None if reference is None else reference[1],
    )


def forecast_reliability(
    service: ForecastService,
    metric: ForecastMetric,
    horizon: int,
    model: ModelId | None,
    level: int,
    cutoff: date,
    input_status: str,
    forecast_width: float | None,
) -> ForecastReliability:
    timing, visible = evidence_timing(service, cutoff)
    accuracy = accuracy_evidence(service, metric, horizon, model, visible)
    intervals = interval_evidence(service, metric, horizon, model, level, visible, forecast_width)
    ranking = ranking_evidence(service, metric, horizon, "expected_growth", visible, level)
    return ForecastReliability(
        reliability_version=RELIABILITY_VERSION,
        input_data_status=input_status,
        evidence_timing=timing,
        historical_accuracy=accuracy,
        interval_calibration=intervals,
        historical_ranking=ranking,
        horizon_role=horizon_role(horizon),
        suggested_discovery_horizon_days=SUGGESTED_DISCOVERY_HORIZON,
        point_forecast_semantics=POINT_FORECAST_SEMANTICS,
        validation_limitations=validation_limitations(
            horizon,
            accuracy.evaluation_origin_count,
            accuracy.evaluation_forecast_count,
        ),
        reliability_warnings=reliability_warnings(
            horizon=horizon,
            report_exists=service.bundle.report is not None,
            evidence_visible=visible,
            evidence_available=accuracy.available,
            origin_count=accuracy.evaluation_origin_count,
            forecast_relative_width=forecast_width,
            predictive_precision=ranking.precision_at_10,
            reference_precision=ranking.best_reference_precision_at_10,
        ),
        interpretation=RELIABILITY_INTERPRETATION,
    )


def ranking_reliability(
    service: ForecastService,
    metric: ForecastMetric,
    horizon: int,
    order_by: RankingOrder,
    cutoff: date,
    level: int,
) -> RankingReliability:
    timing, visible = evidence_timing(service, cutoff)
    ranking = ranking_evidence(service, metric, horizon, order_by, visible, level)
    limitations = validation_limitations(horizon, ranking.evaluation_origin_count, None)
    limitations.append(
        "Ranking evidence covers the eligible catalog at the standard activity floor. "
        "The holdout does not evaluate filtered subgroups or custom activity thresholds."
    )
    if order_by == "conservative_growth":
        limitations.append(
            f"The holdout evaluated conservative growth with the "
            f"{CONSERVATIVE_RANKING_EVALUATION_LEVEL}% lower prediction bound."
        )
    return RankingReliability(
        reliability_version=RELIABILITY_VERSION,
        evidence_timing=timing,
        historical_ranking=ranking,
        horizon_role=horizon_role(horizon),
        suggested_discovery_horizon_days=SUGGESTED_DISCOVERY_HORIZON,
        ranking_value_semantics=OUTPUT_SEMANTICS["ranking_value"],
        validation_limitations=limitations,
        reliability_warnings=reliability_warnings(
            horizon=horizon,
            report_exists=service.bundle.report is not None,
            evidence_visible=visible,
            evidence_available=ranking.available,
            origin_count=ranking.evaluation_origin_count,
            forecast_relative_width=None,
            predictive_precision=ranking.precision_at_10,
            reference_precision=ranking.best_reference_precision_at_10,
        ),
        interpretation=RELIABILITY_INTERPRETATION,
    )


def holdout_metrics(
    service: ForecastService, metric: ForecastMetric, horizon: int, model: ModelId
) -> EvaluationMetrics | None:
    scores = service.bundle.holdout_scores(metric, horizon)
    if scores is None or model not in scores["models"]:
        return None
    item = scores["models"][model]
    return EvaluationMetrics(
        period="final_holdout",
        scope="catalog_aggregate",
        model_id=model,
        horizon_days=horizon,
        series=item["series"],
        mae=item.get("mae"),
        rmse=item.get("rmse"),
        wape=item.get("wape"),
        macro_wape=item.get("macro_wape"),
        mase=item.get("mase"),
        directional_accuracy=item.get("directional_accuracy"),
        bias=item.get("bias"),
        percentage_bias=item.get("percentage_bias"),
        naive_mase=scores["models"]["naive"].get("mase"),
    )


def selection_metadata(
    service: ForecastService, computation: Computation, horizon: int
) -> ModelSelection:
    preferred = computation.preferred[horizon]
    used = computation.used[horizon]
    chain = [preferred, *(model for model in FALLBACK_CHAIN if model != preferred)]
    attempted = []
    for model in chain:
        path = computation.paths.get(model)
        if path is None:
            attempted.append(AttemptedModel(model_id=model, status="not_attempted", reason=None))
        elif isinstance(path, ModelFailure):
            attempted.append(AttemptedModel(model_id=model, status="failed", reason=path.reason))
        else:
            attempted.append(AttemptedModel(model_id=model, status="used", reason=None))
            break
    preferred_path = computation.paths.get(preferred)
    fallback_reason = preferred_path.reason if isinstance(preferred_path, ModelFailure) else None
    selected = service.bundle.selected(computation.metric, horizon)
    if computation.selection_valid and selected is not None:
        return ModelSelection(
            scope="global_per_metric_and_horizon",
            selected_model=selected["selected_model"],
            preferred_model=preferred,
            used_model=used,
            fallback_used=used is not None and used != preferred,
            fallback_reason=fallback_reason,
            attempted_models=attempted,
            validation_metric=selected["validation_metric"],
            selection_reason=selected["selection_reason"],
            evaluation_cells=selected["evaluation_cells"],
            candidates=[
                CandidateScore(
                    model_id=model,
                    development_macro_mase=optional(score),
                    development_coverage=selected["candidate_coverage"][model],
                )
                for model, score in selected["candidate_scores"].items()
            ],
            selection_cutoff=service.bundle.selection_cutoff,
            rule_version=SELECTION_RULE_VERSION,
            explanation="Chosen from development validation results only; the final holdout and "
            "the forecast being issued were not used.",
        )
    return ModelSelection(
        scope="a_priori_default",
        selected_model=None,
        preferred_model=preferred,
        used_model=used,
        fallback_used=used is not None and used != preferred,
        fallback_reason=fallback_reason,
        attempted_models=attempted,
        validation_metric=None,
        selection_reason=None,
        evaluation_cells=None,
        candidates=[],
        selection_cutoff=service.bundle.selection_cutoff,
        rule_version=SELECTION_RULE_VERSION,
        explanation=(
            "Development selection evidence is dated after this as_of or the artifacts are "
            "unavailable, so the pre-declared default model is used."
            if service.bundle.status == "available"
            else "Forecasting artifacts are unavailable, so the pre-declared default is used."
        ),
    )


def historical_baseline(computation: Computation) -> HistoricalBaseline:
    cutoff = computation.cutoff
    recent = computation.values[-GROWTH_BLOCK_DAYS:]
    valid = recent[np.isfinite(recent)]
    finite = np.flatnonzero(np.isfinite(computation.values))
    latest = int(finite[-1]) if len(finite) else None
    start = computation.cutoff - timedelta(days=len(computation.values) - 1)
    return HistoricalBaseline(
        start_date=cutoff - timedelta(days=GROWTH_BLOCK_DAYS - 1),
        end_date=cutoff,
        days=GROWTH_BLOCK_DAYS,
        observed_days=len(valid),
        mean_daily_value=float(np.mean(valid)) if len(valid) >= 4 else None,
        latest_value=None if latest is None else float(computation.values[latest]),
        latest_date=None if latest is None else start + timedelta(days=latest),
        definition="Mean observed daily value over the 7 calendar days ending at as_of "
        "(at least 4 valid days).",
    )


def data_quality(computation: Computation, available: bool) -> ForecastDataQuality:
    values = computation.values
    observed = int(np.isfinite(values).sum())
    recent = values[-RECENT_WINDOW:]
    recent_observed = int(np.isfinite(recent).sum())
    status = (
        "unavailable"
        if not available
        else "sufficient"
        if recent_observed == RECENT_WINDOW and len(values) >= 2 * RECENT_WINDOW
        else "limited"
    )
    return ForecastDataQuality(
        status=status,
        history_days=len(values),
        observed_days=observed,
        missing_days=len(values) - observed,
        recent_window_days=RECENT_WINDOW,
        recent_observed_days=recent_observed,
    )


def artist_forecast(
    service: ForecastService,
    artist_id: str,
    metric: ForecastMetric,
    horizon: int,
    as_of: date | None,
    level: int,
) -> ArtistForecast:
    computation = service.computation(artist_id, metric, as_of)
    artist = service.analysis.artists[artist_id]
    provenance = service.dataset.summary.provenance
    dates = forecast_dates(computation.cutoff, horizon)
    used = computation.used[horizon]
    baseline = historical_baseline(computation)
    warnings = ["synthetic_data", "experimental_forecast"]
    reason = computation.unavailable_reason
    if reason is None and used is None:
        reason = "no_candidate_model_produced_a_forecast"
    selection = selection_metadata(service, computation, horizon)
    if not computation.selection_valid:
        warnings.append(
            "selection_evidence_unavailable_at_as_of"
            if service.bundle.status == "available"
            else f"forecasting_artifacts_{service.bundle.status}"
        )
    if selection.fallback_used:
        warnings.append("fallback_model_used")
    if service.bundle.report is not None and not service.bundle.holdout_visible(computation.cutoff):
        warnings.append("holdout_evaluation_postdates_as_of")
    interval_reason = "forecast_unavailable"
    intervals_payload = dict(
        available=False,
        nominal_level=level,
        calibration_method="normalized_split_conformal_absolute_log1p_residuals",
        calibration_version=CALIBRATION_VERSION,
        calibration_cutoff=service.bundle.selection_cutoff,
        calibration_samples_min=None,
        artist_scale=computation.scale,
        average_width=None,
        holdout_daily_empirical_coverage=None,
        holdout_end_block_empirical_coverage=None,
        holdout_mean_relative_width=None,
        interpretation=INTERVAL_INTERPRETATION,
    )
    points: list[ForecastPoint] = []
    summary = None
    forecast_width = None
    model_fields = dict(
        model_id=None,
        model_version=None,
        model_family=None,
        training_cutoff=None,
        training_cutoff_semantics=None,
    )
    if reason is None and used is not None:
        path: Values = computation.paths[used][:horizon]
        quantiles, block_q, samples, interval_reason = service.interval(
            computation, used, horizon, level
        )
        lower, upper = bounds(path, quantiles)
        points = [
            ForecastPoint(
                date=day,
                days_ahead=step + 1,
                predicted_value=float(path[step]),
                lower_bound=None if lower is None else float(lower[step]),
                upper_bound=None if upper is None else float(upper[step]),
            )
            for step, day in enumerate(dates)
        ]
        if lower is not None:
            forecast_width = relative_width(path, lower, upper)
            intervals_payload["available"] = True
            intervals_payload["calibration_samples_min"] = samples
            intervals_payload["average_width"] = float(np.mean(upper - lower))
            report = service.bundle.report
            if report is not None and service.bundle.holdout_visible(computation.cutoff):
                evaluation = report["holdout_intervals"][metric][str(horizon)][used][str(level)]
                if evaluation.get("available"):
                    intervals_payload["holdout_daily_empirical_coverage"] = evaluation[
                        "daily_empirical_coverage"
                    ]
                    intervals_payload["holdout_end_block_empirical_coverage"] = evaluation[
                        "end_block_empirical_coverage"
                    ]
                    intervals_payload["holdout_mean_relative_width"] = evaluation[
                        "mean_relative_width"
                    ]
            interval_reason = None
        else:
            warnings.append("prediction_intervals_unavailable")
        block = float(np.mean(path[-GROWTH_BLOCK_DAYS:]))
        block_lower = block_upper = None
        if block_q is not None and interval_reason is None:
            block_lower = float(max(np.expm1(np.log1p(block) - block_q), 0.0))
            block_upper = float(np.expm1(np.log1p(block) + block_q))
        mean = baseline.mean_daily_value
        growth_reason = None
        if mean is None:
            growth_reason = "insufficient_baseline_observations"
        elif mean < 1:
            growth_reason = "zero_or_unstable_baseline"
            warnings.append("zero_or_unstable_growth_denominator")

        def growth(value: float | None) -> float | None:
            if value is None or growth_reason is not None or mean is None:
                return None
            return 100 * (value / mean - 1)

        summary = ForecastSummary(
            horizon_days=horizon,
            end_of_horizon_value=float(path[-1]),
            mean_predicted_daily_value=float(np.mean(path)),
            total_predicted_value=float(np.sum(path)) if additive(metric) else None,
            total_unavailable_reason=None
            if additive(metric)
            else "daily_listeners_are_not_additive_across_days",
            end_block_start_date=dates[-GROWTH_BLOCK_DAYS],
            end_block_end_date=dates[-1],
            end_block_mean=block,
            end_block_lower=block_lower,
            end_block_upper=block_upper,
            expected_growth_pct=growth(block),
            growth_lower_pct=growth(block_lower),
            growth_upper_pct=growth(block_upper),
            growth_unavailable_reason=growth_reason,
            growth_definition=GROWTH_DEFINITION,
        )
        spec = MODELS[used]
        global_based = used in {"ridge_global", "xgboost_global", "ensemble_ets_xgboost"}
        model_fields = dict(
            model_id=used,
            model_version=spec.version,
            model_family=spec.family,
            training_cutoff=computation.global_cutoff if global_based else computation.cutoff,
            training_cutoff_semantics=(
                "Pooled model trained on targets dated on or before this date; local components "
                "were fitted on observations through as_of."
                if global_based
                else "Fitted on this artist's observations dated on or before as_of."
            ),
        )
        if used in {"ets", "ensemble_ets_xgboost"} and computation.ets_convergence_warning:
            warnings.append("ets_convergence_warning")
    elif reason is not None:
        interval_reason = "forecast_unavailable"
    intervals_payload["unavailable_reason"] = interval_reason
    available = reason is None and used is not None
    quality = data_quality(computation, available)
    return ArtistForecast(
        artist_id=artist_id,
        artist_name=artist.name,
        metric=metric,
        metric_unit=METRICS[metric].unit,
        metric_semantics=METRICS[metric].semantics,
        dataset_id=provenance.dataset_id,
        data_source=provenance.source,
        provenance=provenance,
        forecasting_version=FORECASTING_VERSION,
        as_of=computation.cutoff,
        horizon_days=horizon,
        forecast_start_date=dates[0],
        forecast_end_date=dates[-1],
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        availability="available" if available else "unavailable",
        unavailable_reason=reason,
        **model_fields,
        model_selection=selection,
        historical_baseline=baseline,
        forecast_points=points,
        forecast_summary=summary,
        prediction_intervals=PredictionIntervals(**intervals_payload),
        evaluation_metrics=holdout_metrics(service, metric, horizon, used)
        if available and service.bundle.holdout_visible(computation.cutoff)
        else None,
        data_quality=quality,
        warnings=warnings,
        interpretation=FORECAST_INTERPRETATION,
        reliability=forecast_reliability(
            service,
            metric,
            horizon,
            used if available else None,
            level,
            computation.cutoff,
            quality.status,
            forecast_width,
        ),
    )


def matching_artists(
    service: ForecastService, genre: str | None, country: str | None
) -> list[Artist]:
    return [
        artist
        for artist in service.dataset.artists
        if (genre is None or artist.genre.casefold() == genre.casefold())
        and (country is None or artist.country.casefold() == country.casefold())
    ]


def predictive_ranking(
    service: ForecastService,
    metric: ForecastMetric,
    horizon: int,
    as_of: date | None,
    level: int,
    order_by: RankingOrder,
    minimum_activity: float,
    genre: str | None,
    country: str | None,
    limit: int,
    offset: int,
) -> PredictiveRanking:
    cutoff = as_of or service.dataset.summary.end_date
    candidates = matching_artists(service, genre, country)
    rows = []
    exclusions: Counter[str] = Counter()
    with service.catalog_lock, service.telemetry.time("forecast_ranking"):
        for artist in candidates:
            forecast = artist_forecast(service, artist.artist_id, metric, horizon, cutoff, level)
            summary = forecast.forecast_summary
            mean = forecast.historical_baseline.mean_daily_value
            if forecast.availability != "available" or summary is None:
                exclusions["forecast_unavailable"] += 1
                continue
            if mean is None or mean < minimum_activity:
                exclusions["below_minimum_activity"] += 1
                continue
            if summary.expected_growth_pct is None:
                exclusions["growth_unavailable"] += 1
                continue
            conservative = summary.growth_lower_pct
            if order_by == "conservative_growth" and conservative is None:
                exclusions["conservative_bound_unavailable"] += 1
                continue
            value = summary.expected_growth_pct if order_by == "expected_growth" else conservative
            rows.append((value, artist, forecast, summary, mean, conservative))
        rows.sort(key=lambda row: (-row[0], row[1].artist_id))
        items = []
        for rank, (value, artist, forecast, summary, mean, conservative) in enumerate(
            rows[offset : offset + limit], start=offset + 1
        ):
            breakout = service.analysis.breakout(artist.artist_id, CONTEXT_WINDOW, cutoff)
            explanation = (
                f"{forecast.model_id} predicts a mean of {summary.end_block_mean:.1f} "
                f"{forecast.metric_unit} over {summary.end_block_start_date} to "
                f"{summary.end_block_end_date}, versus {mean:.1f} over the 7 days ending at "
                f"{cutoff} ({summary.expected_growth_pct:+.1f}%)."
            )
            if conservative is not None:
                explanation += f" The {level}% lower end-block bound implies {conservative:+.1f}%."
            items.append(
                PredictiveRankingEntry(
                    rank=rank,
                    artist=artist,
                    model_id=forecast.model_id,
                    ranking_value=value,
                    expected_growth_pct=summary.expected_growth_pct,
                    conservative_growth_pct=conservative,
                    baseline_mean_daily_value=mean,
                    predicted_end_block_mean=summary.end_block_mean,
                    end_block_lower=summary.end_block_lower,
                    end_block_upper=summary.end_block_upper,
                    predicted_total=summary.total_predicted_value,
                    descriptive_breakout_score=breakout.final_score,
                    descriptive_breakout_category=breakout.category,
                    data_quality=forecast.data_quality.status,
                    explanation=explanation,
                    warnings=[
                        warning
                        for warning in forecast.warnings
                        if warning not in {"synthetic_data", "experimental_forecast"}
                    ],
                )
            )
    provenance = service.dataset.summary.provenance
    return PredictiveRanking(
        metric=metric,
        metric_unit=METRICS[metric].unit,
        horizon_days=horizon,
        as_of=cutoff,
        dataset_id=provenance.dataset_id,
        data_source=provenance.source,
        provenance=provenance,
        forecasting_version=FORECASTING_VERSION,
        ranking_version=RANKING_VERSION,
        order_by=order_by,
        minimum_activity=minimum_activity,
        interval_level=level,
        items=items,
        eligible_count=len(rows),
        matching_count=len(candidates),
        excluded_count=len(candidates) - len(rows),
        exclusion_counts=dict(sorted(exclusions.items())),
        limit=limit,
        offset=offset,
        ranking_definition=(
            "expected_growth orders by forecast end-block growth versus the 7-day observed "
            "baseline. conservative_growth orders by the growth implied by the lower end-block "
            "prediction bound. Ties order by artist ID. Artists below minimum_activity per day "
            "are excluded."
        ),
        interpretation="A forecast-driven ordering that is separate from the descriptive "
        "Breakout score shown alongside it. Ranking values are growth estimates, not "
        "probabilities of success.",
        reliability=ranking_reliability(service, metric, horizon, order_by, cutoff, level),
    )


def forecasting_summary(
    service: ForecastService, metric: ForecastMetric, horizon: int, as_of: date | None
) -> ForecastingSummary:
    cutoff = as_of or service.dataset.summary.end_date
    reasons: Counter[str] = Counter()
    models: Counter[str] = Counter()
    directions: Counter[str] = Counter({"up": 0, "flat": 0, "down": 0})
    growth, fallback, intervals = [], 0, 0
    with service.catalog_lock:
        forecasts = [
            artist_forecast(service, artist.artist_id, metric, horizon, cutoff, 80)
            for artist in service.dataset.artists
        ]
    for forecast in forecasts:
        if forecast.availability != "available":
            reasons[forecast.unavailable_reason or "unknown"] += 1
            continue
        models[forecast.model_id] += 1
        fallback += forecast.model_selection.fallback_used
        intervals += forecast.prediction_intervals.available
        value = forecast.forecast_summary.expected_growth_pct
        if value is not None:
            growth.append(value)
            directions[direction(np.log1p(value / 100))] += 1
    distribution = None
    if growth:
        q = np.percentile(growth, [0, 25, 50, 75, 100])
        distribution = GrowthDistribution(
            minimum=q[0], lower_quartile=q[1], median=q[2], upper_quartile=q[3], maximum=q[4]
        )
    provenance = service.dataset.summary.provenance
    available = sum(models.values())
    return ForecastingSummary(
        metric=metric,
        horizon_days=horizon,
        as_of=cutoff,
        dataset_id=provenance.dataset_id,
        data_source=provenance.source,
        forecasting_version=FORECASTING_VERSION,
        artifact_status=service.bundle.status,
        artist_count=len(service.dataset.artists),
        available_count=available,
        unavailable_count=len(service.dataset.artists) - available,
        unavailable_reasons=dict(sorted(reasons.items())),
        models_used=dict(sorted(models.items())),
        fallback_count=fallback,
        interval_available_count=intervals,
        expected_growth_pct=distribution,
        growth_direction_counts=dict(directions),
    )


def artist_evaluation(
    service: ForecastService, artist_id: str, metric: ForecastMetric, horizon: int, level: int
) -> ArtistForecastEvaluation:
    artist = service.analysis.artists[artist_id]
    provenance = service.dataset.summary.provenance
    context = dict(
        artist_id=artist_id,
        artist_name=artist.name,
        metric=metric,
        metric_unit=METRICS[metric].unit,
        metric_semantics=METRICS[metric].semantics,
        dataset_id=provenance.dataset_id,
        data_source=provenance.source,
        provenance=provenance,
        forecasting_version=FORECASTING_VERSION,
        horizon_days=horizon,
        interpretation=(
            "Retrospective holdout evaluation. Each forecast used only data available at its "
            "origin, with frozen development selection and calibration. Actual values were "
            "observed after the origin and were not available when the forecast was issued."
        ),
    )
    bundle = service.bundle
    selected = bundle.selected(metric, horizon)
    if bundle.holdout is None or bundle.manifest is None or selected is None:
        return ArtistForecastEvaluation(
            **context,
            availability="unavailable",
            unavailable_reason=f"forecasting_artifacts_{bundle.status}"
            if bundle.status != "available"
            else "holdout_evaluation_not_generated",
            selected_model=None,
            origins=[],
            catalog_metrics=None,
        )
    model = selected["selected_model"]
    frame = bundle.holdout.filter(
        (pl.col("metric") == metric)
        & (pl.col("artist_id") == artist_id)
        & pl.col("model_id").is_in([model, "naive"])
        & (pl.col("step") <= horizon)
    )
    rows = service.analysis.rows[(artist_id,)]
    start = service.dataset.summary.start_date
    origins = []
    for origin in bundle.manifest.holdout_origins[str(horizon)]:
        part = frame.filter(pl.col("origin") == origin).sort("step")
        own = part.filter(pl.col("model_id") == model)
        naive = part.filter(pl.col("model_id") == "naive")
        if own.height != horizon:
            continue
        history = aligned_values(rows, metric, start, origin)
        scale = residual_scale(float(series_features(history)[SCALE_FEATURE][-1]))
        predicted = own["predicted"].to_numpy()
        actual = own["actual"].to_numpy()
        table = bundle.calibration[metric][model]["steps"][:horizon]
        quantiles = [row[f"q{level}"] for row in table]
        lower = upper = None
        if scale is not None and all(value is not None for value in quantiles):
            lower, upper = bounds(predicted, np.array(quantiles) * scale)
        recent = history[-GROWTH_BLOCK_DAYS:]
        baseline = float(np.mean(recent)) if np.isfinite(recent).sum() >= 4 else None
        denominator = mase_scale(history)
        errors = np.abs(predicted - actual)
        naive_errors = (
            np.abs(naive["predicted"].to_numpy() - actual) if naive.height == horizon else None
        )
        directions = (None, None)
        if baseline is not None:
            directions = (
                direction(growth_change(baseline, float(np.mean(predicted[-7:])))),
                direction(growth_change(baseline, float(np.mean(actual[-7:])))),
            )
        origins.append(
            OriginEvaluation(
                forecast_origin=origin,
                model_id=model,
                baseline_mean_daily_value=baseline,
                points=[
                    EvaluationPoint(
                        date=day,
                        days_ahead=step,
                        predicted_value=float(value),
                        lower_bound=None if lower is None else float(lower[step - 1]),
                        upper_bound=None if upper is None else float(upper[step - 1]),
                        actual_value=float(observed),
                    )
                    for step, day, value, observed in zip(
                        own["step"], own["date"], predicted, actual, strict=True
                    )
                ],
                mae=float(np.mean(errors)),
                wape=float(np.sum(errors) / np.sum(actual)) if np.sum(actual) else None,
                mase=None if denominator is None else float(np.mean(errors)) / denominator,
                naive_mae=None if naive_errors is None else float(np.mean(naive_errors)),
                naive_mase=None
                if naive_errors is None or denominator is None
                else float(np.mean(naive_errors)) / denominator,
                predicted_direction=directions[0],
                actual_direction=directions[1],
                interval_level=level,
                interval_hits=None
                if lower is None
                else int(np.sum((actual >= lower) & (actual <= upper))),
            )
        )
    return ArtistForecastEvaluation(
        **context,
        availability="available" if origins else "unavailable",
        unavailable_reason=None if origins else "no_holdout_forecasts_for_artist",
        selected_model=model,
        origins=origins,
        catalog_metrics=holdout_metrics(service, metric, horizon, model),
    )


def leaderboard(
    service: ForecastService, metric: ForecastMetric, horizon: int, period: str
) -> ForecastLeaderboard | None:
    report = service.bundle.report
    if report is None or metric not in report["holdout"]:
        return None
    source = report["development" if period == "development" else "holdout"][metric][str(horizon)]
    intervals = report["holdout_intervals"][metric][str(horizon)]
    selected = report["selection"][metric][str(horizon)]["selected_model"]
    ordered = sorted(
        source["models"].items(),
        key=lambda item: (
            item[1]["mase"] if item[1].get("mase") is not None else float("inf"),
            MODELS[item[0]].complexity,
        ),
    )
    entries = []
    for rank, (model, item) in enumerate(ordered, start=1):
        coverage = {
            level: intervals[model][str(level)].get("daily_empirical_coverage")
            if period == "final_holdout"
            else None
            for level in INTERVAL_LEVELS
        }
        entries.append(
            LeaderboardEntry(
                rank=rank,
                model_id=model,
                family=MODELS[model].family,
                selected=model == selected,
                series=item["series"],
                points=item["points"],
                coverage=item["coverage"],
                mae=item.get("mae"),
                rmse=item.get("rmse"),
                wape=item.get("wape"),
                macro_wape=item.get("macro_wape"),
                mase=item.get("mase"),
                median_mase=item.get("median_mase"),
                bias=item.get("bias"),
                percentage_bias=item.get("percentage_bias"),
                directional_accuracy=item.get("directional_accuracy"),
                interval_80_daily_coverage=coverage[80],
                interval_95_daily_coverage=coverage[95],
            )
        )
    first = ordered[0][1]
    return ForecastLeaderboard(
        metric=metric,
        horizon_days=horizon,
        period=period,
        dataset_id=report["dataset_id"],
        data_source="synthetic",
        forecasting_version=report["forecasting_version"],
        ranking_metric="macro_mase",
        origins=source["origins"],
        eligible_cells=source["eligible_cells"],
        common_cells=source["common_cells"],
        selected_model=selected,
        always_flat_directional_accuracy=first.get("always_flat_directional_accuracy"),
        actual_direction_counts=first.get("actual_direction_counts", {}),
        entries=entries,
        interpretation=(
            "Development results drove selection. Final holdout results were computed after "
            "selection and calibration were frozen. Lower MASE is better. MASE below 1 beats "
            "the in-sample one-day naive error. All data is synthetic."
        ),
    )


def forecasting_models(service: ForecastService) -> ForecastingModels:
    bundle = service.bundle
    manifest = bundle.manifest
    artifacts = []
    if manifest is not None:
        for record in manifest.global_models:
            for model, file in (("xgboost_global", record.xgboost), ("ridge_global", record.ridge)):
                artifacts.append(
                    ArtifactRecord(
                        metric=record.metric,
                        model_id=model,
                        training_start=record.training_start,
                        training_cutoff=record.training_cutoff,
                        training_rows=record.training_rows,
                        path=file.path,
                        sha256=file.sha256,
                        loaded=bundle.status == "available",
                    )
                )
    return ForecastingModels(
        forecasting_version=FORECASTING_VERSION,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        calibration_version=CALIBRATION_VERSION,
        selection_rule_version=SELECTION_RULE_VERSION,
        dataset_id=None if manifest is None else manifest.dataset_id,
        artifact_status=bundle.status,
        artifact_issues=bundle.issues,
        selection_cutoff=bundle.selection_cutoff,
        supported_metrics=metric_descriptions(),
        horizons=list(HORIZONS),
        interval_levels=list(INTERVAL_LEVELS),
        models=model_descriptions(service),
        artifacts=artifacts,
        fallback_chain=list(FALLBACK_CHAIN),
        a_priori_default=A_PRIORI_DEFAULT,
        serving_snapshot=snapshot_record(service),
        dependencies={} if manifest is None else manifest.dependencies,
    )


def snapshot_record(service: ForecastService) -> ServingSnapshotRecord:
    bundle = service.bundle
    snapshot = bundle.snapshot if service.use_snapshot else None
    file = None if bundle.manifest is None else bundle.manifest.serving_snapshot
    return ServingSnapshotRecord(
        available=snapshot is not None,
        as_of=None if snapshot is None else snapshot.as_of,
        entries=0 if snapshot is None else sum(len(v) for v in snapshot.artists.values()),
        path=None if file is None else file.path,
        sha256=None if file is None else file.sha256,
        issues=[] if snapshot is not None else bundle.snapshot_issues or ["snapshot_disabled"],
        semantics=SNAPSHOT_SEMANTICS,
    )


def forecasting_definitions(service: ForecastService | None) -> ForecastingDefinitions:
    manifest = None if service is None else service.bundle.manifest
    split = None
    if manifest is not None:
        split = SplitDefinition(
            dataset_start=manifest.dataset_start,
            dataset_end=manifest.dataset_end,
            development_origins=manifest.development_origins,
            development_target_end=manifest.holdout_origin,
            holdout_origins=manifest.holdout_origins,
            selection_cutoff=manifest.selection_cutoff,
        )
    return ForecastingDefinitions(
        forecasting_version=FORECASTING_VERSION,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        calibration_version=CALIBRATION_VERSION,
        selection_rule_version=SELECTION_RULE_VERSION,
        ranking_version=RANKING_VERSION,
        horizons=list(HORIZONS),
        interval_levels=list(INTERVAL_LEVELS),
        metrics=metric_descriptions(),
        models=[] if service is None else model_descriptions(service),
        fallback_chain=list(FALLBACK_CHAIN),
        a_priori_default=A_PRIORI_DEFAULT,
        split=split,
        feature_groups={
            "series": list(SERIES_FEATURES),
            "context_trend_dna_and_causal_lifecycle": list(CONTEXT_FEATURES),
            "step": list(STEP_FEATURES),
        },
        formulas={
            "growth_pct": GROWTH_DEFINITION,
            "total_predicted_value": "Sum of daily point forecasts over the horizon (streams "
            "only).",
            "global_target": "log1p(value at T+h) - log1p(mean of the 7 days ending at T)",
            "global_prediction": "expm1(log1p(7-day mean) + predicted ratio), ratio clipped to "
            "the training target range",
            "interval": "expm1(log1p(point) +/- q_step * max(volatility_28, "
            f"{SCALE_FLOOR})), lower bound floored at 0",
            "mase": "mean |error| / mean |y_t - y_(t-1)| over the training series up to the origin",
            "wape": "sum |error| / sum |actual|",
            "directional_accuracy": "Share of forecasts whose end-block growth class "
            f"(up/flat/down, flat within +/-{FLAT_BAND:.0%}) matches the realized class",
            "breakout_event_offline": f"End-block growth >= {BREAKOUT_EVENT_GROWTH:.0%} with a "
            f"baseline >= {MINIMUM_ACTIVITY:.0f} per day",
        },
        interval_interpretation=INTERVAL_INTERPRETATION,
        selection_rule=SELECTION_RULE,
        leakage_controls=LEAKAGE_CONTROLS,
        limitations=LIMITATIONS,
        reliability_version=RELIABILITY_VERSION,
        reliability_rules=WARNING_RULES,
        suggested_discovery_horizon_days=SUGGESTED_DISCOVERY_HORIZON,
        recommended_display_interval_level=RECOMMENDED_DISPLAY_INTERVAL_LEVEL,
        output_semantics=OUTPUT_SEMANTICS,
    )
