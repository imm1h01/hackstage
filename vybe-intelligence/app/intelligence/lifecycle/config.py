from dataclasses import dataclass, fields
from math import isfinite

from app.schemas.lifecycle import LifecycleState

VERSION = "lifecycle-1.0.0"
DESCRIPTIONS: dict[LifecycleState, str] = {
    "dormant": "Low sustained activity with near-flat multi-day direction.",
    "emerging": "Early sustained growth from a previously quiet or flat state.",
    "rising": "Positive short and medium trends with persistent improvement.",
    "accelerating": "Strong short-term gains with an increase in trend velocity.",
    "viral": "Activity is within a detected high-amplitude positive event.",
    "peak": "A recent local maximum has been confirmed with trailing observations.",
    "stable": "Short and medium trends are near flat with limited dispersion.",
    "declining": "Negative short and medium trends with persistent deterioration.",
    "recovery": "A persistent rebound has been confirmed against a previous peak and trough.",
    "insufficient_data": "Required recent activity or trend evidence is unavailable.",
    "uncertain": "Available indicators have mixed direction or high dispersion.",
}


@dataclass(frozen=True)
class LifecycleConfig:
    confirmation_days: int = 3
    uncertainty_confirmation_days: int = 5
    coverage_fraction: float = 0.75
    level_floor: float = 25
    dormant_level: float = 10
    flat_slope: float = 0.004
    rising_slope: float = 0.004
    decline_slope: float = -0.008
    fast_slope: float = 0.017
    acceleration_floor: float = 0.004
    persistence_floor: float = 0.60
    stable_dispersion: float = 0.15
    emerging_lift: float = 0.30
    viral_z: float = 5
    viral_override_z: float = 8
    viral_ratio: float = 1.6
    viral_close_ratio: float = 1.25
    viral_state_days: int = 14
    change_fraction: float = 0.35
    change_z: float = 3
    peak_lift: float = 0.25
    peak_decline: float = 0.20
    recovery_drawdown: float = 0.20
    recovery_fraction: float = 0.25
    recovery_max_raw_dispersion: float = 0.18
    regime_penalty: float = 0.60

    def __post_init__(self) -> None:
        if any(not isfinite(getattr(self, field.name)) for field in fields(self)):
            raise ValueError("Lifecycle thresholds must be finite")
        if type(self.confirmation_days) is not int or not 1 <= self.confirmation_days <= 14:
            raise ValueError("Confirmation needs 1 to 14 whole days")
        if type(self.viral_state_days) is not int or not 3 <= self.viral_state_days <= 30:
            raise ValueError("The acute viral state needs a 3 to 30 day cap")
        if (
            type(self.uncertainty_confirmation_days) is not int
            or not self.confirmation_days <= self.uncertainty_confirmation_days <= 30
        ):
            raise ValueError("Uncertainty confirmation must be at least the ordinary duration")
        if not (
            0 < self.coverage_fraction <= 1
            and 0.5 <= self.persistence_floor <= 1
            and self.level_floor > 0
            and self.dormant_level >= 0
            and self.decline_slope < 0 < self.flat_slope
            and 0 < self.rising_slope < self.fast_slope
            and self.acceleration_floor > 0
            and self.stable_dispersion > 0
            and self.emerging_lift > 0
            and 0 < self.viral_z <= self.viral_override_z
            and 1 < self.viral_close_ratio < self.viral_ratio
            and 0 < self.change_fraction < 1
            and self.change_z > 0
            and self.peak_lift > 0
            and 0 < self.peak_decline < 1
            and 0 < self.recovery_drawdown < 1
            and 0 < self.recovery_fraction <= 1
            and self.recovery_max_raw_dispersion > 0
            and self.regime_penalty > 0
        ):
            raise ValueError("Invalid lifecycle threshold relationship")


DEFAULT = LifecycleConfig()
