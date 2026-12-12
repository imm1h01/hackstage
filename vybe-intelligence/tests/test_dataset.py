from datetime import date
from pathlib import Path

import polars as pl
import pytest

from app.dataset import Manifest, validate_dataset
from scripts.generate_dataset import DEFAULT_SEED, DEFAULT_START, generate_dataset
from scripts.generate_integration_kit import ROOT


def test_generated_dataset_matches_committed_snapshot(tmp_path: Path) -> None:
    generated = tmp_path / "generated"
    generate_dataset(generated, DEFAULT_SEED, DEFAULT_START)
    committed = ROOT / "data/synthetic"
    expected = validate_dataset(committed)
    actual = validate_dataset(generated)
    assert actual.summary == expected.summary
    assert actual.artists == expected.artists
    assert actual.metrics.equals(expected.metrics)
    assert pl.read_parquet(generated / "evaluation.parquet").equals(
        pl.read_parquet(committed / "evaluation.parquet")
    )
    assert actual.summary.start_date == date(2025, 1, 1)
    assert actual.summary.end_date == date(2025, 6, 29)

    with pytest.raises(FileExistsError):
        generate_dataset(generated, DEFAULT_SEED, DEFAULT_START)


def test_validate_rejects_modified_artifact(tmp_path: Path) -> None:
    directory = tmp_path / "sample"
    generate_dataset(directory, DEFAULT_SEED, DEFAULT_START)
    manifest_path = directory / "manifest.json"
    manifest = Manifest.model_validate_json(manifest_path.read_bytes())
    assert set(manifest.sha256) == {"artists.json", "metrics.parquet", "evaluation.parquet"}
    (directory / "artists.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="Checksum mismatch"):
        validate_dataset(directory)
