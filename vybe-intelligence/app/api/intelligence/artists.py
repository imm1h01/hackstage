from datetime import date
from typing import Annotated

import polars as pl
from fastapi import APIRouter, HTTPException, Query, Response

from app.dataset import Dataset, history_records
from app.schemas.artists import (
    Artist,
    ArtistExport,
    ArtistId,
    ArtistProfile,
    DatasetSummary,
    ErrorResponse,
    Observation,
    Page,
)

Limit = Annotated[int, Query(ge=1, le=180)]
Offset = Annotated[int, Query(ge=0)]

NOT_FOUND = {404: {"description": "Artist ID not found", "model": ErrorResponse}}


def create_artist_router(dataset: Dataset | None) -> APIRouter:
    """Expose the public dataset snapshot and its provenance."""
    router = APIRouter(
        tags=["Synthetic dataset"],
        responses={
            503: {"description": "Synthetic dataset is not configured", "model": ErrorResponse}
        },
    )
    by_id = {artist.artist_id: artist for artist in dataset.artists} if dataset else {}

    def require_dataset() -> Dataset:
        if dataset is None:
            raise HTTPException(503, "Synthetic dataset is not configured")
        return dataset

    def find_artist(artist_id: str) -> Artist:
        artist = by_id.get(artist_id)
        if artist is None:
            raise HTTPException(404, "Artist not found")
        return artist

    @router.get("/artists", summary="List synthetic artists")
    def list_artists(
        limit: Limit = 25,
        offset: Offset = 0,
        genre: Annotated[str | None, Query(description="Exact genre, case-insensitive")] = None,
        country: Annotated[str | None, Query(description="Two-letter country code")] = None,
        q: Annotated[
            str | None, Query(description="Case-insensitive artist name substring")
        ] = None,
    ) -> Page[Artist]:
        data = require_dataset()
        items = [
            artist
            for artist in data.artists
            if (genre is None or artist.genre.casefold() == genre.casefold())
            and (country is None or artist.country.casefold() == country.casefold())
            and (q is None or q.casefold() in artist.name.casefold())
        ]
        return Page[Artist](
            provenance=data.summary.provenance,
            items=items[offset : offset + limit],
            total=len(items),
            limit=limit,
            offset=offset,
        )

    @router.get("/artists/{artist_id}", responses=NOT_FOUND, summary="Get a synthetic artist")
    def artist_profile(artist_id: ArtistId) -> ArtistProfile:
        data = require_dataset()
        return ArtistProfile(provenance=data.summary.provenance, artist=find_artist(artist_id))

    @router.get(
        "/artists/{artist_id}/history",
        summary="Get daily synthetic metrics",
        responses={
            **NOT_FOUND,
            400: {"description": "Inverted date range", "model": ErrorResponse},
        },
    )
    def artist_history(
        artist_id: ArtistId,
        limit: Limit = 30,
        offset: Offset = 0,
        start_date: Annotated[date | None, Query(description="Inclusive first date")] = None,
        end_date: Annotated[date | None, Query(description="Inclusive last date")] = None,
    ) -> Page[Observation]:
        data = require_dataset()
        find_artist(artist_id)
        if start_date and end_date and start_date > end_date:
            raise HTTPException(400, "start_date must be on or before end_date")

        rows = data.metrics.filter(pl.col("artist_id") == artist_id)
        if start_date:
            rows = rows.filter(pl.col("date") >= start_date)
        if end_date:
            rows = rows.filter(pl.col("date") <= end_date)
        return Page[Observation](
            provenance=data.summary.provenance,
            items=history_records(rows.slice(offset, limit)),
            total=rows.height,
            limit=limit,
            offset=offset,
        )

    @router.get("/dataset/summary", summary="Get synthetic dataset summary and provenance")
    def dataset_summary() -> DatasetSummary:
        return require_dataset().summary

    @router.get("/exports/artists.json", summary="Download the synthetic artist roster")
    def export_artists() -> ArtistExport:
        data = require_dataset()
        return ArtistExport(provenance=data.summary.provenance, artists=list(data.artists))

    @router.get(
        "/exports/metrics.csv",
        summary="Download synthetic daily metrics as CSV",
        response_class=Response,
        responses={
            200: {
                "description": "Public observations with provenance columns on every row",
                "content": {"text/csv": {"schema": {"type": "string"}}},
            }
        },
    )
    def export_metrics() -> Response:
        data = require_dataset()
        provenance = data.summary.provenance
        rows = data.metrics.with_columns(
            pl.lit(provenance.source).alias("source"),
            pl.lit(provenance.dataset_id).alias("dataset_id"),
            pl.lit(provenance.generator_version).alias("generator_version"),
        )
        return Response(
            rows.write_csv(date_format="%Y-%m-%d"),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="metrics.csv"'},
        )

    return router
