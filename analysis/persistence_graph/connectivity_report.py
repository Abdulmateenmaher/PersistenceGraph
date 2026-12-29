"""Connectivity and writer diagnostics reporting (Stage 6, Proposal 4.8-4.9).

Reuses the Stage 3/4 ``connectivity`` core (G0 degree/strength/components and
entity groups A-D) and adds deterministic report records:

- per-writer rows: degree, strength, component, component size, isolation,
  and the entities it writes;
- per-entity rows for ALL entities with at least one writer: eligibility
  (group A: >= 2 writers), connected subset (B), spanning subset (C),
  isolated-writer subset (D, overlapping), writer-pair reachability in G0;
- component size distribution and zero-degree counts;
- indirect mediator/interface dispatch diagnostics (e.g. ``ISender.Send``):
  counted and listed separately, NEVER converted into G0 edges. Direct
  structural references and unresolved indirect calls stay distinct.

Empty populations are reported explicitly (empty lists / zero counts with
status flags), never silently dropped.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from .connectivity import compute_connectivity
from .layers import EdgeMap

MEDIATOR_TOKENS = ("isender", "mediator", "send")


def classify_indirect_calls(records: list[dict]) -> list[dict]:
    """Classifies unresolved indirect call records as diagnostics (never edges).

    Each record may carry caller/target/kind/call_name keys (case-insensitive).
    A record is a mediator/dispatch diagnostic when its kind mentions
    mediator/interface/indirect or the call name is a ``Send`` dispatch on an
    ``ISender``-like target; everything else is a generic unresolved indirect
    diagnostic. Caller/target class ids are preserved for traceability."""
    rows: list[dict] = []
    for idx, rec in enumerate(records):
        lowered = {str(k).lower(): v for k, v in rec.items()}
        kind = str(lowered.get("kind") or lowered.get("callkind") or lowered.get("reason") or "").strip()
        call_name = str(lowered.get("call_name") or lowered.get("callname")
                        or lowered.get("method") or lowered.get("evidence") or "").strip()
        target = str(lowered.get("target") or "").strip()
        caller = str(lowered.get("caller") or "").strip()
        haystack = f"{kind} {call_name} {target}".lower()
        is_mediator = (any(tok in haystack for tok in ("mediator", "interface", "indirect"))
                       or ("send" in call_name.lower() and "isender" in haystack))
        rows.append({
            "index": idx, "location": lowered.get("location"),
            "interface_dispatch": "interface" in haystack,
            "sender_send": "isender" in haystack and "send" in call_name.lower(), "caller": caller, "target": target,
            "kind": kind or "unresolved_indirect",
            "call_name": call_name,
            "category": "mediator_dispatch_diagnostic" if is_mediator else "unresolved_indirect_diagnostic",
            "counts_as_g0_edge": False,
        })
    return rows


def build_connectivity_report(class_ids: list[str], g0: EdgeMap | None,
                              writers_by_class: dict[str, frozenset[str]],
                              entity_context: dict[str, str],
                              *,
                              readers_by_class: dict[str, frozenset[str]] | None = None,
                              indirect_calls: list[dict] | None = None) -> dict:
    """Builds the full deterministic connectivity report (dict, JSON-ready)."""
    per_class, entities = compute_connectivity(class_ids, g0, writers_by_class, entity_context)

    writer_classes = sorted({c for c, ents in writers_by_class.items() if ents})
    entities_of_class: dict[str, list[str]] = {c: [] for c in writer_classes}
    for entity in entities:
        for writer in entity.writers:
            entities_of_class.setdefault(writer, []).append(entity.entity_id)

    neighbours = {c: [] for c in class_ids}
    for i, j in g0 or {}:
        neighbours[class_ids[i]].append(class_ids[j])
        neighbours[class_ids[j]].append(class_ids[i])
    writer_rows = []
    for class_id in writer_classes:
        info = per_class[class_id]
        writer_rows.append({
            "class_id": class_id, "neighbours": sorted(neighbours[class_id]),
            "degree": info.degree, "strength": info.strength,
            "component_id": info.component_id, "component_size": info.component_size,
            "isolated": info.isolated,
            "entities_written": sorted(entities_of_class.get(class_id, [])),
            "reads_entities": sorted((readers_by_class or {}).get(class_id, frozenset()))
            if readers_by_class else None,
        })

    entity_rows = []
    for entity in entities:
        pair_reachability = []
        writers = list(entity.writers)
        for i in range(len(writers)):
            for j in range(i + 1, len(writers)):
                a, b = writers[i], writers[j]
                pair_reachability.append({
                    "writer_a": a, "writer_b": b,
                    "same_component": per_class[a].component_id == per_class[b].component_id,
                    "both_isolated": per_class[a].isolated and per_class[b].isolated,
                })
        entity_rows.append({
            "entity_id": entity.entity_id, "context_id": entity.context_id,
            "writers": list(entity.writers), "writer_count": entity.writer_count,
            "eligible_group_a": entity.in_group_a,
            "connected_subset_b": entity.in_group_b,
            "spanning_subset_c": entity.in_group_c,
            "isolated_writer_subset_d": entity.in_group_d,
            "writer_pair_reachability": pair_reachability,
        })

    component_sizes = sorted(
        {info.component_id: info.component_size for info in per_class.values()}.values(),
        reverse=True)
    indirect = classify_indirect_calls(indirect_calls or [])
    return {
        "class_count": len(class_ids),
        "classes": [vars(per_class[c]) for c in class_ids],
        "isolated_classes": sorted(c.class_id for c in per_class.values() if c.isolated),
        "zero_degree_classes": sorted(c.class_id for c in per_class.values() if c.degree == 0),
        "component_count": len(component_sizes),
        "component_sizes_descending": component_sizes,
        "component_size_distribution": dict(sorted(Counter(component_sizes).items())),
        "writers": writer_rows,
        "entities": entity_rows,
        "group_counts": {
            "A_eligible_multi_writer": sum(1 for e in entities if e.in_group_a),
            "B_connected": sum(1 for e in entities if e.in_group_b),
            "C_spanning_components": sum(1 for e in entities if e.in_group_c),
            "D_isolated_writer": sum(1 for e in entities if e.in_group_d),
        },
        "indirect_dispatch_diagnostics": indirect,
        "indirect_counts_as_edges": False,
        "status": "OK" if class_ids else "EMPTY_POPULATION",
    }


ENTITY_CSV_COLUMNS = [
    "entity_id", "context_id", "writers", "writer_count", "eligible_group_a",
    "connected_subset_b", "spanning_subset_c", "isolated_writer_subset_d",
]
WRITER_CSV_COLUMNS = [
    "class_id", "degree", "strength", "component_id", "component_size", "isolated",
    "entities_written",
]


def write_connectivity_reports(report: dict, output_dir: Path, *, overwrite: bool = False) -> list[Path]:
    """Writes entities.csv, writers.csv and connectivity-report.json deterministically."""
    from .stage6_cases import ensure_empty_output_dir
    output_dir = ensure_empty_output_dir(Path(output_dir))
    with (output_dir / "entities.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ENTITY_CSV_COLUMNS)
        writer.writeheader()
        for row in report["entities"]:
            writer.writerow({
                "entity_id": row["entity_id"], "context_id": row["context_id"],
                "writers": ";".join(row["writers"]), "writer_count": row["writer_count"],
                "eligible_group_a": str(row["eligible_group_a"]).lower(),
                "connected_subset_b": str(row["connected_subset_b"]).lower(),
                "spanning_subset_c": str(row["spanning_subset_c"]).lower(),
                "isolated_writer_subset_d": str(row["isolated_writer_subset_d"]).lower(),
            })
    with (output_dir / "writers.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=WRITER_CSV_COLUMNS)
        writer.writeheader()
        for row in report["writers"]:
            writer.writerow({
                "class_id": row["class_id"], "degree": row["degree"],
                "strength": repr(float(row["strength"])),
                "component_id": row["component_id"], "component_size": row["component_size"],
                "isolated": str(row["isolated"]).lower(),
                "entities_written": ";".join(row["entities_written"]),
            })
    json_path = output_dir / "connectivity-report.json"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return [output_dir / "entities.csv", output_dir / "writers.csv", json_path]


def frozen_groups(report: dict) -> dict:
    """Project a pre-clustering report into the per-entity diagnostics interface."""
    return {row["entity_id"]: {"writers": tuple(row["writers"]),
                                "in_group_b": row["connected_subset_b"],
                                "in_group_c": row["spanning_subset_c"],
                                "in_group_d": row["isolated_writer_subset_d"]}
            for row in report["entities"]}
