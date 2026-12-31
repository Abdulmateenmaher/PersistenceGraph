"""Stage 8 stage adapters: extraction, graph construction and Leiden partitioning.

All synthetic work delegates to the approved Stage 3/4/7 implementations;
no formula, normalization, Leiden setting or scoring rule is reimplemented.
Formal adapters refuse unconditionally through the Stage 8 gate: acquiring,
compiling, extracting, constructing or partitioning Todo/Jellyfin is not
permitted by this engineering release.
"""

from __future__ import annotations

from pathlib import Path

from .accuracy import POLICY
from .community_diagnostics import compute_partition_diagnostics
from .layers import build_layers
from .leiden import partition_edges
from .reference_labels import separation_mixing
from .rescoring import CONFIGS, Partition
from .robustness import graph_checks
from .stage6_cases import FormalExecutionBlocked
from .stage7_inputs import CASE, REVISION, digest, encode, fixture, load_fixture
from .stage8_cases import assert_stage8_authorized, stage8_formal_gate

RATES = (
    "split_rate", "crossing_rate", "reader_separation_rate", "largest_share",
    "singleton_share_of_communities", "separation_rate", "mixing_rate",
)
SUBSETS = ("connected_b", "spanning_c", "isolated_writer_d")


class Stage8Snapshot:
    """Frozen, sealed synthetic input bundle (review_lock-compatible)."""

    def __init__(self, identity: dict, protocol_dir: Path):
        if identity.get("protocol") != "72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8":
            raise ValueError("Stage 8 synthetic snapshot requires the verified DRAFT protocol fingerprint")
        self.identity = dict(identity)
        self.protocol_dir = Path(protocol_dir)
        self.data = fixture(identity)
        self.bytes = encode(self.data)
        self.digest = digest(self.data)
        self.revision = identity["framework_revision"]
        self.loaded = load_fixture(self.data, identity)
        # Synthetic rehearsal is valid only while formal execution stays closed.
        self.formal_gate = stage8_formal_gate(self.protocol_dir)
        if self.formal_gate["formal_execution_allowed"]:
            raise ValueError("synthetic snapshot requires a closed formal execution gate")


def synthetic_extraction(snapshot: Stage8Snapshot) -> dict:
    """Extraction integration: sealed fixture -> validated extraction inputs.

    The Stage 7 fixture loader validates site identities, sampling draw,
    reviewer mapping, label provenance and access/writer inventories.
    """
    inputs, reads, labels, refs, predictions, paths, negatives = snapshot.loaded
    payload = {
        "case": CASE,
        "revision": REVISION,
        "policy": POLICY,
        "class_ids": list(inputs.class_ids),
        "call_sites": list(inputs.calls),
        "accesses": {r: {c: sorted(v) for c, v in sorted(inputs.accesses[r].items())} for r in "ET"},
        "writers": {r: {c: sorted(v) for c, v in sorted(inputs.writers[r].items())} for r in "ET"},
        "entity_context": dict(sorted(inputs.entity_context.items())),
        "reads": {e: sorted(v) for e, v in sorted(reads.items())},
        "reference_sites": len(refs),
        "predicted_sites_in_scope": len(predictions),
        "reviewed_files": list(paths),
        "explicit_negative_files": list(negatives),
        "labelled_count": labels.to_dict()["labelled_count"],
    }
    return {"hash": digest(payload), "payload": payload, "inputs": inputs, "reads": reads,
            "labels": labels, "refs": refs, "predictions": predictions, "paths": paths,
            "negatives": negatives}


def synthetic_graphs(snapshot: Stage8Snapshot, extraction: dict) -> dict:
    """Graph construction integration: approved layers, configurations and checks."""
    layers, configs = build_layers(extraction["inputs"])
    checks = graph_checks(extraction["inputs"], layers, configs)
    nodes = list(extraction["inputs"].class_ids)
    indices = {cid: i for i, cid in enumerate(nodes)}
    graphs = {
        "G0": configs.g0,
        "G1": configs.g1_t,
        "G2": configs.g2_t,
        "G3": configs.g3_t,
        "G4": configs.g4_t,
        "E-G1": configs.g1_e,
        "E-G2": configs.g2_e,
    }
    edge_maps = {
        name: {(nodes[i], nodes[j]): w for (i, j), w in sorted(edges.items())}
        for name, edges in graphs.items()
    }
    graph_hashes = {name: digest([[a, b, w] for (a, b), w in sorted(edges.items())])
                    for name, edges in edge_maps.items()}
    raw_counts = {(nodes[i], nodes[j]): n for (i, j), n in sorted(layers.structural_raw.items())}
    identity = checks["comparisons"][0]["identity"]
    deviations = [identity[rule]["identity_max_deviation"] for rule in ("T", "E")]
    if any(d is None or d > 1e-12 for d in deviations):
        raise ValueError("G2 - G1 = 0.25*(Q - P) identity failed at 1e-12")
    deviation = max(deviations)
    return {
        "layers": layers,
        "configs": configs,
        "checks": checks,
        "graphs": graphs,
        "edge_maps": edge_maps,
        "graph_hashes": graph_hashes,
        "structural_counts": raw_counts,
        "identity_max_deviation": deviation,
        "graph_hash": digest(graph_hashes),
        "indices": indices,
    }


def synthetic_partition(snapshot: Stage8Snapshot, extraction: dict, graphs: dict,
                        config: str, seed: int, attempt: int, case_code: str) -> dict:
    """Leiden integration + diagnostics for one rehearsal attempt."""
    if config not in CONFIGS:
        raise ValueError(f"unsupported configuration {config!r}")
    rule = CONFIGS[config]
    nodes = list(extraction["inputs"].class_ids)
    edges = [(a, b, w) for (a, b), w in sorted(graphs["edge_maps"][config].items())]
    graph_hash = graphs["graph_hashes"][config]
    from .stage8_ledger import synthetic_run_id
    skeleton = {
        "run_id": synthetic_run_id(case_code, config, seed, attempt),
        "case": snapshot.identity["case"],
        "revision": snapshot.identity["source_revision"],
        "config": config,
        "graph": config,
        "rule": rule,
        "seed": seed,
        "attempt": attempt,
        "graph_hash": graph_hash,
        "edge_count": len(edges),
        "case_code": case_code,
        "extraction_sha256": extraction["hash"],
    }
    if not edges:
        return dict(skeleton, status="unavailable", reason="required layer unavailable")
    try:
        vector, modularity, _ = partition_edges(nodes, edges, seed)
    except (ValueError, RuntimeError) as exc:
        return dict(skeleton, status="failure", reason=str(exc))
    partition = Partition(
        skeleton["case"], skeleton["revision"], config, rule, seed, attempt,
        tuple(nodes), tuple(vector),
    )
    scoring_rule = "E" if rule == "E" else "T"
    writers = {c: sorted(v) for c, v in extraction["inputs"].writers[scoring_rule].items()}
    writers_by_entity: dict[str, list[str]] = {}
    for class_id, entities in sorted(writers.items()):
        for entity in entities:
            writers_by_entity.setdefault(entity, []).append(class_id)
    readers = extraction["reads"]
    from .connectivity_report import build_connectivity_report, frozen_groups
    profile = build_connectivity_report(nodes, graphs["graphs"]["G0"],
                                        extraction["inputs"].writers[scoring_rule],
                                        extraction["inputs"].entity_context)
    groups = frozen_groups(profile)
    diagnostics = compute_partition_diagnostics(
        nodes, partition.membership, graphs["structural_counts"],
        writers_by_entity, readers, groups, g0_edges=graphs["graphs"]["G0"],
    )
    external = separation_mixing(nodes, extraction["labels"].labelled, partition.membership)
    external["unavailable_reasons"] = {
        k: "no eligible labelled pairs" for k in ("separation_rate", "mixing_rate")
        if external[k] is None
    }
    metrics = {k: (diagnostics | external)[k] for k in RATES}
    metrics.update({k: diagnostics["subset_rates"][k]["split_rate"] for k in SUBSETS})
    return dict(
        skeleton,
        status="success",
        reason="",
        scoring_rule=scoring_rule,
        membership=list(vector),
        membership_hash=partition.fingerprint,
        modularity=modularity,
        communities=diagnostics["community_count"],
        diagnostics=diagnostics,
        architecture=external,
        metrics=metrics,
    )


class FormalStageAdapter:
    """Explicit refusal point for all formal extraction/graph/partition work."""

    def __init__(self, protocol_dir: Path, authorization_path: Path | None = None):
        self.protocol_dir = Path(protocol_dir)
        self.authorization_path = authorization_path

    def run(self, *args, **kwargs):
        gate = assert_stage8_authorized(self.protocol_dir, self.authorization_path)
        raise FormalExecutionBlocked("Formal Stage 8 adapter is not implemented: " + str(gate))
