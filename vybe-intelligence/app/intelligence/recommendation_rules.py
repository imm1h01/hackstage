"""Versioned rules and deterministic evaluation for decision support."""

import operator
from datetime import date
from typing import Literal

from app.schemas.artists import Artist
from app.schemas.features import AnalysisWindow, QualityStatus
from app.schemas.recommendations import (
    ActionCode,
    EvidenceDatum,
    EvidenceValue,
    FindingKind,
    Priority,
    Recommendation,
    RecommendationCategory,
    RecommendationDefinitions,
    RecommendationRisk,
    RecommendationRule,
    RuleCondition,
    SuggestedAction,
    Urgency,
)

VERSION = "strategic-recommendations-1.0.0"
RULE_VERSION = "1.0.0"
MIN_COVERAGE = 0.75
type Gate = tuple[str, Literal["gte", "lte", "lt", "eq"], EvidenceValue]
LIMITATIONS = [
    "Current evidence describes synthetic artist activity.",
    "Suggested actions are hypotheses. Campaign effectiveness requires separate validation.",
    "Scores and priorities express descriptive evidence and review order.",
]


def rule(
    rule_id: str,
    category: RecommendationCategory,
    kind: FindingKind,
    title: str,
    description: str,
    action: tuple[ActionCode, str],
    order: tuple[Priority, Urgency, int],
    gates: list[Gate],
    *,
    coverage: float = MIN_COVERAGE,
    limitations: tuple[str, ...] = (),
) -> RecommendationRule:
    priority, urgency, days = order
    return RecommendationRule(
        rule_id=rule_id,
        rule_version=RULE_VERSION,
        category=category,
        kind=kind,
        title=title,
        description=description,
        suggested_action=SuggestedAction(code=action[0], instruction=action[1]),
        priority=priority,
        urgency=urgency,
        time_horizon_days=days,
        minimum_stream_coverage=coverage,
        required_conditions=[
            RuleCondition(metric=metric, operator=comparison, threshold=value)
            for metric, comparison, value in gates
        ],
        limitations=[LIMITATIONS[0], *limitations],
    )


RULES = (
    rule(
        "observed_discovery",
        "artist_discovery",
        "opportunity",
        "Review sustained observed growth",
        "Momentum, persistence and descriptive Breakout evidence support a discovery review.",
        (
            "review_artist",
            "Review the artist's recent activity and validate growth across another window.",
        ),
        ("high", "next_review", 14),
        [("momentum", "gte", 56), ("trend_persistence", "gte", 58), ("breakout_score", "gte", 48)],
    ),
    rule(
        "monitor_growth",
        "growth_monitoring",
        "monitoring",
        "Track positive activity",
        "Positive momentum and acceleration justify a monitoring checkpoint.",
        (
            "monitor_activity",
            "Check whether momentum and acceleration persist over the next seven days.",
        ),
        ("medium", "next_review", 7),
        [("momentum", "gte", 54), ("acceleration", "gte", 53)],
    ),
    rule(
        "validate_momentum",
        "momentum_validation",
        "risk",
        "Validate whether the growth persists",
        "Momentum is positive while trend persistence is weak.",
        (
            "validate_persistence",
            "Recheck the trend across another window before considering additional exposure.",
        ),
        ("medium", "soon", 7),
        [("momentum", "gte", 55), ("trend_persistence", "lte", 50)],
    ),
    rule(
        "engagement_gap",
        "audience_engagement",
        "monitoring",
        "Investigate the gap between activity and engagement",
        "Positive momentum coincides with a low save-rate score.",
        (
            "audit_engagement",
            "Track saves per listener-day as activity changes and investigate the gap.",
        ),
        ("medium", "next_review", 14),
        [("momentum", "gte", 55), ("engagement_quality", "lte", 30)],
    ),
    rule(
        "engaged_low_growth",
        "audience_engagement",
        "monitoring",
        "Study strong engagement with flat or declining activity",
        "The save-rate score is high and the momentum score is neutral or below.",
        (
            "audit_engagement",
            "Review whether the observed save rate holds across additional observations.",
        ),
        ("low", "routine", 14),
        [("engagement_quality", "gte", 65), ("momentum", "lte", 50)],
    ),
    rule(
        "repeat_activity_gap",
        "audience_engagement",
        "monitoring",
        "Check repeat-activity evidence",
        "Positive momentum coincides with a low streams-per-listener proxy.",
        (
            "audit_engagement",
            "Collect evidence about repeat activity before drawing retention conclusions.",
        ),
        ("low", "routine", 14),
        [("momentum", "gte", 55), ("audience_loyalty_proxy", "lte", 15)],
        limitations=(
            "The loyalty proxy measures streams per listener-day. "
            "Individual retention requires user-level data.",
        ),
    ),
    rule(
        "recent_viral_followup",
        "viral_event_followup",
        "risk",
        "Review post-event activity",
        "The latest recent viral event is ongoing, isolated or followed by a material decline.",
        (
            "review_post_event",
            "Review stream and engagement evidence after the event before increasing exposure.",
        ),
        ("high", "soon", 7),
        [("viral_followup_evidence", "eq", True)],
    ),
    rule(
        "viral_persistence_gap",
        "growth_sustainability",
        "risk",
        "Validate viral growth sustainability",
        "A strong viral score coincides with weak persistence and sustainability.",
        (
            "validate_persistence",
            "Watch whether activity and engagement persist across an additional window.",
        ),
        ("high", "soon", 14),
        [
            ("virality", "gte", 55),
            ("trend_persistence", "lte", 50),
            ("growth_sustainability", "lte", 40),
        ],
    ),
    rule(
        "breakout_fragility",
        "growth_sustainability",
        "risk",
        "Review the Breakout fragility adjustment",
        "The existing Breakout score carries a material fragility penalty.",
        (
            "validate_persistence",
            "Inspect persistence and viral-event evidence before allocating additional exposure.",
        ),
        ("high", "soon", 14),
        [("fragility_penalty", "gte", 5)],
    ),
    rule(
        "confirmed_decline",
        "risk_management",
        "risk",
        "Investigate a confirmed decline",
        "The causal lifecycle state is declining.",
        (
            "investigate_decline",
            "Review the activity series and engagement to identify hypotheses for the decline.",
        ),
        ("high", "soon", 7),
        [("lifecycle_state", "eq", "declining"), ("lifecycle_confirmed", "eq", True)],
    ),
    rule(
        "drawdown_monitor",
        "risk_management",
        "risk",
        "Investigate the drawdown",
        "Activity is substantially below its tracked peak and observed momentum is negative.",
        (
            "investigate_decline",
            "Review the timing and persistence of decline and check for measurement changes.",
        ),
        ("medium", "soon", 7),
        [("drawdown_fraction", "gte", 0.25), ("momentum", "lte", 45)],
    ),
    rule(
        "downward_shift",
        "risk_management",
        "risk",
        "Investigate a detected downward shift",
        "A recently detected sequential change shows a lower activity baseline.",
        (
            "investigate_decline",
            "Check the change against subsequent observations and available measurement context.",
        ),
        ("medium", "soon", 7),
        [("change_magnitude_pct", "lte", -20)],
    ),
    rule(
        "confirmed_recovery",
        "recovery_monitoring",
        "monitoring",
        "Monitor a confirmed recovery",
        "The current lifecycle state and confirmed recovery evidence support monitoring.",
        (
            "monitor_recovery",
            "Check whether the recovered activity persists over another two weeks.",
        ),
        ("medium", "next_review", 14),
        [
            ("lifecycle_state", "eq", "recovery"),
            ("recovery_status", "eq", "confirmed"),
            ("recovered_fraction", "gte", 0.30),
        ],
    ),
    rule(
        "collect_missing_streams",
        "data_collection",
        "evidence",
        "Collect missing stream observations",
        "Stream coverage is below the minimum for evidence-backed actions.",
        ("collect_observations", "Collect more daily stream observations and rerun the analysis."),
        ("high", "soon", 7),
        [("stream_coverage", "lt", MIN_COVERAGE)],
        coverage=0,
    ),
    rule(
        "collect_core_evidence",
        "data_collection",
        "evidence",
        "Check missing analytical evidence",
        "The stream window is covered but key growth or Breakout evidence is missing.",
        (
            "collect_observations",
            "Review metric inputs and collect the observations needed for a comparable window.",
        ),
        ("medium", "next_review", 14),
        [("core_evidence_available", "eq", False)],
    ),
    rule(
        "experimental_forecast_followup",
        "growth_monitoring",
        "opportunity",
        "Validate an experimental growth projection",
        "The eligible 14-day forecast has positive projected growth and a positive lower bound.",
        (
            "validate_forecast",
            "Compare the projected end-block growth with new observations over the next 14 days.",
        ),
        ("medium", "next_review", 14),
        [
            ("forecast_eligible", "eq", True),
            ("predicted_growth_pct", "gte", 10),
            ("forecast_growth_lower_pct", "gte", 1),
        ],
        limitations=(
            "Forecast intervals and reliability evidence describe synthetic model projections.",
        ),
    ),
    rule(
        "forecast_observed_divergence",
        "risk_management",
        "risk",
        "Review forecast and observed momentum together",
        "The eligible projection is positive while observed momentum is below neutral.",
        ("validate_forecast", "Check new observations before acting on the positive projection."),
        ("medium", "soon", 14),
        [
            ("forecast_eligible", "eq", True),
            ("predicted_growth_pct", "gte", 10),
            ("forecast_growth_lower_pct", "gte", 1),
            ("momentum", "lt", 50),
        ],
        limitations=("The projection and observed Trend DNA summarize different periods.",),
    ),
    rule(
        "genre_growth_context",
        "genre_opportunity",
        "opportunity",
        "Review an artist within a growing genre cohort",
        "The comparable genre cohort has positive aggregate activity, broad growth "
        "and sufficient opportunity evidence.",
        (
            "review_genre",
            "Compare the artist with the cohort before forming an opportunity hypothesis.",
        ),
        ("medium", "next_review", 14),
        [
            ("genre_opportunity_score", "gte", 55),
            ("genre_aggregate_growth_pct", "gte", 5),
            ("genre_positive_growth_breadth", "gte", 0.60),
            ("momentum", "gte", 50),
        ],
        limitations=("The genre cohort describes this catalog.",),
    ),
    rule(
        "observed_comparable_research",
        "comparable_artist_research",
        "opportunity",
        "Research comparable observed trajectories",
        "A discovery candidate has a strong same-genre hybrid match.",
        (
            "compare_artists",
            "Review shared indicators and differences before proposing a transferable tactic.",
        ),
        ("low", "routine", 14),
        [("top_comparable_similarity", "gte", 80)],
        limitations=(
            "Comparable scores describe observed activity. "
            "Audio and verified fan overlap are unavailable.",
        ),
    ),
)
DISCOVERY_RULE = RULES[0]
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
URGENCY_ORDER = {"soon": 0, "next_review": 1, "routine": 2}
KIND_ORDER = {"risk": 0, "evidence": 1, "opportunity": 2, "monitoring": 3}
OPERATORS = {"gte": operator.ge, "lte": operator.le, "eq": operator.eq, "lt": operator.lt}
DETAIL_METRICS = {
    "observed_discovery": ("lifecycle_state", "acceleration", "fragility_penalty"),
    "engagement_gap": ("engagement_quality_raw",),
    "engaged_low_growth": ("engagement_quality_raw",),
    "repeat_activity_gap": ("audience_loyalty_proxy_raw",),
    "recent_viral_followup": (
        "viral_peak_streams",
        "viral_robust_z",
        "viral_kind",
        "viral_decline_fraction",
        "latest_positive_anomaly_z",
    ),
    "confirmed_decline": ("momentum", "drawdown_fraction"),
    "downward_shift": ("lifecycle_state",),
    "confirmed_recovery": ("momentum", "drawdown_fraction"),
    "experimental_forecast_followup": ("forecast_growth_upper_pct", "forecast_horizon"),
    "genre_growth_context": ("genre_median_artist_growth", "genre_eligible_artists", "genre_hhi"),
}


def matches(rule_config: RecommendationRule, evidence: dict[str, EvidenceDatum]) -> bool:
    coverage = evidence.get("stream_coverage")
    if coverage is None or coverage.value < rule_config.minimum_stream_coverage:
        return False
    return all(
        condition.metric in evidence
        and OPERATORS[condition.operator](evidence[condition.metric].value, condition.threshold)
        for condition in rule_config.required_conditions
    )


def definitions() -> RecommendationDefinitions:
    return RecommendationDefinitions(
        methodology_version=VERSION,
        rules=list(RULES),
        priority_policy="Sort by priority, urgency, finding kind (risk, evidence, opportunity, "
        "monitoring), then rule ID. Priorities are ordinal review guidance.",
        conflict_policy="Preserve risk findings across category filters. When opportunities "
        "coexist with risks, condition their actions on reviewing those risks.",
        forecast_policy="Require a compatible 14-day, 80% snapshot forecast at the dataset end, "
        "sufficient data, no fallback, available holdout accuracy and intervals, and no "
        "reliability warning except synthetic_validation_only.",
        limitations=LIMITATIONS,
    )


def describe_value(item: EvidenceDatum) -> str:
    value = f"{item.value:.4g}" if isinstance(item.value, float) else str(item.value)
    return f"{item.metric.replace('_', ' ').capitalize()} {value}"


def recommendations(
    artist: Artist,
    cutoff: date,
    window: AnalysisWindow,
    data_quality: QualityStatus,
    evidence: dict[str, EvidenceDatum],
    signals: list[str],
    comparable_ids: list[str],
) -> tuple[list[Recommendation], list[RecommendationRisk]]:
    items = []
    for config in RULES:
        if not matches(config, evidence):
            continue
        metrics = [condition.metric for condition in config.required_conditions]
        metrics.extend(DETAIL_METRICS.get(config.rule_id, ()))
        metrics.append("stream_coverage")
        support = [evidence[metric] for metric in dict.fromkeys(metrics) if metric in evidence]
        rationale = ". ".join(
            describe_value(item) for item in support if not isinstance(item.value, bool)
        )
        items.append(
            Recommendation(
                **config.model_dump(),
                artist_id=artist.artist_id,
                recommendation_id=f"{artist.artist_id}:{config.rule_id}:{RULE_VERSION}:{cutoff}:{int(window)}",
                rationale=rationale + "." if rationale else config.description,
                evidence=support,
                related_signals=signals,
                related_risks=[],
                related_artist_ids=comparable_ids
                if config.category == "comparable_artist_research"
                else [],
                data_quality=data_quality,
            )
        )
    items.sort(
        key=lambda item: (
            PRIORITY_ORDER[item.priority],
            URGENCY_ORDER[item.urgency],
            KIND_ORDER[item.kind],
            item.rule_id,
        )
    )
    risks = [
        RecommendationRisk(
            recommendation_id=item.recommendation_id,
            rule_id=item.rule_id,
            title=item.title,
            priority=item.priority,
            evidence=item.evidence,
        )
        for item in items
        if item.kind == "risk"
    ]
    for item in items:
        if item.kind == "opportunity" and risks:
            item.related_risks = [risk.recommendation_id for risk in risks]
            item.suggested_action.instruction += (
                " Review the linked risks before allocating additional exposure."
            )
    return items, risks
