"""CLI entrypoint to generate Table C9 pilot manual review forms (Stage 5)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .persistence_graph.pilot_review import (
    DEFAULT_PER_GROUP_LIMIT,
    PilotFileRecord,
    write_pilot_review_package,
)


def _load_inventory_json(path: Path) -> list[PilotFileRecord]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Inventory JSON must be a list of file records.")
    return [
        PilotFileRecord(
            relative_path=item["relative_path"],
            has_context_reference=bool(item.get("has_context_reference", False)),
            is_repository_or_service=bool(item.get("is_repository_or_service", False)),
        )
        for item in raw
    ]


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

    records = _load_inventory_json(args.inventory)
    manifest = write_pilot_review_package(
        records,
        args.output,
        per_group_limit=args.per_group,
        source_commit=args.source_commit,
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
