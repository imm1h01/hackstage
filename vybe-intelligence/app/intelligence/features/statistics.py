from math import log, tanh

import numpy as np

from app.intelligence.features.windows import Values, comparison_halves, minimum_valid

MAD_TO_SIGMA = 1.4826
DAILY_DEADBAND = 0.01
INTERVAL_DEADBAND = 0.02


def robust_sigma(values: Values) -> float:
    return MAD_TO_SIGMA * float(np.median(np.abs(values - np.median(values))))


def signed_score(value: float, scale: float) -> float:
    return 50.0 + 50.0 * tanh(value / scale)


def period_medians(values: Values) -> tuple[float, float, int] | None:
    previous, recent = comparison_halves(values)
    previous = previous[np.isfinite(previous)]
    recent = recent[np.isfinite(recent)]
    if min(len(previous), len(recent)) < minimum_valid(len(values) // 2, 2):
        return None
    return float(np.median(previous)), float(np.median(recent)), len(previous) + len(recent)


def acceleration_parts(values: Values) -> tuple[float, float, float] | None:
    previous, recent = comparison_halves(values)
    slopes = []
    for half in (previous, recent):
        days = np.flatnonzero(np.isfinite(half))
        if len(days) < minimum_valid(len(half), 3):
            return None
        left, right = np.triu_indices(len(days), k=1)
        observation_days = days[right] - days[left]
        changes = half[days[right]] - half[days[left]]
        slopes.append(float(np.median(changes / observation_days)))
    return slopes[0], slopes[1], float(np.nanmedian(values))


def consistency_parts(values: Values) -> tuple[float, float] | None:
    changes = np.diff(np.log1p(values))
    changes = changes[np.isfinite(changes)]
    if len(changes) < minimum_valid(len(values) - 1, 3):
        return None
    median = float(np.median(changes))
    if abs(median) <= DAILY_DEADBAND:
        reversals = np.abs(changes) > DAILY_DEADBAND
    else:
        reversals = changes * np.sign(median) < -DAILY_DEADBAND
    return robust_sigma(changes), float(np.mean(reversals))


def interval_directions(values: Values) -> tuple[int, int, int] | None:
    calendar_blocks = np.array_split(values, 4)
    blocks = [block[np.isfinite(block)] for block in calendar_blocks]
    if any(
        len(valid) < minimum_valid(len(block))
        for valid, block in zip(blocks, calendar_blocks, strict=True)
    ):
        return None
    changes = np.diff([np.log1p(np.median(block)) for block in blocks])
    positive = int(np.count_nonzero(changes > INTERVAL_DEADBAND))
    negative = int(np.count_nonzero(changes < -INTERVAL_DEADBAND))
    return positive, negative, len(changes) - positive - negative


def entropy_fraction(gains: list[float]) -> float | None:
    """Normalize positive growth weights against the full eligible channel count."""
    if len(gains) < 2 or sum(gains) <= 0:
        return None
    weights = np.array(gains) / sum(gains)
    active = weights[weights > 0]
    entropy = -float(np.sum(active * np.log(active))) / log(len(weights))
    return max(0.0, min(entropy, 1.0))
