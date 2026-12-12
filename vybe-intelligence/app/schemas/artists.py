from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

ArtistId = Annotated[str, Field(pattern=r"^vybe-[0-9]{3}$")]


class DatasetRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Provenance(DatasetRecord):
    source: Literal["synthetic"] = "synthetic"
    dataset_id: str
    generator_version: str
    description: str


class Artist(DatasetRecord):
    artist_id: ArtistId
    name: str
    genre: str
    country: str


class Observation(DatasetRecord):
    artist_id: ArtistId
    date: date
    streams: Annotated[int, Field(ge=0)]
    listeners: Annotated[int, Field(ge=0)]
    saves: Annotated[int, Field(ge=0)]


class DatasetSummary(DatasetRecord):
    provenance: Provenance
    artist_count: int
    observation_count: int
    days_per_artist: int
    profile_count: int
    start_date: date
    end_date: date


class ArtistProfile(DatasetRecord):
    provenance: Provenance
    artist: Artist


class Page[T](DatasetRecord):
    provenance: Provenance
    items: list[T]
    total: int
    limit: int
    offset: int


class ErrorResponse(DatasetRecord):
    detail: str


class ArtistExport(DatasetRecord):
    provenance: Provenance
    artists: list[Artist]
