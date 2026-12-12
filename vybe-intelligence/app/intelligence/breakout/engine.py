from dataclasses import dataclass
from math import fsum, isfinite

from app.intelligence.breakout.config import (
    COVERAGE_TOLERANCE,
    DEFAULT_SCORING,
    FRAGILITY_FEATURES,
    VOLUME_EVIDENCE,
    ScoringConfig,
)
from app.intelligence.breakout.risk import assess_risks
from app.schemas.artists import Provenance
from app.schemas.breakout import (
    Availability,
    BreakoutProfile,
    Contribution,
    DataConfidence,
    Fragility,
    SensitivityPoint,
)
from app.schemas.features import Feature, FeatureName, TrendDNA


def valid_score(value: float | None) -> float | None:
    return value if value is not None and isfinite(value) and 0 <= value <= 100 else None


def feature_scores(features: dict[FeatureName, Feature]) -> dict[FeatureName, float | None]:
    return {
        name: valid_score(feature.score)
        if feature.score_direction == "higher_is_stronger" and feature.data_quality != "unavailable"
        else None
        for name, feature in features.items()
    }


def fragility_penalty(
    virality: float, sustainability: float, persistence: float, maximum: float
) -> float:
    return maximum * (virality / 100) * (1 - sustainability / 100) * (1 - persistence / 100)


@dataclass(frozen=True)
class ScoreResult:
    inputs: dict[FeatureName, float]
    weights: dict[FeatureName, float]
    coverage: float
    missing_essential: list[FeatureName]
    base: float | None
    penalty: float | None
    final: float | None
    warnings: list[str]

    @property
    def availability(self) -> Availability:
        if self.final is not None:
            return "available"
        return "unadjusted" if self.base is not None else "unavailable"


def compute_score(
    features: dict[FeatureName, Feature],
    scores: dict[FeatureName, float | None],
    config: ScoringConfig = DEFAULT_SCORING,
) -> ScoreResult:
    """Evaluate the score and penalty without rounding or modifying inputs."""
    inputs = {}
    warnings = []
    for name, _ in config.weights:
        value = valid_score(scores.get(name))
        if value is None:
            continue
        if name in VOLUME_EVIDENCE:
            median = features[name].evidence.get(VOLUME_EVIDENCE[name])
            if median is None or not isfinite(median) or median < 0:
                warnings.append(f"missing_volume_evidence_{name}")
                continue
            value = 50 + (value - 50) * (median / (median + config.volume_prior))
        inputs[name] = value
    weights = {name: weight for name, weight in config.weights if name in inputs}
    coverage = min(1.0, fsum(weights.values()))
    missing = [name for name in config.essential if name not in inputs]
    if coverage + COVERAGE_TOLERANCE < config.minimum_coverage:
        warnings.append("insufficient_weighted_coverage")
    if missing:
        warnings.append("missing_essential_features")
    weights = (
        {name: weight / coverage for name, weight in weights.items()}
        if coverage + COVERAGE_TOLERANCE >= config.minimum_coverage and not missing
        else {}
    )
    base = fsum(inputs[name] * weight for name, weight in weights.items()) if weights else None
    if base is not None:
        base = min(base, 100.0)
    virality, sustainability, persistence = (
        valid_score(scores.get(name)) for name in FRAGILITY_FEATURES
    )
    if virality is None or sustainability is None or persistence is None:
        warnings.append("fragility_unavailable")
        penalty = None
    else:
        penalty = fragility_penalty(virality, sustainability, persistence, config.maximum_penalty)
    final = (
        max(0.0, min(base - penalty, 100.0)) if base is not None and penalty is not None else None
    )
    return ScoreResult(inputs, weights, coverage, missing, base, penalty, final, warnings)


def score_trend(
    trend: TrendDNA, provenance: Provenance, config: ScoringConfig = DEFAULT_SCORING
) -> BreakoutProfile:
    """Explain a Trend DNA snapshot using the specified immutable model."""
    features = {feature.name: feature for feature in trend.features}
    scores = feature_scores(features)
    result = compute_score(features, scores, config)
    contributions = []
    for name, configured in config.weights:
        feature = features.get(name)
        value = result.inputs.get(name)
        effective = result.weights.get(name)
        contribution = value * effective if effective is not None and value is not None else None
        maximum = 100 * effective if effective is not None else None
        evidence = dict(feature.evidence) if feature else {}
        if value is None:
            explanation = "The feature lacks a usable score or required stream-volume evidence."
        elif effective is None:
            explanation = (
                "The input is available. The composite coverage or essential-feature rule failed."
            )
        elif name in VOLUME_EVIDENCE:
            explanation = (
                "The normalized value is shrunk toward 50 using the observed stream median."
            )
        else:
            explanation = "The contribution equals the normalized value times the effective weight."
        contributions.append(
            Contribution(
                feature=name,
                original_value=valid_score(feature.score) if feature else None,
                scoring_input=value,
                configured_weight=configured,
                effective_weight=effective,
                weighted_contribution=contribution,
                maximum_contribution=maximum,
                weighted_shortfall=maximum - contribution
                if maximum is not None and contribution is not None
                else None,
                availability="available" if value is not None else "unavailable",
                score_direction=feature.score_direction if feature else "higher_is_stronger",
                evidence=evidence,
                explanation=explanation,
            )
        )
    applied = [
        component for component in contributions if component.weighted_contribution is not None
    ]
    strengths = sorted(
        applied, key=lambda value: (-(value.weighted_contribution or 0), value.feature)
    )
    weaknesses = sorted(
        applied, key=lambda value: (-(value.weighted_shortfall or 0), value.feature)
    )
    quality = trend.data_quality
    missing = [name for name, _ in config.weights if name not in result.inputs]
    confidence = DataConfidence(
        available_features=list(result.inputs),
        missing_features=missing,
        weighted_feature_coverage=result.coverage,
        required_weighted_coverage=config.minimum_coverage,
        missing_essential_features=result.missing_essential,
        valid_observations={
            name: features[name].valid_observations if name in features else 0
            for name in dict.fromkeys((*dict(config.weights), *FRAGILITY_FEATURES))
        },
        expected_days=quality.expected_days,
        observed_days=quality.observed_days,
        anomaly_baselines=quality.anomaly_baselines,
        penalty_available=result.penalty is not None,
        quality="unavailable"
        if result.base is None
        else "limited"
        if quality.status != "sufficient"
        or missing
        or result.penalty is None
        or any(
            features[name].data_quality == "limited"
            for name in (*result.inputs, *FRAGILITY_FEATURES)
            if name in features
        )
        else "sufficient",
    )
    return BreakoutProfile(
        **trend.model_dump(
            include={
                "artist_id",
                "artist_name",
                "dataset_id",
                "data_source",
                "as_of",
                "window_days",
                "feature_version",
            }
        ),
        provenance=provenance,
        scoring_version=config.version,
        availability=result.availability,
        category=config.category_for(result.final) if result.final is not None else None,
        base_score=result.base,
        final_score=result.final,
        contributions=contributions,
        strongest_contributors=[component.feature for component in strengths[:3]],
        largest_weaknesses=[
            component.feature for component in weaknesses if component.weighted_shortfall
        ][:3],
        fragility=Fragility(
            base_score=result.base,
            penalty=result.penalty,
            maximum_penalty=config.maximum_penalty,
            final_score=result.final,
            available=result.penalty is not None,
            evidence={name: scores.get(name) for name in FRAGILITY_FEATURES},
            explanation="Virality raises the penalty when sustainability and persistence are weak."
            if result.penalty is not None
            else "Virality, sustainability and persistence are required to assess fragility.",
        ),
        risk_factors=assess_risks(scores, confidence),
        data_confidence=confidence,
        warnings=list(dict.fromkeys(trend.warnings + result.warnings)),
    )


def sensitivity_points(
    trend: TrendDNA, perturbation: float, config: ScoringConfig = DEFAULT_SCORING
) -> list[SensitivityPoint]:
    features = {feature.name: feature for feature in trend.features}
    scores = feature_scores(features)
    original = compute_score(features, scores, config)
    points = []
    for name in dict.fromkeys((*original.inputs, *FRAGILITY_FEATURES)):
        value = scores.get(name)
        if value is None:
            continue
        for direction, delta in (("increase", perturbation), ("decrease", -perturbation)):
            modified = min(100.0, max(0.0, value + delta))
            scenario = compute_score(features, scores | {name: modified}, config)
            points.append(
                SensitivityPoint(
                    feature=name,
                    direction=direction,
                    original_feature_value=value,
                    modified_feature_value=modified,
                    actual_perturbation=modified - value,
                    original_score=original.final,
                    hypothetical_score=scenario.final,
                    score_delta=scenario.final - original.final
                    if original.final is not None and scenario.final is not None
                    else None,
                    original_penalty=original.penalty,
                    hypothetical_penalty=scenario.penalty,
                    penalty_delta=scenario.penalty - original.penalty
                    if original.penalty is not None and scenario.penalty is not None
                    else None,
                    hypothetical_availability=scenario.availability,
                )
            )
    return points
