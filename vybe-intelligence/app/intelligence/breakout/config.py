from dataclasses import dataclass
from math import fsum, isclose, isfinite

from app.intelligence.features.definitions import DEFINITIONS, FEATURE_VERSION
from app.schemas.breakout import Category, CategoryBand, ScoringDefinitions
from app.schemas.features import FeatureName

COVERAGE_TOLERANCE = 1e-12
FRAGILITY_FEATURES: tuple[FeatureName, ...] = (
    "virality",
    "growth_sustainability",
    "trend_persistence",
)
VOLUME_EVIDENCE: dict[FeatureName, str] = {
    "momentum": "previous_median",
    "acceleration": "window_median",
}
INTERPRETATION = "Descriptive opportunity signals from synthetic historical activity."


@dataclass(frozen=True, slots=True)
class ScoringConfig:
    version: str = "breakout-1.0.0"
    weights: tuple[tuple[FeatureName, float], ...] = (
        ("momentum", 0.30),
        ("acceleration", 0.25),
        ("trend_persistence", 0.20),
        ("consistency", 0.15),
        ("engagement_quality", 0.05),
        ("audience_loyalty_proxy", 0.05),
    )
    essential: tuple[FeatureName, ...] = ("momentum", "acceleration", "trend_persistence")
    minimum_coverage: float = 0.80
    maximum_penalty: float = 15.0
    volume_prior: float = 100.0
    categories: tuple[tuple[float, Category], ...] = (
        (0, "low_potential"),
        (40, "moderate_potential"),
        (55, "promising"),
        (70, "high_potential"),
        (85, "exceptional_signals"),
    )

    def __post_init__(self) -> None:
        weights = tuple((name, weight) for name, weight in self.weights)
        essential = tuple(self.essential)
        categories = tuple((bound, name) for bound, name in self.categories)
        object.__setattr__(self, "weights", weights)
        object.__setattr__(self, "essential", essential)
        object.__setattr__(self, "categories", categories)
        names = {name for name, _ in weights}
        if not self.version or len(names) != len(weights) or not weights:
            raise ValueError("A version and unique scoring components are required")
        if any(
            name not in DEFINITIONS
            or DEFINITIONS[name].score_direction != "higher_is_stronger"
            or not isfinite(weight)
            or weight <= 0
            or weight > 1
            for name, weight in weights
        ):
            raise ValueError(
                "Weights require finite positive values and compatible feature directions"
            )
        if not isclose(
            fsum(weight for _, weight in weights), 1.0, abs_tol=COVERAGE_TOLERANCE, rel_tol=0
        ):
            raise ValueError("Weights must sum to 1")
        if not essential or len(set(essential)) != len(essential) or not set(essential) <= names:
            raise ValueError("Essential features must be unique scoring components")
        if not (0 < self.minimum_coverage <= 1 and 0 <= self.maximum_penalty <= 100):
            raise ValueError("Invalid coverage or penalty boundary")
        if not isfinite(self.volume_prior) or self.volume_prior <= 0:
            raise ValueError("The volume prior must be finite and positive")
        bounds = [bound for bound, _ in categories]
        if (
            not bounds
            or bounds[0] != 0
            or any(not 0 <= bound < 100 for bound in bounds)
            or bounds != sorted(set(bounds))
            or len({name for _, name in categories}) != len(categories)
            or any(
                name
                not in {
                    "low_potential",
                    "moderate_potential",
                    "promising",
                    "high_potential",
                    "exceptional_signals",
                }
                for _, name in categories
            )
        ):
            raise ValueError("Categories must start at zero and use distinct increasing bounds")

    def category_for(self, score: float) -> Category:
        return next(name for bound, name in reversed(self.categories) if score >= bound)

    def definitions(self) -> ScoringDefinitions:
        return ScoringDefinitions(
            scoring_version=self.version,
            feature_version=FEATURE_VERSION,
            weights=dict(self.weights),
            essential_features=list(self.essential),
            minimum_weighted_coverage=self.minimum_coverage,
            maximum_fragility_penalty=self.maximum_penalty,
            low_volume_prior_streams=self.volume_prior,
            categories=[
                CategoryBand(
                    category=name,
                    lower_bound=bound,
                    upper_bound=self.categories[index + 1][0]
                    if index + 1 < len(self.categories)
                    else 100,
                    upper_inclusive=index + 1 == len(self.categories),
                )
                for index, (bound, name) in enumerate(self.categories)
            ],
            formulas={
                "volume_adjustment": "50 + (normalized - 50) * median / (median + volume_prior)",
                "weighted_coverage": "sum(configured weights with usable inputs)",
                "effective_weight": "configured weight / weighted_coverage",
                "base_score": "sum(scoring_input * effective_weight) over usable inputs",
                "fragility_penalty": (
                    "maximum_penalty * (virality/100) * "
                    "(1-sustainability/100) * (1-persistence/100)"
                ),
                "final_score": "clamp(base_score - fragility_penalty, 0, 100)",
            },
            interpretation=INTERPRETATION,
        )


DEFAULT_SCORING = ScoringConfig()
