"""Pipeline orchestration: load inputs, build layers/configurations, verify, export.

Mirrors the extraction tool's evidence rules: an existing non-empty output directory is
refused (never overwrite experimental evidence silently), outputs are deterministic
(no timestamps), and the manifest records SHA-256 hashes of every input and output file.
"""

from __future__ import annotations

import hashlib
import json
import platform
from pathlib import Path

from . import __version__
from .connectivity import compute_connectivity
from .differences import contrast, identity_max_deviation
from .errors import GraphInputError
from .exports import write_exports
from .inputs import load_inputs
from .layers import EdgeMap, build_layers, layer_total, raw_total
from .verify import verify_invariants

TOOL_NAME = "persistence-graph build_graphs"

CONFIG_FORMULAS = {
    "G0": ("T (structural, shared)", "S"),
    "G1": ("T", "0.50*S + 0.50*P"),
    "G2": ("T", "0.50*S + 0.25*P + 0.25*Q"),
    "G3": ("T", "0.75*S + 0.125*P + 0.125*Q"),
    "G4": ("T", "0.25*S + 0.375*P + 0.375*Q"),
    "G1_E": ("E (replay)", "0.50*S + 0.50*P_E"),
    "G2_E": ("E (replay)", "0.50*S + 0.25*P_E + 0.25*Q_E"),
}


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _layer_info(available: bool, positive_pairs: int, raw_total_value: float, normalized: EdgeMap | None) -> dict:
    return {
        "available": available,
        "positivePairs": positive_pairs,
        "totalRaw": raw_total_value,
        "sum": layer_total(normalized) if normalized is not None else None,
    }


def build_graphs(input_dir: Path, output_dir: Path, case: str | None = None) -> dict:
    """Runs the full Stage 3 pipeline and returns the summary dictionary (also written to disk)."""
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)

    if output_dir.exists() and any(output_dir.iterdir()):
        raise GraphInputError(
            f"Output directory '{output_dir}' is not empty. Refusing to overwrite previous research artifacts. "
            "Use an empty or nonexistent output directory."
        )

    inputs = load_inputs(input_dir)
    layers, configs = build_layers(inputs)

    higher_map: dict[str, EdgeMap | None] = {"G1-G0": configs.g1_t, "G2-G1": configs.g2_t, "G2-G0": configs.g2_t}
    lower_map: dict[str, EdgeMap | None] = {"G1-G0": configs.g0, "G2-G1": configs.g1_t, "G2-G0": configs.g0}
    contrasts = [
        contrast("G1-G0", configs.g1_t, configs.g0),
        contrast("G2-G1", configs.g2_t, configs.g1_t),
        contrast("G2-G0", configs.g2_t, configs.g0),
    ]
    identity_deviation = identity_max_deviation(configs.g1_t, configs.g2_t, layers.p_t, layers.q_t)

    per_class, entities = compute_connectivity(inputs.class_ids, configs.g0, inputs.writers["T"], inputs.entity_context)
    invariants = verify_invariants(inputs, layers, configs)

    output_dir.mkdir(parents=True, exist_ok=True)
    written_csvs = write_exports(output_dir, inputs, layers, configs, contrasts, higher_map, lower_map, per_class, entities)

    graph_by_name: dict[str, EdgeMap | None] = {
        "G0": configs.g0,
        "G1": configs.g1_t,
        "G2": configs.g2_t,
        "G3": configs.g3_t,
        "G4": configs.g4_t,
        "G1_E": configs.g1_e,
        "G2_E": configs.g2_e,
    }

    components = {conn.component_id for conn in per_class.values()}
    summary = {
        "tool": TOOL_NAME,
        "toolVersion": __version__,
        "case": case,
        "primaryRule": "T",
        "input": {
            "directoryName": input_dir.name,
            "files": dict(sorted(inputs.input_hashes.items())),
            "classes": len(inputs.class_ids),
            "callSites": len(inputs.calls),
            "ignoredCallSites": inputs.ignored_call_sites,
            "duplicateCallRecords": inputs.duplicate_call_records,
        },
        "nodes": len(inputs.class_ids),
        "layers": {
            "S": _layer_info(layers.s is not None, len(layers.structural_raw), raw_total(layers.structural_raw), layers.s),
            "P_T": _layer_info(layers.p_t is not None, len(layers.access_raw_t), raw_total(layers.access_raw_t), layers.p_t),
            "Q_T": _layer_info(layers.q_t is not None, len(layers.writes_raw_t), raw_total(layers.writes_raw_t), layers.q_t),
            "P_E": _layer_info(layers.p_e is not None, len(layers.access_raw_e), raw_total(layers.access_raw_e), layers.p_e),
            "Q_E": _layer_info(layers.q_e is not None, len(layers.writes_raw_e), raw_total(layers.writes_raw_e), layers.q_e),
        },
        "configurations": {
            name: {
                "rule": CONFIG_FORMULAS[name][0],
                "formula": CONFIG_FORMULAS[name][1],
                "available": graph is not None,
                "positivePairs": len(graph) if graph else 0,
                "sum": layer_total(graph) if graph is not None else None,
            }
            for name, graph in graph_by_name.items()
        },
        "contrasts": {
            result.name: {
                "available": result.available,
                "pairsCompared": result.pairs_compared,
                "countsByTolerance": result.counts_by_tolerance,
                "sumAbs": result.sum_abs,
                "meanAbs": result.mean_abs,
                "maxAbs": result.max_abs,
            }
            for result in contrasts
        },
        "identityCheckG2MinusG1": {
            "maxAbsDeviationFromQuarterQMinusP": identity_deviation,
        },
        "connectivity": {
            "components": len(components),
            "isolatedClasses": sum(1 for conn in per_class.values() if conn.isolated),
            "largestComponentSize": max((conn.component_size for conn in per_class.values()), default=0),
            "groups": {
                "A": sum(1 for e in entities if e.in_group_a),
                "B": sum(1 for e in entities if e.in_group_b),
                "C": sum(1 for e in entities if e.in_group_c),
                "D": sum(1 for e in entities if e.in_group_d),
            },
        },
        "invariants": [
            {"name": item.name, "passed": item.passed, "detail": item.detail} for item in invariants
        ],
    }

    (output_dir / "graph-summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    output_hashes: dict[str, str] = {}
    for relative in written_csvs + ["graph-summary.json"]:
        output_hashes[relative] = _sha256_file(output_dir / relative)

    manifest = {
        "tool": TOOL_NAME,
        "toolVersion": __version__,
        "case": case,
        "primaryRule": "T (Rule E replays under rule-E/)",
        "pythonVersion": platform.python_version(),
        "inputDirectoryName": input_dir.name,
        "inputFiles": dict(sorted(inputs.input_hashes.items())),
        "outputs": dict(sorted(output_hashes.items())),
        "notes": "graph-manifest.json is not listed in outputs (a file cannot contain its own hash). No timestamps are recorded; reruns on identical inputs are byte-identical.",
    }
    (output_dir / "graph-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    return summary
