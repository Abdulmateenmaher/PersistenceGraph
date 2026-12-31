"""Stage 8 descriptive statistical aggregation over synthetic attempt ledgers.

Reuses the approved Stage 7 accuracy, writer-recovery, robustness and paired
statistics implementations. Unit of analysis remains the case (one application
revision); seeds are matched repetitions, never independent systems. No
significance tests, p-values or confidence intervals are produced.
"""

from __future__ import annotations

from collections import Counter

from . import stage7_evaluation
from .paired_statistics import UNIT_OF_ANALYSIS
from .robustness import summarize
from .stage6_reporting import SYNTHETIC_BANNER
from .stage7_inputs import digest

METRICS = (
    "split_rate", "crossing_rate", "reader_separation_rate", "largest_share",
    "singleton_share_of_communities", "separation_rate", "mixing_rate",
    "connected_b", "spanning_c", "isolated_writer_d",
)
PRIMARY = ("G0", "G1", "G2")


def aggregate(snapshot, extraction: dict, graphs: dict, ledger_rows: list[dict]) -> dict:
    """Aggregate a complete synthetic ledger into descriptive thesis-ready views."""
    observations = [
        {
            "case": row["case_code"],
            "config": row["graph"],
            "seed": row["seed"],
            "status": row["status"],
            "metrics": row.get("metrics") or {},
            "membership": row.get("membership"),
            "diagnostics": row.get("diagnostics") or {},
            "revision": snapshot.identity["source_revision"],
        }
        for row in ledger_rows
    ]
    robust = summarize(observations, list(METRICS))
    accuracy = stage7_evaluation.extraction(
        snapshot.data, extraction["refs"], extraction["predictions"],
        extraction["paths"], extraction["negatives"],
    )
    randomized = [
        dict(case_code=row["case_code"], config=row["graph"], seed=row["seed"],
             metric=item["metric"], control=item["control"])
        for row in ledger_rows if row["status"] == "success" and row["graph"] in PRIMARY
        for item in row.get("randomized", [])
    ]
    identity = graphs["checks"]["comparisons"][0]["identity"]
    comparisons = graphs["checks"]["comparisons"][0]["contrasts"]
    statuses = Counter(row["status"] for row in ledger_rows)
    nodes = list(extraction["inputs"].class_ids)
    s_layer = graphs["layers"].s or {}
    dataset = {
        "case": snapshot.identity["case"],
        "source_revision": snapshot.identity["source_revision"],
        "class_count": len(nodes),
        "resolved_structural_call_sites": len(extraction["inputs"].calls),
        "entity_count": len(extraction["inputs"].entity_context),
        "eligible_file_count": sum(1 for f in snapshot.data["frame"]["files"].values() if f["eligible"]),
        "reviewed_file_count": len(extraction["paths"]),
        "predicted_operation_sites": len(snapshot.data["frame"]["operations"]),
        "human_reference_decisions": len(snapshot.data["decisions"]),
        "independent_labelled_classes": extraction["labels"].to_dict()["labelled_count"],
        "independent_ambiguous_classes": extraction["labels"].to_dict()["ambiguous_count"],
        "independent_unassigned_classes": extraction["labels"].to_dict()["unassigned_count"],
    }
    return {
        "banner": SYNTHETIC_BANNER,
        "synthetic": True,
        "unit_of_analysis": UNIT_OF_ANALYSIS,
        "dataset": dataset,
        "class_ids": nodes,
        "normalized_s_layer": [
            {"class_a": nodes[i], "class_b": nodes[j], "weight": w}
            for (i, j), w in sorted(s_layer.items(), key=lambda item: (nodes[item[0][0]], nodes[item[0][1]]))
        ],
        "structural_raw": [
            {"class_a": a, "class_b": b, "count": n}
            for (a, b), n in sorted(graphs["structural_counts"].items())
        ],
        "ledger_sha256": digest(ledger_rows),
        "snapshot_sha256": snapshot.digest,
        "extraction_sha256": extraction["hash"],
        "graph_sha256": graphs["graph_hash"],
        "identity_max_deviation": graphs["identity_max_deviation"],
        "graph_identity": identity,
        "graph_comparisons": comparisons,
        "layer_availability": {
            "S": graphs["layers"].s is not None,
            "P_T": graphs["layers"].p_t is not None,
            "Q_T": graphs["layers"].q_t is not None,
            "P_E": graphs["layers"].p_e is not None,
            "Q_E": graphs["layers"].q_e is not None,
        },
        "status_counts": dict(sorted(statuses.items())),
        "attempts": len(ledger_rows),
        "descriptive": robust["descriptive"],
        "paired": robust["paired"],
        "reversals": robust["reversals"],
        "randomized": randomized,
        "accuracy": accuracy,
        "interpolation": snapshot.data["interpolation"],
        "matching_policy": snapshot.data["policy"],
    }
