#!/usr/bin/env python3
"""CLI: partition Stage 3 weighted graphs with reproducible Leiden clustering (Stage 4).

Usage (from the repository root):
  python -m analysis.partition_graphs --input artifacts/dev/graphs --output artifacts/dev/partitions --case efcore --seeds 1-10

Reads a Stage 3 graph directory (nodes.csv, G0.csv ... G4.csv, rule-E/G1.csv,
rule-E/G2.csv, graph-summary.json, graph-manifest.json) and writes memberships,
communities, per-run summaries, a run ledger, diagnostics, reproducibility checks
and a hashed manifest into a fresh output directory. It refuses to overwrite a
non-empty output directory and never alters its inputs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .persistence_graph.errors import GraphInputError
from .persistence_graph.graph_loader import CONFIGURATION_SPECS
from .persistence_graph.leiden import BETA, N_ITERATIONS, OBJECTIVE_FUNCTION, RESOLUTION, LeidenUnavailableError
from .persistence_graph.partition_pipeline import TOOL_NAME, parse_seed_spec, run_partitioning


def build_parser() -> argparse.ArgumentParser:
    valid = ", ".join(spec.config_id for spec in CONFIGURATION_SPECS)
    parser = argparse.ArgumentParser(
        prog="python -m analysis.partition_graphs",
        description=(
            "Partition weighted graphs with the approved Leiden configuration "
            f"(objective={OBJECTIVE_FUNCTION}, resolution={RESOLUTION}, beta={BETA}, "
            f"n_iterations={N_ITERATIONS}, singleton initial membership, seeds reset per run)."
        ),
    )
    parser.add_argument("--input", required=True, type=Path, help="Stage 3 graph output directory (nodes.csv, edge CSVs, graph-summary.json, graph-manifest.json).")
    parser.add_argument("--output", required=True, type=Path, help="Directory for partition outputs (must be empty or nonexistent; existing evidence is never overwritten).")
    parser.add_argument("--case", default=None, help="Optional case label recorded in every output (defaults to the graph-summary case, else the input directory name). Synthetic runs use dev-* run identifiers, never formal experiment IDs.")
    parser.add_argument(
        "--seeds",
        default="1-10",
        help="Seeds to run: a range such as 1-10, a single seed such as 3, a list such as 1,4,7, or a mix such as 1-3,7. Default: 1-10.",
    )
    parser.add_argument(
        "--graphs",
        default=None,
        help=(
            "Comma-separated graph configurations to partition (default: all seven). "
            f"Valid: {valid}. Aliases G0-G4, G1_E and G2_E are also accepted."
        ),
    )
    parser.add_argument("--attempt", type=int, default=1, help="Attempt number recorded in run identifiers and the ledger (default: 1). Use a fresh output directory per attempt.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        seeds = parse_seed_spec(args.seeds)
        summary = run_partitioning(
            args.input,
            args.output,
            case=args.case,
            seeds=seeds,
            configurations=args.graphs,
            attempt=args.attempt,
        )
    except GraphInputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except LeidenUnavailableError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(f"{TOOL_NAME} completed.")
    print(f"  Input : {args.input}")
    print(f"  Output: {args.output}")
    print(f"  Nodes : {summary['nodes']}")
    for config_id in summary["selectedConfigurations"]:
        info = summary["configurations"][config_id]
        if info["available"]:
            print(f"  {config_id:<5} edges={info['positivePairs']} sum={info['weightSum']:.15g}")
        else:
            print(f"  {config_id:<5} unavailable ({info['unavailableReason']})")
    counts = summary["runs"]
    print(
        f"  Runs  : total={counts['total']} success={counts['success']} "
        f"failure={counts['failure']} unavailable={counts['unavailable']}"
    )
    print(f"  Reproducibility checks passed: {str(summary['reproducibilityPassed']).lower()}")
    if counts["failure"] or not summary["reproducibilityPassed"]:
        print("  FAILED: see run-ledger.csv and reproducibility-checks.json", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
