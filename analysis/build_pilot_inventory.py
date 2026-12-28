#!/usr/bin/env python3
"""CLI: build the deterministic Table C9 pilot inventory (Stage 5C).

Usage (from the repository root):
  python -m analysis.build_pilot_inventory \
      --source-root "D:\\Research\\Pilot\\modular-monolith-with-ddd" \
      --extraction-dir artifacts/pilot/MyMeetings/20261228_100816/extraction \
      --output-dir artifacts/pilot/MyMeetings/20261228_100816/inventory

Produces ``pilot-inventory.json`` (input for ``analysis.prepare_pilot_review``)
plus ``pilot-inventory-manifest.json`` (provenance). It never reruns
extraction, graph construction, or partitioning, and refuses to overwrite a
non-empty output directory.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .persistence_graph.pilot_inventory import (
    DEFAULT_EXPECTED_COMMIT,
    DEFAULT_SOURCE_REPOSITORY,
    PilotInventoryError,
    build_pilot_inventory,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m analysis.build_pilot_inventory",
        description=(
            "Generate the deterministic pilot inventory (pilot-inventory.json) and its "
            "provenance manifest from a pinned source checkout and existing extraction "
            "artifacts. Output directory must be empty or nonexistent."
        ),
    )
    parser.add_argument("--source-root", required=True, type=Path, help="Pinned pilot source checkout root.")
    parser.add_argument("--extraction-dir", required=True, type=Path, help="Existing Stage 1+2 extraction output directory.")
    parser.add_argument("--output-dir", required=True, type=Path, help="Directory for pilot-inventory.json (must be empty or nonexistent).")
    parser.add_argument("--expected-commit", default=DEFAULT_EXPECTED_COMMIT, help="Pinned source Git commit SHA.")
    parser.add_argument("--source-repository", default=DEFAULT_SOURCE_REPOSITORY, help="Source repository identifier recorded in the manifest.")
    parser.add_argument(
        "--skip-git-validation",
        action="store_true",
        help="Skip git commit/cleanliness validation (synthetic fixtures only; never for the real pilot).",
    )
    args = parser.parse_args(argv)

    try:
        manifest = build_pilot_inventory(
            args.source_root,
            args.extraction_dir,
            args.output_dir,
            expected_commit=args.expected_commit,
            source_repository=args.source_repository,
            skip_git_validation=args.skip_git_validation,
        )
    except PilotInventoryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print("pilot inventory generation completed.")
    print(f"  Source root : {args.source_root}")
    print(f"  Commit      : {manifest['verified_source_commit']} (git: {manifest['git_validation']})")
    print(f"  Output      : {args.output_dir}")
    print(f"  Eligible    : {manifest['total_eligible_source_files']} files")
    print(f"  Exclusions  : {manifest['exclusion_counts'] or '{}'}")
    print(
        "  Groups (available/selected): "
        + ", ".join(
            f"G{g}={manifest['group_counts_available'][g]}/{manifest['group_counts_selected'][g]}"
            for g in ("1", "2", "3")
        )
    )
    print(f"  Inventory SHA-256: {manifest['inventory_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
