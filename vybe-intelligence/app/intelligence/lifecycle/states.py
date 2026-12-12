from dataclasses import dataclass, field
from datetime import date
from math import exp

from app.intelligence.lifecycle.config import DESCRIPTIONS, LifecycleConfig
from app.schemas.lifecycle import (
    ActivityMetric,
    ActivityPoint,
    Coverage,
    LifecyclePoint,
    LifecycleState,
    Transition,
    TrendDirection,
    TrendEvidence,
)


def classify(
    evidence: TrendEvidence,
    coverage: Coverage,
    current: LifecycleState,
    level: float | None,
    old_level: float | None,
    *,
    viral: bool,
    peak: bool,
    recovery: bool,
    config: LifecycleConfig,
) -> LifecycleState:
    short, medium = evidence.short_slope, evidence.medium_slope
    if coverage.status == "unavailable" or short is None or medium is None or level is None:
        return "insufficient_data"
    if viral:
        return "viral"
    if recovery:
        return "recovery"
    if (
        medium <= config.decline_slope
        and short <= -0.003
        and (evidence.negative_persistence or 0) >= config.persistence_floor
    ):
        return "declining"
    if peak and medium >= -0.003 and short <= 0.003:
        return "peak"
    if (
        old_level is not None
        and max(level, old_level) <= config.dormant_level
        and abs(medium) <= 0.003
        and abs(short) <= 0.003
    ):
        return "dormant"
    if (
        short >= config.fast_slope
        and medium >= 0.008
        and evidence.acceleration is not None
        and 7 * evidence.acceleration >= config.acceleration_floor
        and (evidence.positive_persistence or 0) >= config.persistence_floor
    ):
        return "accelerating"
    if (
        short >= config.rising_slope
        and medium >= config.rising_slope
        and (evidence.positive_persistence or 0) >= config.persistence_floor
    ):
        if (
            current in {"dormant", "stable", "emerging", "insufficient_data", "uncertain"}
            and old_level is not None
            and short - medium >= 0.002
            and level - old_level >= config.emerging_lift * max(config.level_floor, old_level)
        ):
            return "emerging"
        return "rising"
    if current == "declining" and medium <= -0.004 and short < 0:
        return "declining"
    if current in {"rising", "accelerating", "emerging"} and medium >= 0.002 and short > 0:
        return "rising"
    flat = config.flat_slope * (1.5 if current == "stable" else 1)
    if (
        abs(medium) <= flat
        and abs(short) <= (0.009 if current == "stable" else 0.007)
        and (evidence.residual_dispersion or 0) <= config.stable_dispersion
    ):
        return "stable"
    return "uncertain"


@dataclass
class StateTracker:
    current: LifecycleState = "insufficient_data"
    previous: LifecycleState | None = None
    observed_since: date | None = None
    confirmation: date | None = None
    left_censored: bool = True
    ever_classified: bool = False
    pending: LifecycleState | None = None
    pending_since: date | None = None
    consecutive: int = 0
    transitions: list[Transition] = field(default_factory=list)

    def update(
        self,
        day: date,
        candidate: LifecycleState,
        evidence: TrendEvidence,
        coverage: Coverage,
        activity: ActivityPoint,
        metric: ActivityMetric,
        config: LifecycleConfig,
        *,
        strong_event: bool,
    ) -> LifecyclePoint:
        if self.observed_since is None:
            self.observed_since = day
        if candidate == self.current:
            self.pending = None
            self.consecutive = 0
        else:
            if candidate != self.pending:
                self.pending = candidate
                self.pending_since = day
                self.consecutive = 0
            self.consecutive += 1
            required = (
                1
                if candidate == "insufficient_data" or strong_event
                else config.uncertainty_confirmation_days
                if candidate == "uncertain"
                else config.confirmation_days
            )
            if self.consecutive >= required:
                prior = self.current
                onset = self.pending_since or day
                self.current = candidate
                self.confirmation = day
                self.observed_since = onset
                self.left_censored = not self.ever_classified
                if self.ever_classified:
                    self.previous = prior
                    self.transitions.append(
                        Transition(
                            id=f"{day}-{prior}-{candidate}",
                            previous_state=prior,
                            new_state=candidate,
                            onset_date=onset,
                            confirmation_date=day,
                            triggering_metrics=metric,
                            evidence=evidence,
                            rationale=DESCRIPTIONS[candidate],
                            data_quality=coverage,
                        )
                    )
                self.ever_classified |= candidate != "insufficient_data"
                self.pending = None
                self.consecutive = 0
        medium = evidence.medium_slope if coverage.status != "unavailable" else None
        direction: TrendDirection = (
            "insufficient"
            if medium is None
            else "positive"
            if medium > config.flat_slope
            else "negative"
            if medium < -config.flat_slope
            else "flat"
        )
        return LifecyclePoint(
            date=day,
            current_state=self.current,
            candidate_state=candidate,
            previous_state=self.previous,
            state_entry_date=None if self.left_censored else self.observed_since,
            state_confirmation_date=self.confirmation,
            days_in_current_state=(day - self.observed_since).days + 1,
            left_censored=self.left_censored,
            trend_direction=direction,
            trend_strength=None if medium is None else 100 * (1 - exp(-abs(medium) / 0.025)),
            trend_velocity=medium,
            trend_acceleration=evidence.acceleration if medium is not None else None,
            activity=activity,
            evidence=evidence,
            data_quality=coverage,
            rationale=DESCRIPTIONS[self.current]
            if candidate == self.current
            else f"Candidate {candidate} is awaiting confirmation. {DESCRIPTIONS[candidate]}",
            warnings=[
                *(
                    []
                    if coverage.status == "sufficient"
                    else ["incomplete_or_insufficient_coverage"]
                ),
                *(["state_onset_left_censored"] if self.left_censored else []),
            ],
        )
