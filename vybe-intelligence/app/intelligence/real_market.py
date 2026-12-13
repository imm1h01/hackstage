"""Compare verified niche artists with an observed, genre-labelled benchmark."""

from collections import Counter

from app.data.niche_catalog import NicheCatalog, fold
from app.data.niche_sources import COUNTRY_REGION
from app.data.popular_charts import PopularCharts, genre_key
from app.schemas.niche import NicheArtist
from app.schemas.real_market import (
    MarketBenchmark,
    NicheMarketFit,
    PopularArtist,
    PopularGenre,
    RealMarketOpportunities,
    RealMarketTrends,
    RealNicheMarketFit,
)

MINIMUM_LOCAL_ARTISTS = 5


class RealMarket:
    def __init__(self, charts: PopularCharts, niche: NicheCatalog | None) -> None:
        self.charts = charts
        self.niche = niche

    def benchmark(
        self, country: str | None, region: str | None
    ) -> tuple[MarketBenchmark, list[PopularArtist]]:
        snapshot, artists = self.charts.snapshot()
        region_name = next(
            (name for name in set(COUNTRY_REGION.values()) if fold(name) == fold(region or "")),
            None,
        )
        selected = artists
        scope, origin_country, origin_region = "global", None, None
        reason = snapshot.reason
        if artists and country:
            local = [row for row in artists if row.country == country]
            if (
                sum(bool(row.genres) and row.listen_count > 0 for row in local)
                >= MINIMUM_LOCAL_ARTISTS
            ):
                scope, origin_country, selected = "country", country, local
            else:
                reason = "insufficient_country_genre_coverage"
        sought_region = region_name or COUNTRY_REGION.get(country or "")
        if artists and scope == "global" and sought_region:
            regional = [
                row for row in artists if COUNTRY_REGION.get(row.country or "") == sought_region
            ]
            if (
                sum(bool(row.genres) and row.listen_count > 0 for row in regional)
                >= MINIMUM_LOCAL_ARTISTS
            ):
                scope, origin_region, selected = "region", sought_region, regional
            else:
                reason = "insufficient_region_genre_coverage"
        return snapshot.model_copy(
            update={
                "market": country,
                "requested_region": region_name,
                "reason": reason,
                "benchmark_scope": scope,
                "benchmark_country": origin_country,
                "benchmark_region": origin_region,
                "benchmark_size": len(selected),
                "tagged_artist_count": sum(bool(row.genres) for row in selected),
                "tagged_listen_count": sum(row.listen_count for row in selected if row.genres),
            }
        ), selected

    def trends(self, country: str | None, region: str | None, limit: int) -> RealMarketTrends:
        benchmark, rows = self.benchmark(country, region)
        listens: Counter[str] = Counter()
        artists: Counter[str] = Counter()
        names = {}
        for row in rows:
            for name in row.genres:
                key = genre_key(name)
                names.setdefault(key, name)
                listens[key] += row.listen_count
                artists[key] += 1
        return RealMarketTrends(
            **benchmark.model_dump(),
            artists=rows[:limit],
            genres=[
                PopularGenre(name=names[key], artist_count=artists[key], listen_count=listens[key])
                for key in sorted(names, key=lambda key: (-listens[key], key))[:limit]
            ],
        )

    def opportunities(
        self,
        *,
        country: str | None,
        region: str | None,
        artist_country: str | None,
        artist_region: str | None,
        limit: int,
        offset: int,
    ) -> RealMarketOpportunities:
        benchmark, artists = self.benchmark(country, region)
        index = build_index(artists)
        rows = (
            [
                score(row, benchmark, index)
                for row in self.niche.records()
                if (
                    (not artist_country or row.artist.country == artist_country)
                    and (not artist_region or fold(row.region) == fold(artist_region))
                )
            ]
            if self.niche
            else []
        )
        rows.sort(
            key=lambda row: (
                row.score is None,
                -(row.score or 0),
                fold(row.artist.name),
                row.artist.artist_id,
            )
        )
        return RealMarketOpportunities(
            **benchmark.model_dump(),
            total=len(rows),
            evaluated_count=sum(row.score is not None for row in rows),
            matched_count=sum(bool(row.matched_genres) for row in rows),
            next_offset=offset + limit if offset + limit < len(rows) else None,
            items=rows[offset : offset + limit],
        )

    def artist(
        self, identifier: str, country: str | None, region: str | None
    ) -> RealNicheMarketFit | None:
        if not self.niche or not (row := self.niche.find(identifier)):
            return None
        benchmark, artists = self.benchmark(country, region)
        return RealNicheMarketFit(
            **benchmark.model_dump(), item=score(row, benchmark, build_index(artists))
        )


def build_index(artists: list[PopularArtist]) -> dict[str, list[PopularArtist]]:
    index: dict[str, list[PopularArtist]] = {}
    for row in artists:
        for name in row.genres:
            index.setdefault(genre_key(name), []).append(row)
    return index


def score(
    row: NicheArtist, benchmark: MarketBenchmark, index: dict[str, list[PopularArtist]]
) -> NicheMarketFit:
    genres = list(dict.fromkeys([*row.genres, *([row.artist.genre] if row.artist.genre else [])]))
    matched = [name for name in genres if genre_key(name) in index]
    artists = {artist.rank: artist for name in matched for artist in index[genre_key(name)]}
    listens = sum(artist.listen_count for artist in artists.values())
    reason = (
        "listening_chart_unavailable"
        if benchmark.status == "unavailable"
        else "artist_genre_evidence_unavailable"
        if not genres
        else "benchmark_genre_evidence_unavailable"
        if not benchmark.tagged_listen_count
        else "no_matching_benchmark_genres"
        if not matched
        else None
    )
    value = (
        round(100 * listens / benchmark.tagged_listen_count, 2)
        if reason in (None, "no_matching_benchmark_genres")
        else None
    )
    return NicheMarketFit(
        artist=row.artist,
        genres=genres,
        matched_genres=matched,
        score=value,
        reason=reason,
        matching_artist_count=len(artists),
        matching_listen_count=listens,
        visibility=row.visibility,
        observed_growth=row.observed_growth,
        platform_count=sum(link is not None for link in row.platforms.values()),
        release_count=sum(release.music_verified for release in row.releases),
    )
