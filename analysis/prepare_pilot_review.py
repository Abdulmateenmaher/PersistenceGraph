"""CLI entrypoint to generate Table C9 pilot manual review forms (Stage 5).

The inventory JSON input is produced by ``analysis.build_pilot_inventory``
(``scripts\\build-pilot-inventory.ps1``) and validated strictly by
``analysis.persistence_graph.pilot_inventory.load_inventory_records``:
missing/unknown fields, non-boolean flags, unsafe paths, and duplicate
normalized paths are rejected before any review package is written.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .persistence_graph.pilot_inventory import (
    PilotInventoryError,
    load_inventory_records,
)
from .persistence_graph.pilot_review import (
    DEFAULT_PER_GROUP_LIMIT,
    write_pilot_review_package,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate blank Table C9 pilot manual review package."
    )
    parser.add_argument("--inventory", required=True, type=Path, help="Input inventory JSON file.")
    parser.add_argument("--output", required=True, type=Path, help="Output directory (must be empty).")
    parser.add_argument(
        "--per-group",
        type=int,
        default=DEFAULT_PER_GROUP_LIMIT,
        help="Maximum files selected per group (default: 4).",
    )
    parser.add_argument("--source-commit", default=None, help="Pinned source Git commit SHA.")
    args = parser.parse_args(argv)

    try:
        records = load_inventory_records(args.inventory)
        manifest = write_pilot_review_package(
            records,
            args.output,
            per_group_limit=args.per_group,
            source_commit=args.source_commit,
        )
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}")
        return 2
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
