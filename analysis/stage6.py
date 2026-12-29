#!/usr/bin/env python3
"""CLI: Stage 6 engineering entry point (evaluation, sampling, diagnostics,
randomization, reproducible dry-run experiment infrastructure).

Usage (from the repository root):
  python -m analysis.stage6 preflight
  python -m analysis.stage6 plan --output artifacts/stage6/plan
  python -m analysis.stage6 synthetic-test --output artifacts/stage6/synthetic
  python -m analysis.stage6 validate-labels --classes classes.txt --labels labels.csv
  python -m analysis.stage6 sample-jellyfin --frame frame.json --output artifacts/stage6/sample
  python -m analysis.stage6 reviewer-package --manifest artifacts/stage6/sample/analyst-manifest.json --output artifacts/stage6/reviewer --analyst-mapping artifacts/stage6/analyst-mapping.json
  python -m analysis.stage6 readiness --output artifacts/stage6/readiness

No subcommand executes formal experiments: ``plan`` is a dry run, and the
formal execution gate stays blocked while the protocol is DRAFT.
Exit codes: 0 success, 2 input/usage errors, 1 verification failure.
"""

from __future__ import annotations

import argparse
import json
import hashlib
import time
import subprocess
import sys
from pathlib import Path

from .persistence_graph.community_diagnostics import compute_partition_diagnostics
from .persistence_graph.experiment_plan import (
    execute_formal_plan, generate_plan, validate_plan, write_plan_outputs)
from .persistence_graph.layers import combine, jaccard_pairs, normalize
from .persistence_graph.paired_statistics import paired_contrasts
from .persistence_graph.randomization import partition_controls
from .persistence_graph.reference_labels import load_labels, validate_labels
from .persistence_graph.stage6_cases import assert_formal_execution_allowed
from .persistence_graph.stage6_cases import (
    FormalExecutionBlocked, ensure_empty_output_dir, load_case_config)
from .persistence_graph.stage6_readiness import build_stage6_readiness, write_stage6_readiness
from .persistence_graph.stage6_reporting import (
    SYNTHETIC_BANNER, build_run_manifest, write_report_bundle)
from .persistence_graph.workload import DEFAULT_BUDGET_MINUTES

REPO_ROOT = Path(__file__).resolve().parent.parent
PROTOCOL_DIR = REPO_ROOT / "protocol"


def _hyphen_bool(value: bool) -> str:
    return str(value).lower()


def _cmd_preflight(args) -> int:
    from .persistence_graph.stage6_cases import formal_execution_gate
    from .persistence_graph import protocol as protocol_module
    validation = protocol_module.validate_protocol(PROTOCOL_DIR)
    gate = formal_execution_gate(PROTOCOL_DIR)
    cases = load_case_config(args.cases)
    print(f"Protocol valid: {_hyphen_bool(validation['valid'])}")
    print(f"Protocol fingerprint: {validation.get('fingerprint')}")
    print(f"Protocol status: {validation.get('status')}")
    print(f"Formal execution allowed: {_hyphen_bool(gate['formal_execution_allowed'])}")
    for reason in gate["blocking_reasons"]:
        print(f"  blocked: {reason}")
    for code in sorted(cases):
        case = cases[code]
        print(f"Case {code} ({case['name']}): commit={case['expected_commit'][:12]}... "
              f"build={case['build_project']} repository={case.get('repository') or '(researcher-supplied)'}")
    return 0 if validation["valid"] else 1


def _cmd_plan(args) -> int:
    rows = generate_plan()
    validation = validate_plan(rows)
    if not validation["valid"]:
        print(f"Error: invalid plan: {validation['issues']}", file=sys.stderr)
        return 1
    paths = write_plan_outputs(rows, Path(args.output), overwrite=args.overwrite)
    print(f"Stage 6 dry-run plan written ({len(rows)} attempts). No experiments executed.")
    for path in paths:
        print(f"  {path}")
    return 0


def _synthetic_partitions(class_ids, graphs):
    """An unavailable or failing Leiden backend must fail verification."""
    from .persistence_graph.leiden import partition_edges
    memberships = {}
    for label, edges in graphs.items():
        memberships[label], _, _ = partition_edges(
            class_ids, [(class_ids[i], class_ids[j], w) for (i, j), w in sorted(edges.items())], seed=1)
    return memberships, True


def run_synthetic_stage6(output_dir: Path, *, overwrite: bool = False) -> dict:
    """Synthetic end-to-end demonstration: layers -> partitions -> diagnostics
    -> size-preserving randomization -> paired statistics -> report bundle.
    All numbers are demonstration outputs on a hand-built fixture."""
    start = time.perf_counter()
    ensure_empty_output_dir(output_dir)
    class_ids = ["App|Ns.Alpha", "App|Ns.Beta", "App|Ns.Delta", "App|Ns.Gamma"]
    structural_raw = {(0, 1): 5, (2, 3): 5, (1, 2): 1}
    access_sets = [frozenset({"Ctx|E1", "Ctx|E2"}), frozenset({"Ctx|E1"}),
                   frozenset({"Ctx|E2", "Ctx|E3"}), frozenset({"Ctx|E2", "Ctx|E3"})]
    write_sets = [frozenset({"Ctx|E1"}), frozenset({"Ctx|E1"}),
                  frozenset({"Ctx|E2"}), frozenset({"Ctx|E2"})]
    if any(not w <= a for w, a in zip(write_sets, access_sets)):
        raise ValueError("writer outside access set")
    s_layer = normalize({pair: float(n) for pair, n in structural_raw.items()})
    p_layer = normalize(jaccard_pairs(access_sets))
    q_layer = normalize(jaccard_pairs(write_sets))
    if any(layer is None for layer in (s_layer, p_layer, q_layer)):
        raise ValueError("synthetic fixture requires three available layers")
    graphs = {
        "G0": dict(s_layer),
        "G1": combine([(s_layer, 0.50), (p_layer, 0.50)]),
        "G2": combine([(s_layer, 0.50), (p_layer, 0.25), (q_layer, 0.25)]),
    }
    memberships, used_leiden = _synthetic_partitions(class_ids, graphs)

    structural_counts = {
        (class_ids[i], class_ids[j]): n for (i, j), n in structural_raw.items()}
    writers_by_entity = {
        "Ctx|E1": ("App|Ns.Alpha", "App|Ns.Beta"),
        "Ctx|E2": ("App|Ns.Gamma", "App|Ns.Delta"),
    }
    readers_by_entity = {
        "Ctx|E1": ("App|Ns.Alpha", "App|Ns.Beta"),
        "Ctx|E2": ("App|Ns.Alpha", "App|Ns.Gamma"),
        "Ctx|E3": ("App|Ns.Gamma", "App|Ns.Delta"),
    }
    from .persistence_graph.graph_compare import compare_graphs
    from .persistence_graph.differences import identity_max_deviation
    from .persistence_graph.connectivity_report import build_connectivity_report, frozen_groups
    profile = build_connectivity_report(class_ids, s_layer, dict(zip(class_ids, write_sets)),
                                        {eid: "Ctx" for eid in writers_by_entity})
    frozen = frozen_groups(profile)
    deviation = identity_max_deviation(graphs["G1"], graphs["G2"], p_layer, q_layer)
    if deviation is None or deviation > 1e-12:
        raise ValueError("synthetic graph identity failed")

    diagnostics = {
        label: compute_partition_diagnostics(
            class_ids, memberships[label], structural_counts,
            writers_by_entity, readers_by_entity,
            g0_edges=s_layer, entity_groups=frozen)
        for label in ("G0", "G1", "G2")
    }

    controls = {label: partition_controls(
        class_ids, memberships[label], case_code="A", graph_index=index, leiden_seed=1,
        labelled={}, structural_counts=structural_counts, writers_by_entity=writers_by_entity)
        for index, label in enumerate(("G0", "G1", "G2"))}

    observations = []
    for config in ("G0", "G1", "G2"):
        diag = diagnostics[config]
        observations.append({
            "case": "SYNTHETIC", "config": config, "seed": 1, "status": "success",
            "metrics": {"split_rate": diag["split_rate"], "crossing_rate": diag["crossing_rate"],
                        "largest_share": diag["largest_share"]},
            "membership": memberships[config],
        })
    statistics = paired_contrasts(
        observations, ["split_rate", "crossing_rate", "largest_share"],
        rate_metrics=("split_rate", "crossing_rate", "largest_share"))

    report = {
        "banner": SYNTHETIC_BANNER,
        "synthetic_partitions_via_leiden": used_leiden,
        "class_ids": class_ids,
        "structural_counts": {f"{a}|{b}": n for (a, b), n in sorted(structural_counts.items())},
        "diagnostics": diagnostics,
        "size_control_G2_split_rate": controls["G2"]["split_rate"],
        "controls": controls, "observations": observations, "writer_profile": profile,
        "identity_max_deviation": deviation,
        "edge_comparison": [compare_graphs(f"{hi}-{lo}", graphs[hi], graphs[lo])
                            for hi, lo in (("G1", "G0"), ("G2", "G1"), ("G2", "G0"))],
        "statistics": statistics,
    }
    revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=REPO_ROOT)
    manifest = build_run_manifest(
        case={"code": "SYNTHETIC", "name": "hand-built Stage 6 fixture (4 classes)"},
        source_commit=revision.stdout.strip() if revision.returncode == 0 else None, configurations=["G0", "G1", "G2"], seeds=[1],
        artifact_hashes={"fixture_sha256": hashlib.sha256(json.dumps(
            [class_ids, report["structural_counts"], [sorted(a) for a in access_sets],
             [sorted(w) for w in write_sets]], sort_keys=True).encode()).hexdigest()},
        runtimes_seconds={"analysis": time.perf_counter()-start}, synthetic=True, protocol_dir=PROTOCOL_DIR)
    paths = write_report_bundle(report, manifest, Path(output_dir),
                                synthetic=True, overwrite=overwrite)
    return {"report": report, "paths": [str(p) for p in paths], "used_leiden": used_leiden}


def _cmd_synthetic_test(args) -> int:
    result = run_synthetic_stage6(Path(args.output), overwrite=args.overwrite)
    report = result["report"]
    print(SYNTHETIC_BANNER)
    print(f"Synthetic partitions via Leiden: {_hyphen_bool(result['used_leiden'])}")
    for label in ("G0", "G1", "G2"):
        diag = report["diagnostics"][label]
        print(f"  {label}: split_rate={diag['split_rate']} crossing_rate={diag['crossing_rate']} "
              f"largest_share={diag['largest_share']}")
    control = report["size_control_G2_split_rate"]
    print(f"  size-control G2 split: observed={control['observed']} "
          f"shuffle_mean={control['shuffle_mean']} n_valid={control['n_valid']}")
    for path in result["paths"]:
        print(f"  {path}")
    return 0


def _load_class_list(path: Path) -> list[str]:
    text = Path(path).read_text(encoding="utf-8-sig")
    try:
        data = json.loads(text)
        if isinstance(data, list):
            if not all(isinstance(item, str) for item in data):
                raise ValueError("class IDs must be strings")
            return data
        raise ValueError("expected a list of class IDs")
    except json.JSONDecodeError:
        if path.suffix.lower() == ".json":
            raise
    return [line.strip() for line in text.splitlines() if line.strip()]


def _cmd_validate_labels(args) -> int:
    class_ids = _load_class_list(Path(args.classes))
    records = load_labels(Path(args.labels))
    validation = validate_labels(class_ids, records)
    from .persistence_graph.stage6_cases import fingerprint_file
    payload = json.dumps(dict(validation.to_dict(), classes_sha256=fingerprint_file(args.classes),
                              labels_sha256=fingerprint_file(args.labels), locked=False), indent=2, sort_keys=True)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as handle:
            handle.write(payload + "\n")
        print(f"Label validation written: {out}")
    else:
        print(payload)
    print(f"Coverage: {validation.coverage} ({len(validation.labelled)}/{len(class_ids)} classes labelled)")
    return 0


def _blocked_formal_input(args) -> int:
    # Refuse before opening even one supplied path. Use sealed synthetic fixtures in tests.
    assert_formal_execution_allowed(PROTOCOL_DIR)
    raise FormalExecutionBlocked("Formal data workflow is not enabled in the engineering CLI.")


def _cmd_readiness(args) -> int:
    report = build_stage6_readiness(PROTOCOL_DIR)
    paths = write_stage6_readiness(report, Path(args.output), overwrite=args.overwrite)
    print("Stage 6 readiness report written. Formal execution remains blocked while the protocol is DRAFT.")
    for path in paths:
        print(f"  {path}")
    return 1 if report.counts.get("FAIL") else 0


def _cmd_gate(args) -> int:
    try:
        execute_formal_plan(generate_plan(), PROTOCOL_DIR)
    except FormalExecutionBlocked as exc:
        print(f"Formal execution blocked (expected under DRAFT protocol): {exc}")
        return 0
    print("Formal execution gate passed unexpectedly.", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m analysis.stage6",
        description="Stage 6 engineering CLI. No subcommand executes formal experiments.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("preflight", help="protocol/cases/gate check (read-only)")
    p.add_argument("--cases", type=Path, default=None, help="optional researcher case-configuration JSON")
    p.set_defaults(func=_cmd_preflight)

    p = sub.add_parser("plan", help="write the 140-attempt dry-run experiment plan")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=_cmd_plan)

    p = sub.add_parser("synthetic-test", help="run the labelled synthetic end-to-end demonstration")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=_cmd_synthetic_test)

    p = sub.add_parser("validate-labels", help="validate independent architectural reference labels")
    p.add_argument("--classes", required=True, type=Path, help="class list (.txt lines or .json list)")
    p.add_argument("--labels", required=True, type=Path, help="labels .csv or .json")
    p.add_argument("--output", type=Path, default=None)
    p.set_defaults(func=_cmd_validate_labels)

    p = sub.add_parser("sample-jellyfin", help="blocked formal sample entry point")
    p.add_argument("--frame", required=True, type=Path, help="frame JSON list of records")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--cap-per-cell", type=int, default=None,
                   help="explicit cap from the Table C9 workload rule (0..15)")
    p.add_argument("--median-minutes", type=float, default=None,
                   help="measured pilot median m in minutes (never invented; omit = pending)")
    p.add_argument("--budget-minutes", type=float, default=DEFAULT_BUDGET_MINUTES)
    p.add_argument("--mapped-set-name", action="append", default=[],
                   help="mapped DbSet property name keyword (repeatable)")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=_blocked_formal_input)

    p = sub.add_parser("reviewer-package", help="blocked formal review entry point")
    p.add_argument("--manifest", required=True, type=Path, help="analyst sampling manifest JSON")
    p.add_argument("--output", required=True, type=Path, help="reviewer package directory")
    p.add_argument("--analyst-mapping", required=True, type=Path,
                   help="analyst mapping path OUTSIDE the reviewer directory")
    p.add_argument("--source-root", type=Path, default=None,
                   help="optional source root; files are copied under opaque IDs")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=_blocked_formal_input)

    p = sub.add_parser("readiness", help="write the Stage 6 readiness report")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=_cmd_readiness)

    p = sub.add_parser("gate-check", help="verify formal execution is blocked under the DRAFT protocol")
    p.set_defaults(func=_cmd_gate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if getattr(args, "overwrite", False):
            raise ValueError("Stage 6 requires fresh outputs. Supply a new destination.")
        return args.func(args)
    except (ValueError, RuntimeError, OSError, KeyError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
