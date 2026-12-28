"""Hand-built Stage 3 graph directories for Stage 4 tests.

Mirrors the real Stage 3 export layout (nodes.csv, edge CSVs, rule-E/ replay,
graph-summary.json, graph-manifest.json with SHA-256 output hashes) so loader and
pipeline tests exercise the actual formats. All expected values in the tests using
this helper are derived by hand from the inputs written here.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

# Stage 4 canonical id -> Stage 3 graph-summary.json key.
SUMMARY_KEYS = {
    "G0": "G0",
    "T-G1": "G1",
    "T-G2": "G2",
    "T-G3": "G3",
    "T-G4": "G4",
    "E-G1": "G1_E",
    "E-G2": "G2_E",
}

CONFIG_FILES = {
    "G0": "G0.csv",
    "T-G1": "G1.csv",
    "T-G2": "G2.csv",
    "T-G3": "G3.csv",
    "T-G4": "G4.csv",
    "E-G1": "rule-E/G1.csv",
    "E-G2": "rule-E/G2.csv",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _component_labels(class_ids, g0_edges):
    parent = {cid: cid for cid in class_ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b, _w in g0_edges or []:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    members: dict[str, list[str]] = {}
    for cid in class_ids:
        members.setdefault(find(cid), []).append(cid)
    labels = {}
    for group in members.values():
        label = min(group)
        for cid in group:
            labels[cid] = (label, len(group))
    return labels


def refresh_manifest(directory: Path, case: str = "fixture") -> dict:
    """(Re)writes graph-manifest.json hashing every other file currently present."""
    directory = Path(directory)
    outputs = {}
    for path in sorted(directory.rglob("*")):
        if path.is_file() and path.name != "graph-manifest.json":
            outputs[str(path.relative_to(directory)).replace("\\", "/")] = _sha256(path)
    manifest = {
        "tool": "persistence-graph build_graphs",
        "toolVersion": "0.1.0",
        "case": case,
        "inputFiles": {"classes.jsonl": "0" * 64},
        "outputs": outputs,
    }
    (directory / "graph-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def write_graph_dir(
    directory: Path,
    class_ids: list[str],
    edges_by_config: dict[str, list[tuple[str, str, float]] | None] | None = None,
    *,
    case: str = "fixture",
    available_empty: frozenset[str] = frozenset(),
) -> Path:
    """Writes a Stage 3 style graph directory.

    ``edges_by_config`` maps canonical configuration ids to (class_a, class_b, weight)
    triples; missing or None configurations are written header-only and recorded
    unavailable, like Stage 3. Configurations named in ``available_empty`` are
    recorded available with zero edges (a deliberately available empty graph).
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    edges_by_config = edges_by_config or {}
    labels = _component_labels(class_ids, edges_by_config.get("G0") or [])
    degree = {cid: 0 for cid in class_ids}
    strength = {cid: 0.0 for cid in class_ids}
    for a, b, w in edges_by_config.get("G0") or []:
        degree[a] += 1
        degree[b] += 1
        strength[a] += w
        strength[b] += w

    with (directory / "nodes.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["ClassId", "Project", "Symbol", "Degree", "Strength", "ComponentId", "ComponentSize", "Isolated", "AccessEntityCountT", "WriteEntityCountT"])
        for cid in class_ids:
            project, _, symbol = cid.partition("|")
            component_id, component_size = labels[cid]
            writer.writerow([cid, project, symbol, degree[cid], repr(strength[cid]), component_id, component_size, str(degree[cid] == 0).lower(), 0, 0])

    configurations = {}
    for config_id, summary_key in SUMMARY_KEYS.items():
        edges = edges_by_config.get(config_id)
        relative = CONFIG_FILES[config_id]
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for a, b, w in edges or []:
            canonical = (a, b) if a < b else (b, a)
            rows.append((canonical[0], canonical[1], float(w)))
        rows.sort()
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["ClassA", "ClassB", "Weight"])
            for a, b, w in rows:
                writer.writerow([a, b, repr(w)])
        available = bool(rows) or config_id in available_empty
        configurations[summary_key] = {
            "available": available,
            "positivePairs": len(rows),
            "sum": sum(w for _, _, w in rows) if available and rows else None,
        }

    summary = {"tool": "persistence-graph build_graphs", "case": case, "nodes": len(class_ids), "configurations": configurations}
    (directory / "graph-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    refresh_manifest(directory, case=case)
    return directory


def two_group_edges(within: float = 10.0, cross: float = 0.01):
    """Hand-derived two-group fixture edges for classes A1..A3 / B1..B3 (App|Ns.*)."""
    group_a = ["App|Ns.A1", "App|Ns.A2", "App|Ns.A3"]
    group_b = ["App|Ns.B1", "App|Ns.B2", "App|Ns.B3"]
    edges = []
    for group in (group_a, group_b):
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                edges.append((group[i], group[j], within))
    edges.append(("App|Ns.A3", "App|Ns.B1", cross))
    return edges
