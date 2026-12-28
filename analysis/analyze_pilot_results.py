"""CLI entrypoint for Stage 5B pilot scientific diagnostics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .persistence_graph.pilot_diagnostics import (
    DEFAULT_EXAMPLE_FILE,
    write_diagnostic_reports,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Analyze existing Stage 5 pilot extraction outputs without modifying them."
    )
    parser.add_argument("--extraction", required=True, type=Path, help="Pilot extraction directory.")
    parser.add_argument("--output", required=True, type=Path, help="Separate diagnostic output directory.")
    parser.add_argument("--run-id", default="unknown", help="Pilot run identifier.")
    parser.add_argument(
        "--example-file",
        default=DEFAULT_EXAMPLE_FILE,
        help="Repository example filename to verify (default: MeetingMemberCommentLikeRepository.cs).",
    )
    parser.add_argument(
        "--protocol-dir",
        type=Path,
        default=Path("protocol"),
        help="Protocol JSON directory for the readiness checklist (default: protocol).",
    )
    args = parser.parse_args(argv)

    result = write_diagnostic_reports(
        args.extraction,
        args.output,
        run_id=args.run_id,
        example_file=args.example_file,
        protocol_dir=args.protocol_dir,
    )
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
