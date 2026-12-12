from app.schemas.breakout import DataConfidence, Risk
from app.schemas.features import FeatureName


def risk(
    identifier: str,
    features: list[FeatureName],
    measured: dict[str, float | None],
    present: bool,
    high: bool,
    explanation: str,
) -> Risk:
    complete = all(value is not None for value in measured.values())
    return Risk(
        id=identifier,
        supporting_features=features,
        evidence={name: value for name, value in measured.items() if value is not None},
        availability="unavailable" if not complete else "present" if present else "not_detected",
        severity=("high" if high else "moderate") if complete and present else None,
        explanation=explanation
        if complete
        else "Required observations or feature scores are missing.",
    )


def assess_risks(scores: dict[FeatureName, float | None], coverage: DataConfidence) -> list[Risk]:
    rules: tuple[tuple[str, FeatureName, float, float, str], ...] = (
        (
            "negative_momentum",
            "momentum",
            45,
            30,
            "Normalized momentum is below the decline threshold.",
        ),
        (
            "decelerating_growth",
            "acceleration",
            40,
            25,
            "Acceleration is below the slowdown threshold.",
        ),
        (
            "low_growth_persistence",
            "trend_persistence",
            45,
            25,
            "Negative changes outweigh positive changes across historical intervals.",
        ),
        (
            "high_volatility",
            "consistency",
            20,
            8,
            "Daily stream changes have low measured consistency.",
        ),
    )
    risks = []
    for key, name, low, high, explanation in rules:
        value = scores.get(name)
        risks.append(
            risk(
                key,
                [name],
                {"score": value},
                value is not None and value < low,
                value is not None and value < high,
                explanation,
            )
        )
    momentum, consistency = scores.get("momentum"), scores.get("consistency")
    virality, sustain, persist = (
        scores.get(name) for name in ("virality", "growth_sustainability", "trend_persistence")
    )
    observed = coverage.observed_days / coverage.expected_days
    return risks + [
        risk(
            "unstable_growth",
            ["momentum", "consistency"],
            {"momentum": momentum, "consistency": consistency},
            momentum is not None and momentum > 55 and consistency is not None and consistency < 20,
            consistency is not None and consistency < 8,
            "Positive momentum coincides with low daily consistency.",
        ),
        risk(
            "isolated_viral_spike",
            ["virality", "growth_sustainability", "trend_persistence"],
            {"virality": virality, "sustainability": sustain, "persistence": persist},
            virality is not None
            and virality >= 50
            and sustain is not None
            and sustain < 40
            and persist is not None
            and persist <= 55,
            virality is not None and virality >= 80 and sustain is not None and sustain < 25,
            "A positive spike coincides with weak persistence and sustainability.",
        ),
        risk(
            "insufficient_history",
            [],
            {"observed_fraction": observed},
            observed < 0.75,
            observed < 0.50,
            "Fewer than 75% of requested dates have observations.",
        ),
        risk(
            "incomplete_feature_coverage",
            [],
            {
                "weighted_coverage": coverage.weighted_feature_coverage,
                "required_coverage": coverage.required_weighted_coverage,
            },
            bool(coverage.missing_features),
            coverage.weighted_feature_coverage + 1e-12 < coverage.required_weighted_coverage
            or bool(coverage.missing_essential_features),
            "One or more scoring components are unavailable.",
        ),
    ]
