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
import random
import sys
from pathlib import Path

from .persistence_graph.community_diagnostics import compute_partition_diagnostics
from .persistence_graph.experiment_plan import (
    execute_formal_plan, generate_plan, validate_plan, write_plan_outputs)
from .persistence_graph.formal_sampling import (
    SAMPLING_SEED, FrameRecord, draw_jellyfin_sample)
from .persistence_graph.layers import combine, jaccard_pairs, normalize
from .persistence_graph.paired_statistics import paired_contrasts
from .persistence_graph.randomization import run_size_control, shuffle_seed
from .persistence_graph.reference_labels import load_labels, validate_labels
from .persistence_graph.reviewer_package import scan_for_leakage, write_reviewer_package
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
    """Leiden partitions when igraph is available; otherwise hand-defined
    demonstration memberships (labelled synthetic, never formal results)."""
    memberships: dict[str, list[int]] = {}
    used_leiden = False
    try:
        from .persistence_graph.leiden import partition_edges
        for label, edges in graphs.items():
            membership, _mod, _graph = partition_edges(
                class_ids, [(class_ids[i], class_ids[j], w) for (i, j), w in sorted(edges.items())], seed=1)
            memberships[label] = membership
        used_leiden = True
    except Exception:
        hand = {"G0": [0, 0, 1, 1], "G1": [0, 0, 1, 1], "G2": [0, 0, 1, 1]}
        memberships = {k: list(v[:len(class_ids)]) for k, v in hand.items()}
    return memberships, used_leiden


def run_synthetic_stage6(output_dir: Path, *, overwrite: bool = False) -> dict:
    """Synthetic end-to-end demonstration: layers -> partitions -> diagnostics
    -> size-preserving randomization -> paired statistics -> report bundle.
    All numbers are demonstration outputs on a hand-built fixture."""
    class_ids = ["App|Ns.Alpha", "App|Ns.Beta", "App|Ns.Gamma", "App|Ns.Delta"]
    structural_raw = {(0, 1): 5, (2, 3): 5, (1, 2): 1}
    access_sets = [frozenset({"Ctx|E1", "Ctx|E2"}), frozenset({"Ctx|E1"}),
                   frozenset({"Ctx|E2", "Ctx|E3"}), frozenset({"Ctx|E3"})]
    write_sets = [frozenset({"Ctx|E1"}), frozenset({"Ctx|E1"}),
                  frozenset({"Ctx|E2"}), frozenset({"Ctx|E2"})]
    s_layer = normalize({pair: float(n) for pair, n in structural_raw.items()})
    p_layer = normalize(jaccard_pairs(access_sets))
    q_layer = normalize(jaccard_pairs(write_sets))
    graphs = {
        "G0": dict(s_layer or {}),
        "G1": combine([(s_layer, 0.50), (p_layer, 0.50)]) or {},
        "G2": combine([(s_layer, 0.50), (p_layer, 0.25), (q_layer, 0.25)]) or {},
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
    g0_index = {pair: 1.0 for pair in structural_raw}

    diagnostics = {
        label: compute_partition_diagnostics(
            class_ids, memberships[label], structural_counts,
            writers_by_entity, readers_by_entity,
            g0_edges={pair: 1.0 for pair in structural_raw})
        for label in ("G0", "G1", "G2")
    }

    def split_rate(membership_list):
        return compute_partition_diagnostics(
            class_ids, membership_list, structural_counts,
            writers_by_entity, readers_by_entity,
            g0_edges=g0_index)["split_rate"]

    randomization = run_size_control(
        memberships["G2"], split_rate,
        seed=shuffle_seed("A", 2, 1), n_shuffles=25)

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
        "size_control_G2_split_rate": randomization,
        "statistics": statistics,
    }
    manifest = build_run_manifest(
        case={"code": "SYNTHETIC", "name": "hand-built Stage 6 fixture (4 classes)"},
        source_commit=None, configurations=["G0", "G1", "G2"], seeds=[1],
        artifact_hashes={}, synthetic=True, protocol_dir=PROTOCOL_DIR)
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
            return [str(item) for item in data]
    except json.JSONDecodeError:
        pass
    return [line.strip() for line in text.splitlines() if line.strip()]


def _cmd_validate_labels(args) -> int:
    class_ids = _load_class_list(Path(args.classes))
    records = load_labels(Path(args.labels))
    validation = validate_labels(class_ids, records)
    payload = json.dumps(validation.to_dict(), indent=2, sort_keys=True)
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload + "\n", encoding="utf-8")
        print(f"Label validation written: {out}")
    else:
        print(payload)
    print(f"Coverage: {validation.coverage} ({len(validation.labelled)}/{len(class_ids)} classes labelled)")
    return 0


def _cmd_sample_jellyfin(args) -> int:
    frame = json.loads(Path(args.frame).read_text(encoding="utf-8-sig"))
    if not isinstance(frame, list):
        print("Error: frame JSON must be a list of records", file=sys.stderr)
        return 2
    records = [FrameRecord(
        relative_path=item["relative_path"],
        predicted_positive=bool(item["predicted_positive"]),
        keyword_hit=item.get("keyword_hit"),
        source_text=item.get("source_text"),
        known_example=bool(item.get("known_example", False)),
    ) for item in frame]
    result = draw_jellyfin_sample(
        records,
        mapped_set_names=tuple(args.mapped_set_name or ()),
        median_minutes=args.median_minutes,
        budget_minutes=args.budget_minutes,
        cap_per_cell=args.cap_per_cell)
    output_dir = ensure_empty_output_dir(Path(args.output), overwrite=args.overwrite)
    manifest_path = output_dir / "analyst-manifest.json"
    manifest_path.write_text(json.dumps(result.to_manifest(), indent=2, sort_keys=True) + "\n",
                             encoding="utf-8")
    print(f"Jellyfin sampling status: {result.status} (k={result.nonempty_cells}, "
          f"cap={result.cap_per_cell}, drawn={result.total_drawn})")
    print("Analyst-only manifest (contains sampling cells; keep away from reviewers):")
    print(f"  {manifest_path}")
    return 0


def _cmd_reviewer_package(args) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8-sig"))
    cells = manifest.get("cells") or {}
    drawn: list[str] = []
    cell_of_path: dict[str, str] = {}
    for cell in sorted(cells):
        for rel in cells[cell].get("drawn", []):
            drawn.append(rel)
            cell_of_path[rel] = cell
    presentation = list(drawn)
    random.Random(SAMPLING_SEED).shuffle(presentation)  # pooled presentation shuffle
    mapping = write_reviewer_package(
        presentation, Path(args.output),
        analyst_mapping_path=Path(args.analyst_mapping),
        source_root=Path(args.source_root) if args.source_root else None,
        cell_of_path=cell_of_path, overwrite=args.overwrite)
    leaks = scan_for_leakage(Path(args.output))
    print(f"Reviewer package written for {len(mapping['mapping'])} files.")
    print(f"Leakage scan hits: {len(leaks)}")
    if leaks:
        for hit in leaks:
            print(f"  LEAK {hit['file']}: token {hit['token']!r}", file=sys.stderr)
        return 1
    return 0


def _cmd_readiness(args) -> int:
    report = build_stage6_readiness(PROTOCOL_DIR)
    paths = write_stage6_readiness(report, Path(args.output), overwrite=args.overwrite)
    print("Stage 6 readiness report written. Formal execution remains blocked while the protocol is DRAFT.")
    for path in paths:
        print(f"  {path}")
    return 0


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

    p = sub.add_parser("sample-jellyfin", help="analyst-side four-cell sampling draw")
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
    p.set_defaults(func=_cmd_sample_jellyfin)

    p = sub.add_parser("reviewer-package", help="build the blinded reviewer package + analyst mapping")
    p.add_argument("--manifest", required=True, type=Path, help="analyst sampling manifest JSON")
    p.add_argument("--output", required=True, type=Path, help="reviewer package directory")
    p.add_argument("--analyst-mapping", required=True, type=Path,
                   help="analyst mapping path OUTSIDE the reviewer directory")
    p.add_argument("--source-root", type=Path, default=None,
                   help="optional source root; files are copied under opaque IDs")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=_cmd_reviewer_package)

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
        return args.func(args)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
