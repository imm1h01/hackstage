# ruff: noqa: ANN001, ANN201
"""Collector contract tests, carried over from the standalone collector delivery."""

import json
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import pytest

from vybe_collector.__main__ import main
from vybe_collector.contract import DEFINITIONS, ImportSpec
from vybe_collector.coverage import ets_check, report_for
from vybe_collector.export import export_dataset, load_real_dataset
from vybe_collector.importer import collect


@pytest.fixture
def spec(tmp_path: Path) -> dict:
    # Parser fixtures only. Provider IDs and values here are never collected data.
    (tmp_path / "source.csv").write_text(
        "Date,Streams,Listeners,Saves\n2025-01-03,9,,\n2025-01-01,0,0,0\n"
        "2025-01-04,NA,,\n2025-01-05,20,10,3\n",
        encoding="utf-8-sig",
    )
    return {
        "collected_at": "2025-01-07T12:00:00Z",
        "period": {"start": "2025-01-01", "end": "2025-01-06"},
        "artists": {
            "a": {
                "name": "Parser fixture",
                "anchor": "label_fixture",
                "identities": {"label_fixture": "record-42"},
            }
        },
        "sources": {
            "label": {
                "kind": "label_csv",
                "original_provider": "Test fixture",
                "timezone": "Europe/Bucharest",
                "channel": "spotify",
                "scope": "all markets, artist catalog",
                "permission": {
                    "reference": "fixture",
                    "retention_terms": "temporary test files",
                    "storage": True,
                    "handoff": False,
                    "descriptive": True,
                    "forecasting": True,
                    "model_training": False,
                },
            }
        },
        "inputs": [
            {
                "file": "source.csv",
                "source": "label",
                "artist": "a",
                "date_column": "Date",
                "missing_tokens": ["NA"],
                "metrics": {
                    metric: {"column": metric.title(), "definition": definition}
                    for metric, definition in DEFINITIONS.items()
                },
            }
        ],
    }


def build(spec: dict, directory: Path):
    return collect(ImportSpec.model_validate_json(json.dumps(spec)), directory)


def test_stable_ids_and_duplicate_names(spec, tmp_path):
    first = build(spec, tmp_path).artists[0]
    other = deepcopy(spec["artists"]["a"])
    other["identities"]["label_fixture"] = "record-43"
    spec["artists"]["b"] = other
    entry = deepcopy(spec["inputs"][0])
    entry.update(artist="b", file="other.csv")
    spec["inputs"].append(entry)
    (tmp_path / "other.csv").write_bytes((tmp_path / "source.csv").read_bytes())
    catalog = {item.artist_id: item for item in build(spec, tmp_path).artists}
    assert len(catalog) == 2
    assert catalog[first.artist_id].name == first.name
    spec["artists"]["a"].update(name="Renamed", aliases=["Parser fixture"])
    assert first.artist_id in {item.artist_id for item in build(spec, tmp_path).artists}
    for identity in spec["artists"].values():
        identity["identities"]["musicbrainz"] = "10000000-0000-0000-0000-000000000000"
    with pytest.raises(ValueError, match="provider identity appears"):
        build(spec, tmp_path)


@pytest.mark.parametrize(
    ("row", "error"),
    [
        ("2025-01-03,4,3,2", "duplicate artist-date"),
        ("2025-01-1,4,3,2", "ISO calendar date"),
        ("2025-02-31,4,3,2", "day is out of range"),
        ("2025-01-07,4,3,2", "outside the declared period"),
        ("2025-01-02,-1,3,2", "unsigned"),
        ("2025-01-02,inf,3,2", "unsigned"),
        ("2025-01-02,NaN,3,2", "unsigned"),
        ("2025-01-02,1.0,3,2", "unsigned"),
        ("2025-01-02,9223372036854775808,3,2", "Int64"),
        ("2025-01-02,4,3", "column count"),
    ],
)
def test_malformed_observations(spec, tmp_path, row, error):
    with (tmp_path / "source.csv").open("a", encoding="utf-8") as file:
        file.write(row + "\n")
    with pytest.raises(ValueError, match=error):
        build(spec, tmp_path)


def test_scope_and_metric_definitions(spec, tmp_path):
    spec["inputs"][0]["metrics"]["listeners"]["definition"] = "rolling_monthly_listeners"
    with pytest.raises(ValueError, match="daily_artist_unique_listener_count"):
        build(spec, tmp_path)
    spec["inputs"][0]["metrics"]["listeners"]["definition"] = DEFINITIONS["listeners"]
    spec["sources"]["label"]["kind"] = "spotify_for_artists_csv"
    with pytest.raises(ValueError, match="use UTC"):
        build(spec, tmp_path)
    spec["sources"]["label"]["timezone"] = "UTC"
    assert build(spec, tmp_path).metrics.height == 3


def test_permissions_and_local_collection_date(spec, tmp_path):
    permission = spec["sources"]["label"]["permission"]
    permission["storage"] = False
    with pytest.raises(ValueError, match="storage permission"):
        build(spec, tmp_path)
    permission.update(storage=True, retain_until="2025-01-08")
    with pytest.raises(ValueError, match="expired"):
        build(spec, tmp_path)
    del permission["retain_until"]
    spec["collected_at"] = "2025-01-05T22:00:00Z"
    with pytest.raises(ValueError, match="local collection day"):
        build(spec, tmp_path)


def test_missing_values_and_real_adapter(spec, tmp_path):
    collection = build(spec, tmp_path)
    assert collection.metrics.select("date", "streams", "listeners", "saves").rows() == [
        (date(2025, 1, 1), 0, 0, 0),
        (date(2025, 1, 3), 9, None, None),
        (date(2025, 1, 5), 20, 10, 3),
    ]
    folder = tmp_path / "bundle"
    manifest = export_dataset(collection, folder)
    real = load_real_dataset(folder)
    artist = real.artists[0]
    report = real.coverage["artists"][0]
    assert manifest.summary.observation_count == 3
    assert report["missing_dates"] == ["2025-01-02", "2025-01-04", "2025-01-06"]
    assert report["metrics"]["listeners"]["observed"] == 2
    assert report["metrics"]["listeners"]["source"] == "label"
    assert report["metrics"]["listeners"]["derived"] == 0
    history = real.history(artist.artist_id, ("listeners",), use="descriptive")
    assert history["listeners"].to_list() == [0, None, 10]
    with pytest.raises(ValueError, match="does not authorize model_training"):
        real.history(artist.artist_id, ("listeners",), use="model_training")
    with pytest.raises(ValueError, match="handoff is not authorized"):
        real.require_handoff_permission()
    assert report["forecasting"]["streams"]["ets_history_sufficient"] is False
    assert report["forecasting"]["streams"]["forecasting_authorized_for_target"] is True
    assert manifest.provenance.files[0].rows_read == 4
    assert len(manifest.provenance.files[0].input_sha256) == 64


def test_multiple_sources_and_constraint_violation(spec, tmp_path):
    mapping = spec["inputs"][0]["metrics"]
    saves = mapping.pop("saves")
    spec["sources"]["analytics"] = deepcopy(spec["sources"]["label"])
    spec["sources"]["analytics"]["original_provider"] = "Second fixture"
    spec["inputs"].append(
        {
            "file": "saves.csv",
            "source": "analytics",
            "artist": "a",
            "date_column": "date",
            "metrics": {"saves": saves},
        }
    )
    (tmp_path / "saves.csv").write_text("date,Saves\n2025-01-05,11\n", encoding="utf-8")
    report = report_for(build(spec, tmp_path))["artists"][0]
    assert report["metrics"]["saves"]["original_provider"] == "Second fixture"
    assert report["cross_metric_relationship_violations"]["saves_greater_than_listeners"] == [
        "2025-01-05"
    ]
    spec["sources"]["analytics"]["scope"] = "a single territory"
    with pytest.raises(ValueError, match="scope or calendar differs"):
        build(spec, tmp_path)
    spec["sources"]["analytics"]["scope"] = spec["sources"]["label"]["scope"]
    spec["inputs"][0]["metrics"]["saves"] = saves
    with pytest.raises(ValueError, match="repeated metric"):
        build(spec, tmp_path)


def test_repeatable_checksums_and_tamper_detection(spec, tmp_path):
    collection = build(spec, tmp_path)
    first, second = tmp_path / "first", tmp_path / "second"
    assert export_dataset(collection, first) == export_dataset(collection, second)
    for path in first.iterdir():
        assert path.read_bytes() == (second / path.name).read_bytes()
    with pytest.raises(ValueError, match="new real-data directory"):
        export_dataset(collection, first)
    with pytest.raises(ValueError, match="new real-data directory"):
        export_dataset(collection, tmp_path / "synthetic" / "new")
    (second / "artists.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch: artists.json"):
        load_real_dataset(second)


def test_upstream_parquet_schema(spec, tmp_path):
    folder = tmp_path / "bundle"
    export_dataset(build(spec, tmp_path), folder)
    expected = pl.Schema(
        {
            "artist_id": pl.String,
            "date": pl.Date,
            "streams": pl.Int64,
            "listeners": pl.Int64,
            "saves": pl.Int64,
        }
    )
    upstream = Path(".reference/vybe-intelligence/data/synthetic/metrics.parquet")
    if upstream.is_file():
        assert pl.read_parquet_schema(upstream) == expected
    assert pl.read_parquet_schema(folder / "metrics.parquet") == expected
    assert not (folder / "evaluation.parquet").exists()


def test_cli(spec, tmp_path, capsys):
    path = tmp_path / "input.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "bundle"
    assert main(["import-csv", "--spec", str(path), "--output", str(out)]) == 0
    assert "3 observed artist-days" in capsys.readouterr().out
    assert main(["validate", "--dataset", str(out)]) == 0
    assert main(["validate", "--dataset", str(out), "--for-handoff"]) == 1
    assert "handoff is not authorized" in capsys.readouterr().err


def test_ets_history_thresholds():
    assert ets_check(list(range(28))) == []
    assert ets_check(list(range(27))) == ["insufficient_history"]
    assert ets_check([0] * 28) == ["constant_series"]
    assert ets_check([*range(27), None]) == ["latest_observation_missing"]
    assert ets_check([0, None, None, None, *range(24)]) == ["too_many_missing_observations"]


def test_complete_history_reports_coverage_and_server_requirements(spec, tmp_path):
    start = date(2025, 1, 1)
    spec["period"]["end"] = (start + timedelta(days=179)).isoformat()
    spec["collected_at"] = "2025-07-01T12:00:00Z"
    permission = spec["sources"]["label"]["permission"]
    permission.update(handoff=True, model_training=True)
    rows = ["Date,Streams,Listeners,Saves"]
    for day in range(180):
        rows.append(f"{start + timedelta(days=day)},{100 + day},{80 + day},5")
    (tmp_path / "source.csv").write_text("\n".join(rows), encoding="utf-8")
    folder = tmp_path / "bundle"
    export_dataset(build(spec, tmp_path), folder)
    dataset = load_real_dataset(folder)
    dataset.require_handoff_permission()
    report = dataset.coverage["artists"][0]
    streams = report["forecasting"]["streams"]
    assert report["observed_day_target_met"]
    assert streams["local_forecasting_eligible"]
    assert streams["xgboost_input_coverage_precheck_passed"]
    assert streams["xgboost_model_training_authorized_for_full_context"]
    assert not streams["xgboost_feature_construction_verified"]
    assert not streams["xgboost_serving_eligible"]
