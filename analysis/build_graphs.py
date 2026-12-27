#!/usr/bin/env python3
"""CLI: build Stage 3 weighted graphs from Stage 2 extraction outputs.

Usage (from the repository root):
  python -m analysis.build_graphs --input artifacts/dev/efcore --output artifacts/dev/graphs

The C# extractor owns source analysis; this tool owns only the approved mathematical model.
It refuses to overwrite a non-empty output directory and never alters its inputs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .persistence_graph.errors import GraphInputError
from .persistence_graph.pipeline import TOOL_NAME, build_graphs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m analysis.build_graphs",
        description=(
            "Build the five approved graph configurations (G0-G4, Rule T primary; Rule E replays G1/G2) "
            "from Stage 2 extraction outputs."
        ),
    )
    parser.add_argument("--input", required=True, type=Path, help="Extractor output directory (classes.jsonl, calls.jsonl, accesses/writers E+T).")
    parser.add_argument("--output", required=True, type=Path, help="Directory for graph CSVs/JSON (must be empty or nonexistent).")
    parser.add_argument("--case", default=None, help="Optional case label recorded in graph-summary.json / graph-manifest.json.")
    args = parser.parse_args(argv)

    try:
        summary = build_graphs(args.input, args.output, case=args.case)
    except GraphInputError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(f"{TOOL_NAME} completed.")
    print(f"  Input : {args.input}")
    print(f"  Output: {args.output}")
    print(f"  Nodes : {summary['nodes']}")
    for name, info in summary["configurations"].items():
        status = f"sum={info['sum']:.15g} pairs={info['positivePairs']}" if info["available"] else "unavailable"
        print(f"  {name:<5} {status}")
    for name, info in summary["contrasts"].items():
        if info["available"]:
            print(f"  {name:<5} sum|diff|={info['sumAbs']:.15g} pairs={info['pairsCompared']}")
        else:
            print(f"  {name:<5} unavailable")
    failed = [item["name"] for item in summary["invariants"] if not item["passed"]]
    print(f"  Invariants: {len(summary['invariants']) - len(failed)}/{len(summary['invariants'])} passed")
    if failed:
        print(f"  FAILED: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
