from dataclasses import dataclass
from datetime import date

from app.intelligence.lifecycle.config import LifecycleConfig
from app.schemas.lifecycle import Drawdown, Recovery, TrendEvidence


@dataclass
class DrawdownTracker:
    peak: float | None = None
    peak_date: date | None = None
    trough: float | None = None
    trough_date: date | None = None
    maximum: float | None = None
    maximum_date: date | None = None
    below_days: int = 0

    def update(self, day: date, level: float | None, persistence: float | None) -> Drawdown:
        current = None
        if level is None:
            self.below_days = 0
        elif self.peak is None or level >= self.peak:
            if self.peak is None or level > self.peak:
                self.peak = level
                self.peak_date = day
            self.trough, self.trough_date = level, day
            self.below_days = 0
            current = 0.0 if level > 0 else None
        else:
            self.below_days += 1
            if self.trough is None or level < self.trough:
                self.trough, self.trough_date = level, day
            current = (self.peak - level) / self.peak
        if current is not None and (self.maximum is None or current > self.maximum):
            self.maximum, self.maximum_date = current, day
        return Drawdown(
            peak_date=self.peak_date,
            peak_activity=self.peak,
            current_fraction=current,
            maximum_fraction=self.maximum,
            maximum_date=self.maximum_date,
            days_below_peak=self.below_days,
            distance_from_peak=self.peak - level
            if level is not None and self.peak is not None
            else None,
            decline_persistence=persistence,
        )


@dataclass
class RecoveryTracker:
    onset: date | None = None
    confirmation: date | None = None
    anchor: tuple[float, float, date] | None = None
    consecutive: int = 0

    def update(
        self,
        day: date,
        level: float | None,
        drawdown: DrawdownTracker,
        evidence: TrendEvidence,
        config: LifecycleConfig,
    ) -> Recovery | None:
        peak, trough, trough_day = self.anchor or (
            drawdown.peak,
            drawdown.trough,
            drawdown.trough_date,
        )
        slope = evidence.short_slope
        persistence = evidence.positive_persistence
        if (
            peak is None
            or trough is None
            or trough_day is None
            or peak <= 0
            or level is None
            or (peak - trough) / peak < config.recovery_drawdown
            or (day - trough_day).days < 3
            or slope is None
            or persistence is None
            or slope < (0.004 if self.confirmation else 0.008)
            or persistence < config.persistence_floor
            or evidence.raw_residual_dispersion is None
            or evidence.raw_residual_dispersion > config.recovery_max_raw_dispersion
            or level - trough < config.recovery_fraction * (peak - trough)
        ):
            self.anchor = self.onset = self.confirmation = None
            self.consecutive = 0
            return None
        if self.onset is None:
            self.onset = day
            self.anchor = (peak, trough, trough_day)
        self.consecutive += 1
        if self.consecutive >= config.confirmation_days and self.confirmation is None:
            self.confirmation = day
        return Recovery(
            status="confirmed" if self.confirmation else "candidate",
            onset_date=self.onset,
            confirmation_date=self.confirmation,
            previous_peak=peak,
            previous_trough=trough,
            current_activity=level,
            recovered_activity=level - trough,
            recovered_fraction=(level - trough) / (peak - trough),
            duration_days=(day - self.onset).days + 1,
            persistence=persistence,
        )
