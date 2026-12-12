import argparse
import sys
from pathlib import Path

import polars as pl

from .contract import ImportSpec
from .export import export_dataset, load_real_dataset
from .importer import collect


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import authorized daily artist observations.")
    commands = parser.add_subparsers(dest="command", required=True)
    import_csv = commands.add_parser("import-csv", help="import mapped artist-timeline CSVs")
    import_csv.add_argument("--spec", type=Path, required=True)
    import_csv.add_argument("--output", type=Path, default=Path("output/real_artists"))
    validate = commands.add_parser("validate", help="verify real dataset integrity and coverage")
    validate.add_argument("--dataset", type=Path, default=Path("output/real_artists"))
    validate.add_argument("--for-handoff", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "import-csv":
            spec = ImportSpec.model_validate_json(args.spec.read_bytes())
            manifest = export_dataset(collect(spec, args.spec.resolve().parent), args.output)
        else:
            dataset = load_real_dataset(args.dataset)
            if args.for_handoff:
                dataset.require_handoff_permission()
            manifest = dataset.manifest
    except (OSError, ValueError, KeyError, pl.exceptions.PolarsError) as error:
        print(f"Collector failed: {error}", file=sys.stderr)
        return 1
    print(
        f"{manifest.dataset_id} ({manifest.summary.artist_count} artists, "
        f"{manifest.summary.observation_count} observed artist-days)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
