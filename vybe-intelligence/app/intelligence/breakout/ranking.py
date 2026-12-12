from collections import Counter

from app.intelligence.breakout.config import COVERAGE_TOLERANCE
from app.schemas.artists import Artist
from app.schemas.breakout import BreakoutProfile, RankingEntry, RankingKind


def rank_artists(
    candidates: list[tuple[Artist, BreakoutProfile, float | None]],
    kind: RankingKind,
    minimum_coverage: float,
) -> tuple[list[RankingEntry], dict[str, int]]:
    entries = []
    exclusions: Counter[str] = Counter()
    for artist, profile, momentum in candidates:
        coverage = profile.data_confidence.weighted_feature_coverage
        if coverage + COVERAGE_TOLERANCE < minimum_coverage:
            exclusions["below_requested_coverage"] += 1
            continue
        score = profile.final_score if kind == "breakout" else momentum
        if score is None:
            reason = "momentum_unavailable"
            if kind == "breakout":
                if profile.base_score is not None:
                    reason = "fragility_unavailable"
                elif profile.data_confidence.missing_essential_features:
                    reason = "missing_essential_features"
                else:
                    reason = "insufficient_weighted_coverage"
            exclusions[reason] += 1
            continue
        entries.append((score, artist, profile))
    entries.sort(key=lambda row: (-row[0], row[1].artist_id))
    return [
        RankingEntry(
            rank=index,
            artist=artist,
            score=score,
            base_score=profile.base_score,
            final_score=profile.final_score,
            category=profile.category,
            weighted_feature_coverage=profile.data_confidence.weighted_feature_coverage,
            quality=profile.data_confidence.quality,
        )
        for index, (score, artist, profile) in enumerate(entries, start=1)
    ], dict(sorted(exclusions.items()))
