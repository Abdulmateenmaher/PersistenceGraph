"""CLI entrypoint for Table C9 review reconciliation (Stage 5, Phase H).

Reconciles completed human annotations against automated extraction evidence.
The completed review must first validate in ``Completed`` mode; the original
human annotations are archived (with SHA-256 fingerprints) before any comparison,
and are never modified. Comparison requires the researcher to
explicitly approve the matching rules via ``--approve-matching-rules``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .persistence_graph.errors import GraphInputError
from .persistence_graph.pilot_review_validation import (
    MODE_COMPLETED,
    validate_manual_review_package,
)
from .persistence_graph.reconciliation import (
    DEFAULT_LINE_TOLERANCE,
    reconcile,
    write_reconciliation_reports,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reconcile completed pilot human annotations against automated extraction."
    )
    parser.add_argument("--manual-review-dir", required=True, type=Path)
    parser.add_argument("--extraction-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path, help="Separate reconciliation output directory.")
    parser.add_argument(
        "--archive-dir",
        type=Path,
        default=None,
        help="Directory for the preserved copy of the completed review (default: sibling <output-dir>-review-archive).",
    )
    parser.add_argument("--line-tolerance", type=int, default=DEFAULT_LINE_TOLERANCE)
    parser.add_argument(
        "--approve-matching-rules",
        action="store_true",
        help="Researcher explicitly approves the matching rules (required to publish derived metrics).",
    )
    args = parser.parse_args(argv)

    archive_dir = args.archive_dir or args.output_dir.with_name(args.output_dir.name + "-review-archive")

    try:
        # Gate: only reconcile a genuinely completed, validated review.
        report = validate_manual_review_package(args.manual_review_dir, mode=MODE_COMPLETED)
        if report.errors:
            print(
                "Refusing to reconcile: the manual review is not valid in Completed mode.\n"
                + json.dumps(report.to_dict(), indent=2),
                file=sys.stderr,
            )
            return 2

        if not args.approve_matching_rules:
            raise ValueError("Explicit researcher approval of matching rules is required before comparison.")
        if args.line_tolerance < 0:
            raise ValueError("Line tolerance cannot be negative.")
        if args.output_dir.exists() and any(args.output_dir.iterdir()):
            raise FileExistsError(f"Output directory is not empty: {args.output_dir}")
        if args.output_dir.resolve() in (archive_dir.resolve(), *archive_dir.resolve().parents):
            raise ValueError("Use an archive outside the report directory.")
        result = reconcile(
            args.manual_review_dir,
            args.extraction_dir,
            archive_dir,
            line_tolerance=args.line_tolerance,
            matching_rules_approved=args.approve_matching_rules,
        )
        paths = write_reconciliation_reports(result, args.output_dir)
    except (GraphInputError, ValueError, FileNotFoundError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    metrics = result["metrics"]
    print("Reconciliation complete.")
    print(f"  Archive      : {archive_dir}")
    print(f"  JSON report  : {paths['json']}")
    print(f"  Markdown     : {paths['markdown']}")
    print(f"  Matching approved: {result['matching_rules_approved']}")
    print(
        "  TP/FP/FN     : "
        f"{metrics['true_positives']}/{metrics['false_positives']}/{metrics['false_negatives']}"
    )
    if result["researcher_decision_required"]:
        print("  Derived metrics withheld pending researcher approval of the matching rules.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
