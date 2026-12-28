"""Loading and strict validation of Stage 3 graph outputs (Stage 4 input).

Consumes the Stage 3 export directory unchanged: ``nodes.csv``, one edge CSV per
configuration (``G0.csv`` ... ``G4.csv`` plus the Rule E replay under ``rule-E/``),
``graph-summary.json`` availability/count records and ``graph-manifest.json`` output
hashes. Seven configurations are recognised, in canonical order:

  G0    shared structural baseline (S)          file G0.csv
  T-G1  Rule T G1 = 0.50S + 0.50P               file G1.csv
  T-G2  Rule T G2 = 0.50S + 0.25P + 0.25Q       file G2.csv
  T-G3  Rule T G3 = 0.75S + 0.125P + 0.125Q     file G3.csv
  T-G4  Rule T G4 = 0.25S + 0.375P + 0.375Q     file G4.csv
  E-G1  Rule E G1 replay                        file rule-E/G1.csv
  E-G2  Rule E G2 replay                        file rule-E/G2.csv

Rules enforced here (anything else fails fast with GraphInputError):

- every eligible class in nodes.csv is kept, in stable ordinal order, including
  isolated classes; an empty node set is rejected (no partition can be recorded);
- edge rows must reference known classes, must not be self-loops or duplicates
  (duplicates are detected after canonicalising endpoint order), and weights must
  be finite and positive (edge files store positive edges only);
- when graph-manifest.json is present it must parse, every listed output must exist
  with a matching SHA-256, and every graph file consumed here must be listed;
- when graph-summary.json records a configuration, its availability flag, positive
  pair count and weight sum must agree with the edge file; summary keys may use the
  Stage 3 names (G1, G1_E) or the Stage 4 names (T-G1, E-G1);
- a configuration recorded unavailable (or a header-only file with no summary
  record) stays unavailable. Missing data is never interpreted as an empty partition.

JSON keys are matched case-insensitively, mirroring the Stage 3 loader.
"""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .errors import GraphInputError
from .inputs import sha256_hex

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SUM_TOLERANCE = 1e-9


@dataclass(frozen=True)
class GraphConfigurationSpec:
    config_id: str  # Stage 4 canonical id, e.g. "T-G2"
    label: str  # graph label without rule, e.g. "G2"
    rule: str  # "S" (shared G0), "T" or "E"
    relative_path: str  # edge CSV inside the graph directory (POSIX separators)
    formula: str
    summary_keys: tuple[str, ...]  # accepted keys in graph-summary.json configurations


CONFIGURATION_SPECS: tuple[GraphConfigurationSpec, ...] = (
    GraphConfigurationSpec("G0", "G0", "S", "G0.csv", "S", ("G0", "S-G0")),
    GraphConfigurationSpec("T-G1", "G1", "T", "G1.csv", "0.50*S + 0.50*P", ("T-G1", "G1")),
    GraphConfigurationSpec("T-G2", "G2", "T", "G2.csv", "0.50*S + 0.25*P + 0.25*Q", ("T-G2", "G2")),
    GraphConfigurationSpec("T-G3", "G3", "T", "G3.csv", "0.75*S + 0.125*P + 0.125*Q", ("T-G3", "G3")),
    GraphConfigurationSpec("T-G4", "G4", "T", "G4.csv", "0.25*S + 0.375*P + 0.375*Q", ("T-G4", "G4")),
    GraphConfigurationSpec("E-G1", "G1", "E", "rule-E/G1.csv", "0.50*S + 0.50*P_E", ("E-G1", "G1_E")),
    GraphConfigurationSpec("E-G2", "G2", "E", "rule-E/G2.csv", "0.50*S + 0.25*P_E + 0.25*Q_E", ("E-G2", "G2_E")),
)

SPEC_BY_ID = {spec.config_id: spec for spec in CONFIGURATION_SPECS}

_ALIASES = {
    "G0": "G0",
    "SG0": "G0",
    "S-G0": "G0",
    "G1": "T-G1",
    "T-G1": "T-G1",
    "G2": "T-G2",
    "T-G2": "T-G2",
    "G3": "T-G3",
    "T-G3": "T-G3",
    "G4": "T-G4",
    "T-G4": "T-G4",
    "G1-E": "E-G1",
    "G1_E": "E-G1",
    "E-G1": "E-G1",
    "G2-E": "E-G2",
    "G2_E": "E-G2",
    "E-G2": "E-G2",
}


def normalize_configuration_id(token: str) -> str:
    """Maps a user token (any documented alias, any case) to a canonical configuration id."""
    key = str(token).strip().upper()
    if key in _ALIASES:
        return _ALIASES[key]
    valid = ", ".join(spec.config_id for spec in CONFIGURATION_SPECS)
    raise GraphInputError(f"Unknown graph configuration '{token}'. Valid configurations: {valid}")


def resolve_configuration_ids(selection=None) -> list[str]:
    """Resolves None / a comma-separated string / an iterable of tokens to canonical ids.

    Duplicates are dropped and the result is returned in canonical configuration order,
    so ledger ordering never depends on how the user typed the selection.
    """
    if selection is None:
        return [spec.config_id for spec in CONFIGURATION_SPECS]
    tokens: list[str] = []
    if isinstance(selection, str):
        tokens = selection.split(",")
    else:
        for item in selection:
            tokens.extend(str(item).split(","))
    resolved: set[str] = set()
    for token in tokens:
        if token.strip():
            resolved.add(normalize_configuration_id(token))
    if not resolved:
        raise GraphInputError("No graph configurations selected")
    return [spec.config_id for spec in CONFIGURATION_SPECS if spec.config_id in resolved]


@dataclass(frozen=True)
class LoadedEdge:
    class_a: str  # canonical endpoint order: class_a < class_b ordinally
    class_b: str
    weight: float


@dataclass
class LoadedGraph:
    spec: GraphConfigurationSpec
    available: bool
    unavailable_reason: str | None
    edges: tuple[LoadedEdge, ...]  # sorted by (class_a, class_b); empty when unavailable
    edge_weights: dict[tuple[str, str], float]
    isolated_class_ids: frozenset[str]  # no positive edge in this graph
    weight_sum: float
    file_hash: str | None  # SHA-256 of the edge CSV when the file exists


@dataclass
class LoadedGraphSet:
    input_dir: Path
    case: str | None
    class_ids: tuple[str, ...]  # ordinal order; every eligible class, isolated included
    isolated_g0: frozenset[str] | None  # from nodes.csv Isolated column, when present
    graphs: dict[str, LoadedGraph]  # canonical config id -> graph (selected configurations)
    input_hashes: dict[str, str]  # relative path -> SHA-256 hex, for every file read
    upstream_input_files: dict[str, str]  # Stage 2 hashes carried in graph-manifest.json


def _lower_keys(obj: dict) -> dict:
    return {str(k).lower(): v for k, v in obj.items()}


def _read_json_object(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise GraphInputError(f"Cannot read '{path.name}': {exc}") from exc
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GraphInputError(f"{path.name}: invalid JSON document: {exc}") from exc
    if not isinstance(obj, dict):
        raise GraphInputError(f"{path.name}: top-level value is not a JSON object")
    return obj


def _read_csv_rows(path: Path, required_columns: tuple[str, ...]) -> list[tuple[int, dict[str, str]]]:
    """Reads a CSV with case-insensitive headers; returns (line number, row) pairs."""
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise GraphInputError(f"{path.name}: missing header row")
            field_map = {(name or "").strip().lower(): name for name in reader.fieldnames}
            missing = [c for c in required_columns if c not in field_map]
            if missing:
                raise GraphInputError(f"{path.name}: missing required column(s): {', '.join(missing)}")
            rows: list[tuple[int, dict[str, str]]] = []
            for line_number, row in enumerate(reader, start=2):
                if None in row and row[None]:
                    raise GraphInputError(f"{path.name} line {line_number}: malformed row (too many fields)")
                rows.append(
                    (
                        line_number,
                        {(k or "").strip().lower(): (v if v is not None else "") for k, v in row.items() if k is not None},
                    )
                )
            return rows
    except OSError as exc:
        raise GraphInputError(f"Cannot read required input file '{path.name}': {exc}") from exc


def _parse_bool(value: str, where: str) -> bool:
    lowered = value.strip().lower()
    if lowered in ("true", "1"):
        return True
    if lowered in ("false", "0"):
        return False
    raise GraphInputError(f"{where}: expected true/false, got '{value}'")


def _verify_graph_manifest(input_dir: Path, manifest: dict) -> dict[str, str]:
    """Validates a graph-manifest.json outputs map and its SHA-256 hashes. Returns the outputs map."""
    outputs = manifest.get("outputs")
    if not isinstance(outputs, dict) or not outputs:
        raise GraphInputError("graph-manifest.json: missing or empty 'outputs' object (corrupted manifest)")
    verified: dict[str, str] = {}
    for relative, expected_hash in outputs.items():
        if not isinstance(relative, str) or not isinstance(expected_hash, str) or not _SHA256_RE.match(expected_hash):
            raise GraphInputError(f"graph-manifest.json: corrupted outputs entry for '{relative}'")
        parts = PurePosixPath(relative).parts
        if PurePosixPath(relative).is_absolute() or ".." in parts or relative.startswith(("/", "\\")):
            raise GraphInputError(f"graph-manifest.json: unsafe output path '{relative}'")
        target = input_dir.joinpath(*parts)
        if not target.is_file():
            raise GraphInputError(f"graph-manifest.json: listed output '{relative}' is missing from the graph directory")
        actual = sha256_hex(target.read_bytes())
        if actual != expected_hash:
            raise GraphInputError(
                f"graph-manifest.json: SHA-256 mismatch for '{relative}' "
                f"(manifest {expected_hash[:12]}..., file {actual[:12]}...); the graph directory was altered after construction"
            )
        verified[relative] = expected_hash
    return verified


def _summary_entry(configurations, spec: GraphConfigurationSpec):
    if not isinstance(configurations, dict):
        return None
    for key in spec.summary_keys:
        if key in configurations:
            entry = configurations[key]
            if not isinstance(entry, dict):
                raise GraphInputError(f"graph-summary.json: configuration '{key}' record is not an object")
            return entry
    return None


def _load_edges(path: Path, spec: GraphConfigurationSpec, known_classes: set[str]) -> tuple[tuple[LoadedEdge, ...], dict[tuple[str, str], float]]:
    rows = _read_csv_rows(path, ("classa", "classb", "weight"))
    edges: list[LoadedEdge] = []
    weights: dict[tuple[str, str], float] = {}
    for line_number, row in rows:
        where = f"{spec.relative_path} line {line_number}"
        class_a = row.get("classa", "")
        class_b = row.get("classb", "")
        if not class_a or not class_b:
            raise GraphInputError(f"{where}: ClassA and ClassB must both be non-empty")
        if class_a == class_b:
            raise GraphInputError(f"{where}: self-loop on '{class_a}' is not a valid graph edge")
        for class_id in (class_a, class_b):
            if class_id not in known_classes:
                raise GraphInputError(f"{where}: unknown class identifier '{class_id}' (not in nodes.csv)")
        canonical = (class_a, class_b) if class_a < class_b else (class_b, class_a)
        if canonical in weights:
            raise GraphInputError(f"{where}: duplicate edge for pair '{canonical[0]}' - '{canonical[1]}'")
        raw_weight = row.get("weight", "").strip()
        try:
            weight = float(raw_weight)
        except ValueError:
            raise GraphInputError(f"{where}: Weight '{raw_weight}' is not a number") from None
        if not math.isfinite(weight):
            raise GraphInputError(f"{where}: Weight '{raw_weight}' is not finite (NaN/infinite weights are rejected)")
        if weight <= 0.0:
            raise GraphInputError(f"{where}: Weight must be positive (edge files store positive edges only), got '{raw_weight}'")
        weights[canonical] = weight
        edges.append(LoadedEdge(canonical[0], canonical[1], weight))
    edges.sort(key=lambda e: (e.class_a, e.class_b))
    return tuple(edges), weights


def load_graphs(input_dir: Path, configurations=None) -> LoadedGraphSet:
    """Loads and validates the selected Stage 3 configurations from a graph directory."""
    input_dir = Path(input_dir)
    if not input_dir.is_dir():
        raise GraphInputError(f"Graph input directory '{input_dir}' does not exist or is not a directory")
    selected_ids = resolve_configuration_ids(configurations)

    nodes_path = input_dir / "nodes.csv"
    if not nodes_path.is_file():
        raise GraphInputError(f"Missing required graph input file 'nodes.csv' in '{input_dir}'")
    class_ids_in_file: list[str] = []
    isolated_g0_values: dict[str, bool] = {}
    has_isolated_column = False
    for line_number, row in _read_csv_rows(nodes_path, ("classid",)):
        class_id = row.get("classid", "")
        if not class_id:
            raise GraphInputError(f"nodes.csv line {line_number}: ClassId must be non-empty")
        if class_id in isolated_g0_values or class_id in class_ids_in_file:
            raise GraphInputError(f"nodes.csv line {line_number}: duplicate ClassId '{class_id}'")
        class_ids_in_file.append(class_id)
        if "isolated" in row:
            has_isolated_column = True
            isolated_g0_values[class_id] = _parse_bool(row.get("isolated", ""), f"nodes.csv line {line_number} Isolated")
    if not class_ids_in_file:
        raise GraphInputError(
            "nodes.csv contains no eligible classes; refusing to partition an empty node set "
            "(an upstream extraction with no production classes is incomplete evidence)"
        )
    class_ids = tuple(sorted(class_ids_in_file))
    known_classes = set(class_ids)
    isolated_g0 = frozenset(cid for cid, flag in isolated_g0_values.items() if flag) if has_isolated_column else None

    input_hashes: dict[str, str] = {"nodes.csv": sha256_hex(nodes_path.read_bytes())}

    summary: dict | None = None
    summary_path = input_dir / "graph-summary.json"
    if summary_path.is_file():
        summary = _read_json_object(summary_path)
        input_hashes["graph-summary.json"] = sha256_hex(summary_path.read_bytes())
        summary_nodes = summary.get("nodes")
        if summary_nodes is not None:
            if isinstance(summary_nodes, bool) or not isinstance(summary_nodes, int) or summary_nodes != len(class_ids):
                raise GraphInputError(
                    f"graph-summary.json: nodes={summary_nodes!r} disagrees with nodes.csv ({len(class_ids)} classes)"
                )

    manifest: dict | None = None
    manifest_outputs: dict[str, str] | None = None
    upstream_input_files: dict[str, str] = {}
    manifest_path = input_dir / "graph-manifest.json"
    if manifest_path.is_file():
        manifest = _read_json_object(manifest_path)
        input_hashes["graph-manifest.json"] = sha256_hex(manifest_path.read_bytes())
        manifest_outputs = _verify_graph_manifest(input_dir, manifest)
        raw_upstream = manifest.get("inputFiles")
        if raw_upstream is not None:
            if not isinstance(raw_upstream, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in raw_upstream.items()
            ):
                raise GraphInputError("graph-manifest.json: 'inputFiles' must map file names to SHA-256 hashes")
            upstream_input_files = dict(raw_upstream)

    case: str | None = None
    for source in (summary, manifest):
        if source is not None and isinstance(source.get("case"), str) and source["case"]:
            if case is not None and source["case"] != case:
                raise GraphInputError(
                    f"inconsistent case identifiers: '{case}' vs '{source['case']}' across graph-summary.json/graph-manifest.json"
                )
            case = source["case"]

    summary_configurations = summary.get("configurations") if summary is not None else None
    if summary_configurations is not None and not isinstance(summary_configurations, dict):
        raise GraphInputError("graph-summary.json: 'configurations' must be an object")

    graphs: dict[str, LoadedGraph] = {}
    for config_id in selected_ids:
        spec = SPEC_BY_ID[config_id]
        entry = _summary_entry(summary_configurations, spec)
        path = input_dir.joinpath(*PurePosixPath(spec.relative_path).parts)
        file_hash = sha256_hex(path.read_bytes()) if path.is_file() else None
        if file_hash is not None:
            input_hashes[spec.relative_path] = file_hash
        if manifest_outputs is not None and file_hash is not None and spec.relative_path not in manifest_outputs:
            raise GraphInputError(
                f"graph-manifest.json does not list '{spec.relative_path}'; inconsistent graph inventory"
            )
        if file_hash is None:
            if entry is not None and entry.get("available") is True:
                raise GraphInputError(
                    f"{spec.relative_path}: graph-summary.json records this configuration as available "
                    "but the edge file is missing; inconsistent graph inventory"
                )
            graphs[config_id] = LoadedGraph(
                spec=spec, available=False,
                unavailable_reason="graph file missing and configuration not recorded available",
                edges=(), edge_weights={}, isolated_class_ids=frozenset(known_classes),
                weight_sum=0.0, file_hash=None,
            )
            continue

        edges, edge_weights = _load_edges(path, spec, known_classes)
        weight_sum = math.fsum(e.weight for e in edges)
        if entry is not None:
            available_flag = entry.get("available")
            if not isinstance(available_flag, bool):
                raise GraphInputError(
                    f"graph-summary.json: configuration '{spec.config_id}' has no boolean 'available' flag"
                )
            positive_pairs = entry.get("positivePairs")
            if positive_pairs is not None:
                if isinstance(positive_pairs, bool) or not isinstance(positive_pairs, int) or positive_pairs != len(edges):
                    raise GraphInputError(
                        f"graph-summary.json: {spec.config_id} positivePairs={positive_pairs!r} disagrees with "
                        f"{spec.relative_path} ({len(edges)} edge rows)"
                    )
            recorded_sum = entry.get("sum")
            if recorded_sum is not None:
                if isinstance(recorded_sum, bool) or not isinstance(recorded_sum, (int, float)) or not math.isfinite(float(recorded_sum)):
                    raise GraphInputError(f"graph-summary.json: {spec.config_id} sum is not a finite number")
                if edges and abs(float(recorded_sum) - weight_sum) > _SUM_TOLERANCE:
                    raise GraphInputError(
                        f"graph-summary.json: {spec.config_id} sum={recorded_sum} disagrees with "
                        f"{spec.relative_path} weight sum {weight_sum:.15g}"
                    )
            if not available_flag:
                if edges:
                    raise GraphInputError(
                        f"graph-summary.json records {spec.config_id} as unavailable but "
                        f"{spec.relative_path} contains {len(edges)} edges; inconsistent graph inventory"
                    )
                available, reason = False, "recorded unavailable in graph-summary.json"
            else:
                available, reason = True, None
        else:
            if edges:
                available, reason = True, None
            else:
                available, reason = False, "empty graph file (no positive edges) and no summary availability record"

        endpoints = {cid for edge in edges for cid in (edge.class_a, edge.class_b)}
        graphs[config_id] = LoadedGraph(
            spec=spec, available=available, unavailable_reason=reason,
            edges=edges, edge_weights=edge_weights,
            isolated_class_ids=frozenset(known_classes - endpoints),
            weight_sum=weight_sum, file_hash=file_hash,
        )

    if manifest_outputs is not None:
        for required in ("nodes.csv", "graph-summary.json"):
            if (input_dir / required).is_file() and required not in manifest_outputs:
                raise GraphInputError(
                    f"graph-manifest.json does not list '{required}'; inconsistent graph inventory"
                )

    return LoadedGraphSet(
        input_dir=input_dir,
        case=case,
        class_ids=class_ids,
        isolated_g0=isolated_g0,
        graphs=graphs,
        input_hashes=dict(sorted(input_hashes.items())),
        upstream_input_files=dict(sorted(upstream_input_files.items())),
    )
