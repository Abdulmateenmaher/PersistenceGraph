"""Pipeline orchestration for Stage 4: load graphs, partition, verify, export.

Mirrors the Stage 3 evidence rules: an existing non-empty output directory is
refused (previous evidence is never overwritten), result files are deterministic
(no timestamps), and the manifest records SHA-256 hashes of every graph input and
output file. Unsuccessful attempts are preserved in the ledger/diagnostics, never
silently dropped, and unavailable configurations stay unavailable.

Every successful partition is recomputed once in-process with the same seed and
compared by co-membership; identical vertex/edge/weight graphs must also agree
under matched seeds. Results are reported in reproducibility-checks.json, and a
failed check makes the CLI exit non-zero (outputs are still written as evidence).
"""

from __future__ import annotations

import hashlib
import json
import platform
import re
import time
from pathlib import Path

from . import __version__
from .errors import GraphInputError
from .graph_loader import load_graphs, resolve_configuration_ids
from .leiden import (
    BETA,
    N_ITERATIONS,
    OBJECTIVE_FUNCTION,
    RESOLUTION,
    LeidenUnavailableError,
    build_igraph_graph,
    igraph_versions,
    modularity_of,
    partition_graph,
)
from .membership import canonicalize_membership, comembership_differences
from .partition_exports import PartitionRun, write_partition_exports

TOOL_NAME = "persistence-graph partition_graphs"

LEIDEN_CONFIGURATION = {
    "objectiveFunction": OBJECTIVE_FUNCTION,
    "weights": "weight",
    "resolution": RESOLUTION,
    "beta": BETA,
    "nIterations": N_ITERATIONS,
    "initialMembership": "singleton communities (one per vertex, in ordinal class order)",
    "graphType": "undirected, explicit vertex count, sorted canonical endpoints, unrounded weights",
}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_seed_spec(spec: str) -> list[int]:
    """Parses a seed specification such as '1-10', '3', '1,4,7' or '1-3,7' into sorted seeds.

    Ranges are inclusive. Empty specifications, non-integer or negative seeds,
    descending ranges and duplicated seeds are rejected: a ledger row must never
    be silently duplicated or dropped.
    """
    if not isinstance(spec, str) or not spec.strip():
        raise GraphInputError("Seed specification must not be empty (for example --seeds 1-10, 3 or 1,4,7)")
    seeds: list[int] = []
    for token in spec.split(","):
        token = token.strip()
        if not token:
            raise GraphInputError(f"Invalid seed specification '{spec}': empty item between commas")
        if "-" in token:
            start_text, _, end_text = token.partition("-")
            try:
                start, end = int(start_text), int(end_text)
            except ValueError:
                raise GraphInputError(f"Invalid seed range '{token}' in '{spec}' (for example 1-10)") from None
            if start > end:
                raise GraphInputError(f"Invalid seed range '{token}': start {start} is greater than end {end}")
            seeds.extend(range(start, end + 1))
        else:
            try:
                seeds.append(int(token))
            except ValueError:
                raise GraphInputError(f"Invalid seed '{token}' in '{spec}' (for example 1-10, 3 or 1,4,7)") from None
    return _validate_seeds(seeds)


def _validate_seeds(seeds) -> list[int]:
    values = list(seeds)
    if not values:
        raise GraphInputError("At least one seed is required")
    for seed in values:
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise GraphInputError(f"Seeds must be integers, got {seed!r}")
        if seed < 0:
            raise GraphInputError(f"Seeds must be non-negative, got {seed}")
    if len(set(values)) != len(values):
        raise GraphInputError(f"Duplicate seeds in {sorted(values)}; each seed may appear only once per run")
    return sorted(values)


def sanitize_case(label: str) -> str:
    """Makes a case label safe to embed in run identifiers."""
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", label.strip())
    return cleaned.strip("-") or "case"


def make_run_id(case: str, config_id: str, seed: int, attempt: int) -> str:
    """Synthetic-development run identifier.

    Deliberately distinct from the formal experiment identifiers of Proposal
    Tables C11a-C11g (A01-TG1-01 style for Todo/Jellyfin): these synthetic runs
    must never be mistaken for, or entered into, the formal 140-attempt ledger.
    """
    return f"dev-{sanitize_case(case)}-{config_id}-s{seed:02d}-a{attempt:02d}"


def _single_line_reason(exc: BaseException) -> str:
    reason = f"{type(exc).__name__}: {exc}".replace("\r", " ").replace("\n", " ").strip()
    return reason[:500]


def run_partitioning(
    input_dir: Path,
    output_dir: Path,
    case: str | None = None,
    seeds=None,
    configurations=None,
    attempt: int = 1,
) -> dict:
    """Runs Leiden partitioning over the selected Stage 3 graphs and writes all evidence.

    ``configurations`` accepts None (all seven), a comma-separated string, or an
    iterable of configuration tokens (see graph_loader.resolve_configuration_ids).
    Returns the summary dictionary also recorded in partition-manifest.json.
    Raises GraphInputError for invalid input or a non-empty output directory;
    raises LeidenUnavailableError when python-igraph is not installed.
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    seed_list = _validate_seeds(range(1, 11) if seeds is None else seeds)
    if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
        raise GraphInputError(f"Attempt number must be a positive integer, got {attempt!r}")
    if case is not None and not str(case).strip():
        raise GraphInputError("Case label must not be empty")

    if output_dir.exists() and any(output_dir.iterdir()):
        raise GraphInputError(
            f"Output directory '{output_dir}' is not empty. Refusing to overwrite previous research artifacts. "
            "Use an empty or nonexistent output directory (a retry/replay belongs in a fresh directory)."
        )

    selected_ids = resolve_configuration_ids(configurations)
    loaded = load_graphs(input_dir, selected_ids)
    class_ids = list(loaded.class_ids)
    case_label = str(case) if case is not None else (loaded.case or input_dir.name)

    runs: list[PartitionRun] = []
    replay_checks: list[dict] = []
    successful_partitions: dict[tuple[str, int], tuple] = {}  # (config_id, seed) -> (partition, membership)

    for config_id in selected_ids:
        graph_info = loaded.graphs[config_id]
        spec = graph_info.spec
        if not graph_info.available:
            # One ledger row per seed is required even when no partition can be attempted.
            for seed in seed_list:
                start = time.perf_counter()
                runs.append(
                    PartitionRun(
                        run_id=make_run_id(case_label, config_id, seed, attempt),
                        case=case_label, config_id=config_id, graph_label=spec.label, rule=spec.rule,
                        formula=spec.formula, graph_file=spec.relative_path, seed=seed,
                        attempt=attempt, status="unavailable",
                        failure_reason=graph_info.unavailable_reason or "unavailable",
                        vertices=len(class_ids), edges=0,
                        duration_seconds=time.perf_counter() - start,
                        input_hash=graph_info.file_hash or "", modularity=None, partition=None,
                        isolated_g0=loaded.isolated_g0,
                    )
                )
            continue

        # Build once per configuration; an import failure is a setup error, not per-attempt failures.
        try:
            edges = [(e.class_a, e.class_b, e.weight) for e in graph_info.edges]
            graph = build_igraph_graph(class_ids, edges)
        except LeidenUnavailableError:
            raise
        except Exception as exc:  # validation already ran in the loader; this is defence in depth
            for seed in seed_list:
                runs.append(
                    PartitionRun(
                        run_id=make_run_id(case_label, config_id, seed, attempt),
                        case=case_label, config_id=config_id, graph_label=spec.label, rule=spec.rule,
                        formula=spec.formula, graph_file=spec.relative_path, seed=seed,
                        attempt=attempt, status="failure", failure_reason=_single_line_reason(exc),
                        vertices=len(class_ids), edges=len(edges), duration_seconds=0.0,
                        input_hash=graph_info.file_hash or "", modularity=None, partition=None,
                        isolated_g0=loaded.isolated_g0,
                    )
                )
            continue

        for seed in seed_list:
            start = time.perf_counter()
            try:
                membership = partition_graph(graph, seed)
                modularity = modularity_of(graph, membership)
                partition = canonicalize_membership(class_ids, membership, graph_info.isolated_class_ids)
                replay_membership = partition_graph(graph, seed)
                disagreeing, total_pairs, fraction = comembership_differences(membership, replay_membership)
                replay_checks.append(
                    {
                        "runId": make_run_id(case_label, config_id, seed, attempt),
                        "configId": config_id,
                        "seed": seed,
                        "attempt": attempt,
                        "method": "recomputed in-process with the same graph inputs, class order and seed; compared by class co-membership (community labels may differ)",
                        "equivalent": disagreeing == 0,
                        "disagreeingPairs": disagreeing,
                        "totalPairs": total_pairs,
                        "disagreementFraction": fraction,
                    }
                )
                successful_partitions[(config_id, seed)] = (partition, membership)
                runs.append(
                    PartitionRun(
                        run_id=make_run_id(case_label, config_id, seed, attempt),
                        case=case_label, config_id=config_id, graph_label=spec.label, rule=spec.rule,
                        formula=spec.formula, graph_file=spec.relative_path, seed=seed,
                        attempt=attempt, status="success", failure_reason="",
                        vertices=len(class_ids), edges=len(graph_info.edges),
                        duration_seconds=time.perf_counter() - start,
                        input_hash=graph_info.file_hash or "", modularity=modularity,
                        partition=partition, isolated_g0=loaded.isolated_g0,
                    )
                )
            except LeidenUnavailableError:
                raise
            except Exception as exc:
                runs.append(
                    PartitionRun(
                        run_id=make_run_id(case_label, config_id, seed, attempt),
                        case=case_label, config_id=config_id, graph_label=spec.label, rule=spec.rule,
                        formula=spec.formula, graph_file=spec.relative_path, seed=seed,
                        attempt=attempt, status="failure", failure_reason=_single_line_reason(exc),
                        vertices=len(class_ids), edges=len(graph_info.edges),
                        duration_seconds=time.perf_counter() - start,
                        input_hash=graph_info.file_hash or "", modularity=None, partition=None,
                        isolated_g0=loaded.isolated_g0,
                    )
                )

    # Identical graphs (same vertices, edges and unrounded weights) must partition
    # identically under matched seeds. This covers P == Q => G1 == G2 and identical
    # Rule E / Rule T graphs without special-casing any configuration pair.
    identical_checks: list[dict] = []
    by_fingerprint: dict[tuple, list[str]] = {}
    for config_id in selected_ids:
        info = loaded.graphs[config_id]
        if info.available:
            fingerprint = tuple(sorted((a, b, repr(w)) for (a, b), w in info.edge_weights.items()))
            by_fingerprint.setdefault(fingerprint, []).append(config_id)
    for group in by_fingerprint.values():
        if len(group) < 2:
            continue
        reference = group[0]
        for other in group[1:]:
            for seed in seed_list:
                if (reference, seed) not in successful_partitions or (other, seed) not in successful_partitions:
                    continue
                first_membership = successful_partitions[(reference, seed)][1]
                other_membership = successful_partitions[(other, seed)][1]
                disagreeing, total_pairs, fraction = comembership_differences(first_membership, other_membership)
                identical_checks.append(
                    {
                        "configurations": [reference, other],
                        "seed": seed,
                        "attempt": attempt,
                        "basis": "identical vertices, edges and unrounded weights; matched seed",
                        "equivalent": disagreeing == 0,
                        "disagreeingPairs": disagreeing,
                        "totalPairs": total_pairs,
                        "disagreementFraction": fraction,
                    }
                )

    isolated_violations: list[dict] = []
    for run in runs:
        if run.partition is None:
            continue
        for row in run.partition.rows:
            if row.isolated_in_graph and not row.singleton_community:
                isolated_violations.append({"runId": run.run_id, "classId": row.class_id})

    success_count = sum(1 for r in runs if r.status == "success")
    failure_count = sum(1 for r in runs if r.status == "failure")
    unavailable_ids = [cid for cid in selected_ids if not loaded.graphs[cid].available]
    reproducibility_passed = (
        all(check["equivalent"] for check in replay_checks)
        and all(check["equivalent"] for check in identical_checks)
        and not isolated_violations
        and failure_count == 0
    )
    reproducibility = {
        "tool": TOOL_NAME,
        "toolVersion": __version__,
        "case": case_label,
        "attempt": attempt,
        "passed": reproducibility_passed,
        "replayChecks": replay_checks,
        "identicalGraphChecks": identical_checks,
        "completeness": {
            "successfulRuns": success_count,
            "allClassesAssignedOnce": all(
                r.partition is not None and r.partition.stats.sizes_sum == r.vertices for r in runs if r.status == "success"
            ),
            "isolatedSingletonViolations": isolated_violations,
        },
        "unavailableConfigurations": unavailable_ids,
        "notes": (
            "In-process replay recomputes each successful partition with the same seed and compares "
            "class co-membership. Fresh-process replay (run the CLI twice into separate output "
            "directories and compare the deterministic result files) is the stronger check and is "
            "documented in docs/reproducibility.md; it is not claimed by this file."
        ),
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    written = write_partition_exports(output_dir, runs, reproducibility)

    try:
        python_igraph_version, c_library_version = igraph_versions()
    except LeidenUnavailableError:
        python_igraph_version, c_library_version = "unavailable", "unavailable"

    summary = {
        "tool": TOOL_NAME,
        "toolVersion": __version__,
        "case": case_label,
        "attempt": attempt,
        "seeds": seed_list,
        "selectedConfigurations": selected_ids,
        "nodes": len(class_ids),
        "configurations": {
            cid: {
                "label": loaded.graphs[cid].spec.label,
                "rule": loaded.graphs[cid].spec.rule,
                "formula": loaded.graphs[cid].spec.formula,
                "graphFile": loaded.graphs[cid].spec.relative_path,
                "available": loaded.graphs[cid].available,
                "positivePairs": len(loaded.graphs[cid].edges),
                "weightSum": loaded.graphs[cid].weight_sum if loaded.graphs[cid].available else None,
                "unavailableReason": loaded.graphs[cid].unavailable_reason,
            }
            for cid in selected_ids
        },
        "runs": {
            "total": len(runs),
            "success": success_count,
            "failure": failure_count,
            "unavailable": len(runs) - success_count - failure_count,
        },
        "reproducibilityPassed": reproducibility_passed,
        "input": {
            "directoryName": input_dir.name,
            "files": dict(sorted(loaded.input_hashes.items())),
            "upstreamExtractionFiles": dict(sorted(loaded.upstream_input_files.items())),
        },
    }

    # Only deterministic result files are hash-listed: run-ledger.csv and
    # partition-diagnostics.jsonl carry execution durations, so their hashes (and
    # therefore this manifest) would otherwise change on every replay.
    deterministic_outputs = [
        relative for relative in written
        if relative not in ("run-ledger.csv", "partition-diagnostics.jsonl")
    ]
    output_hashes = {relative: _sha256_file(output_dir / relative) for relative in deterministic_outputs}
    manifest = {
        "tool": TOOL_NAME,
        "toolVersion": __version__,
        "case": case_label,
        "attempt": attempt,
        "seeds": seed_list,
        "selectedConfigurations": selected_ids,
        "leidenConfiguration": LEIDEN_CONFIGURATION,
        "pythonVersion": platform.python_version(),
        "igraphVersion": python_igraph_version,
        "igraphCLibraryVersion": c_library_version,
        "inputDirectoryName": input_dir.name,
        "inputFiles": dict(sorted(loaded.input_hashes.items())),
        "upstreamExtractionFiles": dict(sorted(loaded.upstream_input_files.items())),
        "outputs": dict(sorted(output_hashes.items())),
        "notes": "partition-manifest.json is not listed in outputs (a file cannot contain its own hash). Outputs hashes cover only the deterministic result files (memberships/communities/partition-summary/reproducibility-checks), which contain no timestamps or durations and are byte-identical on identical inputs. run-ledger.csv and partition-diagnostics.jsonl are execution evidence recording durations; they are deliberately not hash-listed here because their bytes legitimately differ between replays.",
    }
    (output_dir / "partition-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    summary["outputs"] = sorted(written + ["partition-manifest.json"])
    return summary
