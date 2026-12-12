import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl
from pydantic import AwareDatetime

from .contract import (
    DEFINITIONS,
    MAX_COUNT,
    METRIC_SCHEMA,
    Artist,
    CsvInput,
    Digest,
    ImportSpec,
    Key,
    Metric,
    Period,
    RealArtistId,
    Record,
    Source,
    parse_date,
    validate_identity_ownership,
)


class ImportFile(Record):
    artist_id: RealArtistId
    source: Key
    input_sha256: Digest
    date_column: str
    metric_columns: dict[Metric, str]
    missing_tokens: list[str]
    rows_read: int


class Provenance(Record):
    collected_at: AwareDatetime
    expected_period: Period
    sources: dict[Key, Source]
    files: list[ImportFile]

    def metric_sources(self) -> dict[str, dict[Metric, str]]:
        mapping: dict[str, dict[Metric, str]] = {}
        scopes: dict[str, tuple[str, str, str]] = {}
        for item in self.files:
            source = self.sources[item.source]
            scope = (source.channel, source.scope, source.timezone)
            if scopes.setdefault(item.artist_id, scope) != scope:
                raise ValueError(f"{item.artist_id}: input channel, scope or calendar differs")
            metrics = mapping.setdefault(item.artist_id, {})
            if metrics.keys() & item.metric_columns.keys():
                raise ValueError(f"{item.artist_id}: repeated metric mapping across inputs")
            metrics.update(dict.fromkeys(item.metric_columns, item.source))
        return mapping

    def check_storage(self) -> None:
        today = datetime.now(UTC).date()
        collected = self.collected_at.astimezone(UTC).date()
        for source_id, source in self.sources.items():
            permission = source.permission
            if not permission.storage:
                raise ValueError(f"{source_id}: storage permission is required")
            if permission.retain_until and permission.retain_until < max(today, collected):
                raise ValueError(f"{source_id}: retention permission has expired")


@dataclass(frozen=True)
class Collection:
    artists: tuple[Artist, ...]
    metrics: pl.DataFrame
    provenance: Provenance


def parse_count(value: str, missing_tokens: set[str]) -> int | None:
    value = value.strip()
    if not value or value in missing_tokens:
        return None
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError("expected an unsigned base-10 integer or a declared missing value")
    digits = value.lstrip("0") or "0"
    if len(digits) > 19 or int(digits) > MAX_COUNT:
        raise ValueError("count exceeds signed Int64")
    return int(digits)


def read_csv(
    payload: bytes, entry: CsvInput, period: Period, records: dict[date, dict[Metric, int]]
) -> int:
    reader = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), strict=True)
    header = [column.strip() for column in next(reader, [])]
    if not header or any(not column for column in header) or len(set(header)) != len(header):
        raise ValueError("CSV must have unique nonempty column headers")
    columns = {column: index for index, column in enumerate(header)}
    required = {entry.date_column, *(item.column for item in entry.metrics.values())}
    if missing := required - columns.keys():
        raise ValueError(f"CSV headers missing: {', '.join(sorted(missing))}")
    date_column = columns[entry.date_column]
    indices = {metric: columns[item.column] for metric, item in entry.metrics.items()}
    missing_tokens = set(entry.missing_tokens)
    seen = set()
    for row in reader:
        if not row:
            continue
        try:
            if len(row) != len(header):
                raise ValueError("row has a different column count from its header")
            day = parse_date(row[date_column])
            if day in seen:
                raise ValueError("duplicate artist-date within input")
            seen.add(day)
            if not period.start <= day <= period.end:
                raise ValueError("observation date lies outside the declared period")
            values = {}
            for metric, index in indices.items():
                try:
                    value = parse_count(row[index], missing_tokens)
                except ValueError as error:
                    raise ValueError(f"{metric}: {error}") from error
                if value is not None:
                    values[metric] = value
            if values:
                records.setdefault(day, {}).update(values)
        except ValueError as error:
            raise ValueError(f"CSV line {reader.line_num}: {error}") from error
    if not seen:
        raise ValueError("CSV contains no dated records")
    return len(seen)


def collect(spec: ImportSpec, base_dir: Path) -> Collection:
    if spec.collected_at > datetime.now(UTC):
        raise ValueError("collection timestamp cannot be in the future")
    artists = {
        key: Artist(artist_id=identity.stable_id(), **identity.model_dump())
        for key, identity in spec.artists.items()
    }
    validate_identity_ownership(list(artists.values()))
    if {entry.artist for entry in spec.inputs} != artists.keys():
        raise ValueError("each input must refer to a registered artist and vice versa")
    if {entry.source for entry in spec.inputs} != spec.sources.keys():
        raise ValueError("each input must refer to a configured source and vice versa")
    provenance = Provenance(
        collected_at=spec.collected_at.astimezone(UTC),
        expected_period=spec.period,
        sources=spec.sources,
        files=[],
    )
    provenance.check_storage()
    for source_id, source in spec.sources.items():
        if spec.period.end >= spec.collected_at.astimezone(ZoneInfo(source.timezone)).date():
            raise ValueError(f"{source_id}: period must end before the local collection day")

    records: dict[str, dict[date, dict[Metric, int]]] = {}
    seen_paths: set[Path] = set()
    for entry in spec.inputs:
        path = (base_dir / entry.file).resolve()
        if path in seen_paths:
            raise ValueError("each CSV path can be assigned only once")
        seen_paths.add(path)
        artist = artists[entry.artist]
        payload = path.read_bytes()
        item = ImportFile(
            artist_id=artist.artist_id,
            source=entry.source,
            input_sha256=hashlib.sha256(payload).hexdigest(),
            date_column=entry.date_column,
            metric_columns={metric: item.column for metric, item in entry.metrics.items()},
            missing_tokens=sorted(set(entry.missing_tokens)),
            rows_read=0,
        )
        provenance.files.append(item)
        provenance.metric_sources()
        try:
            item.rows_read = read_csv(
                payload, entry, spec.period, records.setdefault(artist.artist_id, {})
            )
        except (ValueError, csv.Error) as error:
            raise ValueError(f"input for {entry.artist} from {entry.source}: {error}") from error
    provenance.files.sort(
        key=lambda item: (item.artist_id, item.source, sorted(item.metric_columns))
    )
    rows = (
        (artist_id, day, *(values.get(metric) for metric in DEFINITIONS))
        for artist_id, daily in records.items()
        for day, values in daily.items()
    )
    metrics = pl.DataFrame(rows, schema=METRIC_SCHEMA, orient="row").sort("artist_id", "date")
    if metrics.is_empty():
        raise ValueError("no observed metric values were found")
    return Collection(
        tuple(sorted(artists.values(), key=lambda artist: artist.artist_id)), metrics, provenance
    )
