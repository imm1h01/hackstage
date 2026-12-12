import re
from datetime import date
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import polars as pl
from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

UPSTREAM_COMMIT = "4583f190b250d4c7ebdc666fde9deca6ac24482d"
SCHEMA_VERSION = "vybe-real-artists-1"
MAX_COUNT = 2**63 - 1
type Metric = Literal["streams", "listeners", "saves"]
type Use = Literal["descriptive", "forecasting", "model_training"]
DEFINITIONS: dict[Metric, str] = {
    "streams": "daily_artist_stream_count",
    "listeners": "daily_artist_unique_listener_count",
    "saves": "daily_artist_saves_within_listener_exposure_count",
}
METRIC_SCHEMA = {
    "artist_id": pl.String,
    "date": pl.Date,
    "streams": pl.Int64,
    "listeners": pl.Int64,
    "saves": pl.Int64,
}

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]*$")]
RealArtistId = Annotated[str, StringConstraints(pattern=r"^vybe-real-[0-9a-f]{32}$")]
DiscoveredArtistId = Annotated[
    str,
    StringConstraints(pattern=r"^vybe-real-(?:[0-9a-f]{32}|mb-[0-9a-f]{32}|wd-Q[1-9][0-9]{0,15})$"),
]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def parse_date(value: object) -> date:
    if type(value) is date:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("use an ISO calendar date (YYYY-MM-DD)")
    return date.fromisoformat(value)


CalendarDate = Annotated[date, BeforeValidator(parse_date)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Permission(Record):
    reference: Text
    retention_terms: Text
    retain_until: CalendarDate | None = None  # Inclusive UTC date.
    storage: bool
    handoff: bool
    descriptive: bool
    forecasting: bool
    model_training: bool

    def permits(self, use: Use) -> bool:
        return getattr(self, use)


class Source(Record):
    kind: Literal["label_csv", "spotify_for_artists_csv", "authorized_analytics_csv"]
    original_provider: Text
    permission: Permission
    timezone: Text
    channel: Key
    scope: Text

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as error:
            raise ValueError("use an IANA source timezone") from error
        return value

    @model_validator(mode="after")
    def spotify_calendar(self) -> "Source":
        if self.kind == "spotify_for_artists_csv" and (
            self.timezone != "UTC" or self.channel != "spotify"
        ):
            raise ValueError("Spotify for Artists timelines use UTC and the spotify channel")
        return self


class ArtistIdentity(Record):
    name: Text
    genre: Text | None = None
    country: Text | None = None
    aliases: list[Text] = Field(default_factory=list)
    identities: dict[Key, Text]
    anchor: Key

    @field_validator("identities")
    @classmethod
    def canonical_ids(cls, identities: dict[str, str]) -> dict[str, str]:
        for provider, pattern in (
            ("spotify", r"[A-Za-z0-9]{22}"),
            ("youtube", r"UC[A-Za-z0-9_-]{22}"),
            ("chartmetric", r"[1-9][0-9]*"),
        ):
            if provider in identities and not re.fullmatch(pattern, identities[provider]):
                raise ValueError(f"{provider} must be a canonical provider identifier")
        for provider in ("musicbrainz", "soundcharts"):
            if provider in identities:
                try:
                    identities[provider] = str(UUID(identities[provider]))
                except ValueError as error:
                    raise ValueError(f"{provider} must be a UUID") from error
        return identities

    @model_validator(mode="after")
    def anchor_exists(self) -> "ArtistIdentity":
        if self.anchor not in self.identities:
            raise ValueError("anchor must refer to a verified provider identifier")
        return self

    def stable_id(self) -> str:
        anchor = self.identities[self.anchor]
        identity = uuid5(NAMESPACE_URL, f"https://vybe.local/real-artists/{self.anchor}/{anchor}")
        return f"vybe-real-{identity.hex}"


class Artist(ArtistIdentity):
    artist_id: RealArtistId

    @model_validator(mode="after")
    def consistent_id(self) -> "Artist":
        if self.artist_id != self.stable_id():
            raise ValueError("artist_id does not match the stable anchor")
        return self


class MetricInput(Record):
    column: Text
    definition: Text


class CsvInput(Record):
    file: Text
    source: Key
    artist: Key
    date_column: Text
    metrics: dict[Metric, MetricInput] = Field(min_length=1)
    missing_tokens: list[Text] = Field(default_factory=list)

    @model_validator(mode="after")
    def compatible_mapping(self) -> "CsvInput":
        columns = [self.date_column, *(item.column for item in self.metrics.values())]
        if len(set(columns)) != len(columns):
            raise ValueError("a CSV column can be used only once")
        for metric, item in self.metrics.items():
            if item.definition != DEFINITIONS[metric]:
                raise ValueError(f"{metric} requires definition {DEFINITIONS[metric]}")
        if any(re.fullmatch(r"[0-9]+", token) for token in self.missing_tokens):
            raise ValueError("a count cannot serve as a missing token")
        return self


class Period(Record):
    start: CalendarDate
    end: CalendarDate

    @model_validator(mode="after")
    def chronological(self) -> "Period":
        if self.start > self.end:
            raise ValueError("observation period end precedes start")
        return self


class ImportSpec(Record):
    collected_at: AwareDatetime
    period: Period
    artists: dict[Key, ArtistIdentity] = Field(min_length=1)
    sources: dict[Key, Source] = Field(min_length=1)
    inputs: list[CsvInput] = Field(min_length=1)


def validate_identity_ownership(artists: list[Artist]) -> None:
    owners: dict[tuple[str, str], str] = {}
    seen = set()
    for artist in artists:
        if artist.artist_id in seen:
            raise ValueError("duplicate artist identity anchor")
        seen.add(artist.artist_id)
        for identity in artist.identities.items():
            if identity in owners:
                raise ValueError(f"provider identity appears on multiple artists: {identity[0]}")
            owners[identity] = artist.artist_id
