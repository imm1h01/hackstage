from datetime import date
from functools import lru_cache

from app.core.telemetry import Telemetry
from app.dataset import Dataset
from app.intelligence.breakout.config import DEFAULT_SCORING, ScoringConfig
from app.intelligence.breakout.engine import score_trend
from app.intelligence.features.definitions import FEATURE_VERSION
from app.intelligence.trend_dna import build_trend_dna
from app.schemas.breakout import BreakoutProfile
from app.schemas.features import AnalysisWindow, AnomalyEvent, TrendDNA
from app.schemas.telemetry import CacheSummary


class AnalysisService:
    """Share historical calculations across endpoints on one validated dataset snapshot."""

    def __init__(
        self, dataset: Dataset, telemetry: Telemetry, config: ScoringConfig = DEFAULT_SCORING
    ) -> None:
        self.dataset = dataset
        self.telemetry = telemetry
        self.config = config
        self.artists = {artist.artist_id: artist for artist in dataset.artists}
        self.rows = dataset.metrics.partition_by("artist_id", as_dict=True)
        self._trend = lru_cache(maxsize=512)(self._calculate_trend)
        self._score = lru_cache(maxsize=512)(self._calculate_score)

    def feature_profile(
        self, artist_id: str, window: AnalysisWindow, as_of: date | None
    ) -> tuple[TrendDNA, list[AnomalyEvent]]:
        return self._trend(
            self.dataset.summary.provenance.dataset_id,
            FEATURE_VERSION,
            artist_id,
            window,
            as_of or self.dataset.summary.end_date,
        )

    def breakout(
        self, artist_id: str, window: AnalysisWindow, as_of: date | None
    ) -> BreakoutProfile:
        return self._score(
            self.dataset.summary.provenance.dataset_id,
            FEATURE_VERSION,
            self.config.version,
            artist_id,
            window,
            as_of or self.dataset.summary.end_date,
        )

    def _calculate_trend(
        self,
        dataset_id: str,
        feature_version: str,
        artist_id: str,
        window: AnalysisWindow,
        cutoff: date,
    ) -> tuple[TrendDNA, list[AnomalyEvent]]:
        with self.telemetry.time("trend_dna_uncached"):
            return build_trend_dna(
                self.artists[artist_id],
                self.rows[(artist_id,)],
                self.dataset.summary.provenance,
                cutoff,
                window,
            )

    def _calculate_score(
        self,
        dataset_id: str,
        feature_version: str,
        scoring_version: str,
        artist_id: str,
        window: AnalysisWindow,
        cutoff: date,
    ) -> BreakoutProfile:
        with self.telemetry.time("breakout_uncached"):
            trend, _ = self._trend(dataset_id, feature_version, artist_id, window, cutoff)
            return score_trend(trend, self.dataset.summary.provenance, self.config)

    def cache_summary(self) -> dict[str, CacheSummary]:
        snapshots = {}
        for name, info in (
            ("trend_dna", self._trend.cache_info()),
            ("breakout", self._score.cache_info()),
        ):
            total = info.hits + info.misses
            snapshots[name] = CacheSummary(
                hits=info.hits,
                misses=info.misses,
                hit_rate=info.hits / total if total else None,
                entries=info.currsize,
                capacity=info.maxsize,
            )
        return snapshots
