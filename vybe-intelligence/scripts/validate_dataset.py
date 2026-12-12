import argparse
import sys
from pathlib import Path

import polars as pl

from app.dataset import validate_dataset


def main() -> int:
    """Validate dataset structure, integrity, public records, and private labels."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/synthetic"))
    args = parser.parse_args()
    try:
        dataset = validate_dataset(args.data_dir)
    except (OSError, ValueError, pl.exceptions.PolarsError) as error:
        print(f"Dataset validation failed: {error}", file=sys.stderr)
        return 1
    print(dataset.summary.model_dump_json(indent=2))
    print(
        "Validated artifact hashes, unique IDs, continuous dates, metrics, and evaluation labels."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
