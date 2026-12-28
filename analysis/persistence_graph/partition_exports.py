"""CSV/JSON exports for Stage 4 partitioning.

Deterministic result files (byte-identical on identical inputs; no timestamps, no
durations): ``memberships.csv``, ``communities.csv``, ``partition-summary.csv`` and
``reproducibility-checks.json``. Execution-evidence files (durations may differ
between replays of otherwise identical work): ``run-ledger.csv`` (one row per
attempt, successful, failed or unavailable) and ``partition-diagnostics.jsonl``
(one JSON record per attempt). ``partition-manifest.json`` is written by the
pipeline after these files and hashes the deterministic result files only
(never itself, and never the duration-bearing ledger/diagnostics).

Floats are written with repr() (shortest round-trip, unrounded). Rows follow the
pipeline run order: canonical configuration order, then ascending seed.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from .membership import CanonicalPartition

MEMBERSHIPS_HEADER = [
    "RunId", "Case", "ConfigId", "GraphLabel", "Rule", "Seed", "Attempt",
    "ClassId", "VertexIndex", "OriginalMembership", "CanonicalCommunityId",
    "CommunitySize", "SingletonCommunity", "IsolatedInGraph", "IsolatedG0",
]
COMMUNITIES_HEADER = [
    "RunId", "Case", "ConfigId", "GraphLabel", "Rule", "Seed", "Attempt",
    "CanonicalCommunityId", "OriginalMembership", "Size", "Singleton",
    "IsolatedVertex", "Members",
]
SUMMARY_HEADER = [
    "RunId", "Case", "ConfigId", "GraphLabel", "Rule", "Formula", "GraphFile",
    "Seed", "Attempt", "Vertices", "Edges", "Communities", "MinCommunitySize",
    "MedianCommunitySize", "MaxCommunitySize", "SingletonCount", "LargestShare",
    "Collapsed", "Modularity", "SizeVector",
]
LEDGER_HEADER = [
    "RunId", "Case", "ConfigId", "GraphLabel", "Rule", "Formula", "GraphFile",
    "Seed", "Attempt", "Status", "FailureReason", "Vertices", "Edges",
    "Communities", "SingletonCount", "LargestCommunitySize", "LargestShare",
    "Collapsed", "Modularity", "DurationSeconds", "InputFileHash",
]


@dataclass
class PartitionRun:
    """One partition attempt (configuration x seed x attempt number)."""

    run_id: str
    case: str
    config_id: str
    graph_label: str
    rule: str
    formula: str
    graph_file: str
    seed: int
    attempt: int
    status: str  # "success" | "failure" | "unavailable"
    failure_reason: str  # "" on success
    vertices: int
    edges: int
    duration_seconds: float  # execution metadata: ledger/diagnostics only, never result files
    input_hash: str  # SHA-256 of the graph edge file, "" when the file is missing
    modularity: float | None
    partition: CanonicalPartition | None  # set exactly when status == "success"
    isolated_g0: frozenset[str] | None


def _bool(value: bool) -> str:
    return "true" if value else "false"


def _float_or_empty(value: float | None) -> str:
    return "" if value is None else repr(float(value))


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def write_partition_exports(
    output_dir: Path,
    runs: list[PartitionRun],
    reproducibility: dict,
) -> list[str]:
    """Writes all Stage 4 output files except partition-manifest.json. Returns sorted relative paths."""
    membership_rows: list[list[str]] = []
    community_rows: list[list[str]] = []
    summary_rows: list[list[str]] = []
    ledger_rows: list[list[str]] = []
    diagnostics: list[str] = []

    for run in runs:
        base = [run.run_id, run.case, run.config_id, run.graph_label, run.rule]
        if run.partition is not None:
            stats = run.partition.stats
            for row in run.partition.rows:
                isolated_g0 = "" if run.isolated_g0 is None else _bool(row.class_id in run.isolated_g0)
                membership_rows.append(
                    base
                    + [str(run.seed), str(run.attempt), row.class_id, str(row.vertex_index),
                       str(row.original_membership), row.canonical_community_id,
                       str(row.community_size), _bool(row.singleton_community),
                       _bool(row.isolated_in_graph), isolated_g0]
                )
            for community in run.partition.communities:
                community_rows.append(
                    base
                    + [str(run.seed), str(run.attempt), community.canonical_community_id,
                       str(community.original_membership), str(community.size),
                       _bool(community.singleton), _bool(community.isolated_vertex),
                       ";".join(community.members)]
                )
            summary_rows.append(
                base
                + [run.formula, run.graph_file, str(run.seed), str(run.attempt),
                   str(run.vertices), str(run.edges), str(stats.community_count),
                   "" if stats.min_size is None else str(stats.min_size),
                   _float_or_empty(stats.median_size),
                   "" if stats.max_size is None else str(stats.max_size),
                   str(stats.singleton_count), _float_or_empty(stats.largest_share),
                   _bool(stats.collapsed), _float_or_empty(run.modularity),
                   ";".join(str(s) for s in stats.size_vector)]
            )
            ledger_sizes = list(stats.size_vector)
            ledger_communities = str(stats.community_count)
            ledger_singletons = str(stats.singleton_count)
            ledger_largest = "" if stats.max_size is None else str(stats.max_size)
            ledger_share = _float_or_empty(stats.largest_share)
            ledger_collapsed = _bool(stats.collapsed)
        else:
            ledger_sizes = []
            ledger_communities = ""
            ledger_singletons = ""
            ledger_largest = ""
            ledger_share = ""
            ledger_collapsed = ""

        ledger_rows.append(
            base
            + [run.formula, run.graph_file, str(run.seed), str(run.attempt), run.status,
               run.failure_reason, str(run.vertices), str(run.edges), ledger_communities,
               ledger_singletons, ledger_largest, ledger_share, ledger_collapsed,
               _float_or_empty(run.modularity), repr(float(run.duration_seconds)), run.input_hash]
        )
        diagnostics.append(
            json.dumps(
                {
                    "runId": run.run_id,
                    "case": run.case,
                    "configId": run.config_id,
                    "graphLabel": run.graph_label,
                    "rule": run.rule,
                    "formula": run.formula,
                    "graphFile": run.graph_file,
                    "seed": run.seed,
                    "attempt": run.attempt,
                    "status": run.status,
                    "failureReason": run.failure_reason,
                    "vertices": run.vertices,
                    "edges": run.edges,
                    "communities": int(ledger_communities) if ledger_communities else None,
                    "communitySizes": ledger_sizes if run.partition is not None else None,
                    "singletonCount": int(ledger_singletons) if ledger_singletons else None,
                    "largestShare": run.partition.stats.largest_share if run.partition is not None else None,
                    "collapsed": run.partition.stats.collapsed if run.partition is not None else None,
                    "modularity": run.modularity,
                    "durationSeconds": float(run.duration_seconds),
                    "inputFileHash": run.input_hash,
                },
                sort_keys=True,
            )
        )

    _write_csv(output_dir / "memberships.csv", MEMBERSHIPS_HEADER, membership_rows)
    _write_csv(output_dir / "communities.csv", COMMUNITIES_HEADER, community_rows)
    _write_csv(output_dir / "partition-summary.csv", SUMMARY_HEADER, summary_rows)
    _write_csv(output_dir / "run-ledger.csv", LEDGER_HEADER, ledger_rows)
    (output_dir / "partition-diagnostics.jsonl").write_text(
        "".join(line + "\n" for line in diagnostics), encoding="utf-8"
    )
    (output_dir / "reproducibility-checks.json").write_text(
        json.dumps(reproducibility, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return sorted(
        str(path.relative_to(output_dir)).replace("\\", "/")
        for path in output_dir.rglob("*")
        if path.is_file()
    )
