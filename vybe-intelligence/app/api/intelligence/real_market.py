from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.intelligence.real_market import RealMarket
from app.schemas.real_market import RealMarketOpportunities, RealMarketTrends, RealNicheMarketFit
from vybe_collector.contract import DiscoveredArtistId

Country = Annotated[str, Query(pattern=r"^[a-zA-Z]{2}$")]
Region = Annotated[str, Query(min_length=2, max_length=50)]
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0)]


# The VYBE app compares niche artists with the Apple Music and Deezer charts it collects.
# These ListenBrainz routes stay for existing API clients and are marked deprecated in OpenAPI.
DEPRECATED = (
    "Deprecated. The VYBE app now measures chart fit against the Apple Music and Deezer "
    "charts it collects, with VYBE genre categories. This route keeps the ListenBrainz "
    "community benchmark for existing clients."
)


def create_real_market_router(market: RealMarket) -> APIRouter:
    router = APIRouter(prefix="/market")

    @router.get("/trends", deprecated=True, description=DEPRECATED)
    def trends(
        country: Country | None = None, region: Region | None = None, limit: Limit = 20
    ) -> RealMarketTrends:
        return market.trends(country.upper() if country else None, region, limit)

    @router.get("/opportunities", deprecated=True, description=DEPRECATED)
    def opportunities(
        country: Country | None = None,
        region: Region | None = None,
        artist_country: Country | None = None,
        artist_region: Region | None = None,
        limit: Limit = 24,
        offset: Offset = 0,
    ) -> RealMarketOpportunities:
        return market.opportunities(
            country=country.upper() if country else None,
            region=region,
            artist_country=artist_country.upper() if artist_country else None,
            artist_region=artist_region,
            limit=limit,
            offset=offset,
        )

    @router.get("/niche/{artist_id}", deprecated=True, description=DEPRECATED)
    def niche_fit(
        artist_id: DiscoveredArtistId, country: Country | None = None, region: Region | None = None
    ) -> RealNicheMarketFit:
        fit = market.artist(artist_id, country.upper() if country else None, region)
        if not fit:
            raise HTTPException(404, "Verified niche artist not found")
        return fit

    return router
