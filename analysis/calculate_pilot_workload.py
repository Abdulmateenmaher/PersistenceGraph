"""CLI entrypoint for the Table C9 pilot workload calculator (Stage 5)."""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from .persistence_graph.workload import (
    DEFAULT_BUDGET_MINUTES,
    calculate_workload,
    load_timing_csv,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compute Table C9 independent sample cap from pilot timing CSV."
    )
    parser.add_argument("--timing", required=True, type=Path, help="Completed pilot-timing-form.csv.")
    parser.add_argument(
        "--budget",
        type=float,
        default=DEFAULT_BUDGET_MINUTES,
        help="Available manual review budget in minutes (default: 900).",
    )
    parser.add_argument(
        "--cells",
        type=int,
        default=None,
        help="Number of nonempty independent sampling cells k (omit if pending).",
    )
    parser.add_argument("--output", type=Path, default=None, help="Optional output JSON path.")
    args = parser.parse_args(argv)

    durations = load_timing_csv(args.timing)
    result = calculate_workload(
        durations,
        budget_minutes=args.budget,
        nonempty_cells=args.cells,
    )
    observed = [value for value in durations if value is not None]
    summary = result.to_dict()
    summary.update(
        total_active_minutes=sum(observed) if observed else None,
        minimum_active_minutes=min(observed, default=None),
        maximum_active_minutes=max(observed, default=None),
        mean_active_minutes=statistics.fmean(observed) if observed else None,
    )
    payload = json.dumps(summary, indent=2) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    print(payload, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
