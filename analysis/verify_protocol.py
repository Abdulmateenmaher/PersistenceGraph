"""CLI entrypoint to validate the draft research protocol and print its fingerprint."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .persistence_graph.protocol import validate_protocol


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate machine-readable research protocol JSON files."
    )
    parser.add_argument(
        "--protocol-dir",
        type=Path,
        default=Path("protocol"),
        help="Directory containing protocol JSON files (default: protocol).",
    )
    args = parser.parse_args(argv)

    report = validate_protocol(args.protocol_dir)
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
