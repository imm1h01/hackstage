from math import sqrt

import numpy as np

from app.intelligence.forecasting.config import BREAKOUT_EVENT_GROWTH, MINIMUM_ACTIVITY

type Scores = dict[str, float]


def average_ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="stable")
    ranks = np.empty(len(values))
    sorted_values = values[order]
    start = 0
    while start < len(values):
        end = start
        while end + 1 < len(values) and sorted_values[end + 1] == sorted_values[start]:
            end += 1
        ranks[order[start : end + 1]] = (start + end) / 2 + 1
        start = end + 1
    return ranks


def spearman(left: np.ndarray, right: np.ndarray) -> float | None:
    if len(left) < 3:
        return None
    a, b = average_ranks(left), average_ranks(right)
    if np.std(a) == 0 or np.std(b) == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def kendall_tau_b(left: np.ndarray, right: np.ndarray) -> float | None:
    if len(left) < 3:
        return None
    first, second = np.triu_indices(len(left), k=1)
    x = np.sign(left[first] - left[second])
    y = np.sign(right[first] - right[second])
    denominator = sqrt(float(np.count_nonzero(x)) * float(np.count_nonzero(y)))
    return float(np.sum(x * y) / denominator) if denominator else None


def ordered(scores: Scores) -> list[str]:
    """Highest score first. Equal scores keep ascending artist ID order."""
    return sorted(scores, key=lambda artist_id: (-scores[artist_id], artist_id))


def is_event(baseline: float, realized_growth: float) -> bool:
    """Future breakout event fixed before evaluation: >=20% end-block growth from >=100/day."""
    return baseline >= MINIMUM_ACTIVITY and realized_growth >= BREAKOUT_EVENT_GROWTH


def ranking_metrics(
    scores: Scores, realized: Scores, events: set[str], cohort: list[str]
) -> dict[str, float | int | None]:
    """Compare one ordering with realized growth over the same eligible cohort."""
    ranked = [artist_id for artist_id in ordered(scores) if artist_id in realized]
    if not ranked:
        return {"coverage": 0.0, "ranked": 0}
    predicted = np.array([scores[artist_id] for artist_id in ranked])
    outcome = np.array([realized[artist_id] for artist_id in ranked])
    base_rate = len(events & set(cohort)) / len(cohort) if cohort else 0.0
    result: dict[str, float | int | None] = {
        "ranked": len(ranked),
        "coverage": len(ranked) / len(cohort) if cohort else 0.0,
        "spearman": spearman(predicted, outcome),
        "kendall_tau_b": kendall_tau_b(predicted, outcome),
        "event_base_rate": base_rate,
        "cohort_mean_growth": float(np.mean([realized[item] for item in cohort]))
        if cohort
        else None,
    }
    for k in (5, 10):
        top = ranked[:k]
        hits = sum(artist_id in events for artist_id in top)
        result[f"precision_at_{k}"] = hits / len(top) if top else None
        result[f"top_{k}_mean_growth"] = float(np.mean([realized[item] for item in top]))
        result[f"enrichment_at_{k}"] = (hits / len(top)) / base_rate if top and base_rate else None
    result["recall_at_10"] = (
        sum(artist_id in events for artist_id in ranked[:10]) / len(events & set(cohort))
        if events & set(cohort)
        else None
    )
    return result
