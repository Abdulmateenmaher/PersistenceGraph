"""CLI entrypoint for Table C9 manual review / timing form validation (Stage 5)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .persistence_graph.errors import GraphInputError
from .persistence_graph.pilot_review_validation import (
    MODE_COMPLETED,
    MODE_STRUCTURE_ONLY,
    validate_manual_review_package,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate Table C9 pilot manual review and timing CSV forms (read-only)."
    )
    parser.add_argument(
        "--manual-review-dir",
        required=True,
        type=Path,
        help="Directory containing pilot-selected-files.csv, pilot-review-form.csv and pilot-timing-form.csv.",
    )
    parser.add_argument(
        "--mode",
        choices=[MODE_STRUCTURE_ONLY, MODE_COMPLETED],
        default=MODE_COMPLETED,
        help="StructureOnly validates package integrity with blank fields allowed; "
        "Completed requires genuine annotations, evidence and measured timings.",
    )
    parser.add_argument("--annotation-file-id", help="Require a completed annotation for this file during Guided review.")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path.")
    args = parser.parse_args(argv)

    try:
        report = validate_manual_review_package(
            args.manual_review_dir, mode=args.mode, annotation_file_id=args.annotation_file_id
        )
    except (GraphInputError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    payload = json.dumps(report.to_dict(), indent=2) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    # Exit nonzero only when the forms contain errors. A StructureOnly package that
    # is structurally intact but still awaiting review has warnings, not errors.
    return 0 if not report.errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
