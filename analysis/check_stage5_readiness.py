"""CLI entrypoint for the Stage 5 readiness checker (Phases J and K)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .persistence_graph.errors import GraphInputError
from .persistence_graph.stage5_readiness import build_readiness, write_readiness_reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Stage 5 readiness report (JSON + Markdown).")
    parser.add_argument("--run-id", required=True, help="Official pilot run identifier (e.g. 20261228_122615).")
    parser.add_argument("--run-dir", type=Path, default=None, help="Pilot run directory (default: artifacts/pilot/MyMeetings/<run-id>).")
    parser.add_argument("--manual-review-dir", type=Path, default=None, help="Manual review package directory.")
    parser.add_argument("--protocol-dir", type=Path, default=Path("protocol"), help="Protocol JSON directory.")
    parser.add_argument("--disclosure", type=Path, default=None, help="Path to the review disclosure file.")
    parser.add_argument("--reconciliation-dir", type=Path, default=None, help="Reconciliation output directory.")
    parser.add_argument("--output-json", type=Path, default=Path("stage5-readiness.json"))
    parser.add_argument("--output-md", type=Path, default=Path("stage5-readiness.md"))
    args = parser.parse_args(argv)

    run_dir = args.run_dir or (Path("artifacts/pilot/MyMeetings") / args.run_id)

    try:
        report = build_readiness(
            args.run_id,
            run_dir=run_dir,
            manual_review_dir=args.manual_review_dir,
            protocol_dir=args.protocol_dir,
            disclosure_path=args.disclosure,
            reconciliation_dir=args.reconciliation_dir,
        )
        result = write_readiness_reports(report, args.output_json, args.output_md)
    except (GraphInputError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    summary = result["summary"]
    print("Stage 5 readiness report written.")
    print(f"  JSON    : {result['json']}")
    print(f"  Markdown: {result['markdown']}")
    print(f"  Overall : {summary['overall_stage5_status']}")
    print(f"  Engineering: {summary['engineering_readiness']} | Human: {summary['human_validation_readiness']} | Protocol: {summary['protocol_readiness']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
