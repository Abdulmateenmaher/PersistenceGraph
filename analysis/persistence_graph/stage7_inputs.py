"""Isolated, versioned Stage 6 projections. No importer for human evidence."""

import hashlib
import json
import tempfile
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from .accuracy import POLICY, Site
from .formal_sampling import draw_jellyfin_sample
from .inputs import ExtractionInputs
from .reference_labels import LabelRecord, validate_labels
from .reviewer_package import ANNOTATION_COLUMNS, write_reviewer_package
from .sampling_estimates import check_draw
from .stage6_cases import stable_file_id
from .stage6_evidence import sampling_records

SCHEMA = "persistencegraph.stage7.synthetic/1"
CASE = "SyntheticLedger"
REVISION = hashlib.sha256(b"fictional ledger fixture v1").hexdigest()[:40]
CONTEXT = "Fixture.LedgerContext"
PRESENTATION = 771  # fixture only
TYPES = ["Fixture.Invoice", "Fixture.Payment", "Fixture.Entry"]
NODES = {c: "Fixture|Ledger." + c for c in "ABCDEFGHIJKL"}
PATHS = {c: "Ledger/" + c + ".cs" for c in NODES}


def encode(data):
    return (
        json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    ).encode()


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


def entity(i):
    return CONTEXT + "|" + TYPES[i]


def fixture(identity):
    """Two explicit literal inventories. No derivation of reference labels from predictions."""
    predicted = [
        ("A", 1, "WriteA", 0),
        ("B", 2, "WriteA", 0),
        ("C", 3, "WriteA", 1),
        ("D", 4, "WriteA", 1),
        ("E", 5, "Read", 1),
        ("E", 6, "WriteB", 1),
        ("F", 7, "Read", 0),
    ]
    reference = [
        ("A", 1, "WriteA", 0),
        ("B", 2, "WriteA", 0),
        ("C", 3, "WriteA", 1),
        ("D", 4, "Read", 1),
        ("E", 5, "Read", 1),
        ("E", 6, "WriteB", 1),
        ("G", 8, "Unsupported", 2),
        ("I", 9, "WriteA", 2),
    ]
    calls = [
        {"siteid": f"s{i}", "caller": NODES[a], "target": NODES[b]}
        for i, (a, b) in enumerate(("AB", "BA", "AF", "CD", "DC", "CE", "BF", "GI", "JI", "KL"))
    ]
    files = {
        path: {
            "path": path,
            "file_id": stable_file_id(path),
            "eligible": True,
            "classes": [NODES[c]],
            "predicted_positive": c in "ABCDEF",
            "keyword_hit": c in "ABEGHIK",
            "known_example": False,
        }
        for c, path in PATHS.items()
    }
    frame = {
        "case": CASE,
        "revision": REVISION,
        "files": files,
        "operations": {},
        "class_ids": sorted(NODES.values()),
        "entities": {
            entity(i): {"EntityId": entity(i), "ContextId": CONTEXT, "EntityType": t}
            for i, t in enumerate(TYPES)
        },
        "census": None,
    }
    for c, line, family, i in predicted:
        oid = f"P{line}"
        frame["operations"][oid] = {
            "OperationId": oid,
            "File": PATHS[c],
            "ClassId": NODES[c],
            "MethodId": "Apply",
            "ContextId": CONTEXT,
            "EntityId": entity(i),
            "Span": "8:1-8:6" if family == "WriteB" else f"{line}:1-{line}:6",
            "Line": 8 if family == "WriteB" else line,
            "Category": family,
            "OperationKind": family,
            "SupportStatus": "Supported",
            "TrackingEvidenceKey": "b" if family == "WriteB" else None,
        }
    frame["episodes"] = {
        "b": {
            "EntityId": entity(1),
            "ContextId": CONTEXT,
            "LocalInstance": "payment",
            "RetrievalSite": "5:1-5:6",
            "ModificationLocations": ["6:1-6:6", "7:1-7:6"],
            "SaveSite": "8:1-8:6",
        }
    }
    draw = draw_jellyfin_sample(sampling_records(frame), cap_per_cell=3)
    cells = {p: k for k, cell in draw.cells.items() for p in cell["drawn"]}
    with tempfile.TemporaryDirectory() as tmp:
        package = write_reviewer_package(
            draw.drawn_paths(),
            Path(tmp) / "packet",
            analyst_mapping_path=Path(tmp) / "private.json",
            revision=REVISION,
            presentation_seed=PRESENTATION,
            cell_of_path=cells,
        )
    mapping = {k: package[k] for k in ("mapping", "revision", "presentation_seed", "second_review")}
    decisions = []
    for row in mapping["mapping"]:
        rid = row["reviewer_id"]
        base = {"reviewer_id": rid, "relative_path": f"files/{rid}/source.cs"}
        found = [r for r in reference if PATHS[r[0]] == row["relative_path"]]
        if not found:
            decisions.append(dict(base, explicit_negative_file="true"))
        for c, line, family, i in found:
            record = dict(
                base,
                explicit_negative_file="false",
                operation_index=str(line),
                class_or_record=NODES[c],
                method="Apply",
                source_span=f"{line}:1-{line}:6",
                source_line=str(line),
                context=CONTEXT,
                mapped_entity=TYPES[i],
                operation_family=family,
                unsupported_intent="Write" if family == "Unsupported" else "",
            )
            if family == "WriteB":
                record.update(assignment_spans="6:1-6:6;7:1-7:6", lookup_span="5:1-5:6", save_span="8:1-8:6",
                              source_span="8:1-8:6", source_line="8", local_instance="payment")
            decisions.append(record)
    modules = [
        asdict(
            LabelRecord(
                NODES[c],
                module,
                "synthetic specification",
                "fixture role",
                "assigned" if module else "shared",
                REVISION,
            )
        )
        for c, module in zip("ABCDEFG", ("East", "West", "East", "West", "East", "West", None))
    ]
    return {
        "identity": identity,
        "policy": POLICY,
        "interpolation": "synthetic-linear",
        "shuffle_index": "A",
        "frame": frame,
        "calls": calls,
        "mapping": mapping,
        "modules": modules,
        "decisions": decisions,
        "selection": {
            "revision": REVISION,
            "prediction_lock": digest(frame),
            "presentation_seed": PRESENTATION,
            "selection": draw.to_manifest(),
        },
        "decision_snapshot": digest(decisions),
        "possible_files": {
            entity(0): [PATHS[c] for c in "ABF"],
            entity(1): [PATHS[c] for c in "CDE"],
            entity(2): sorted(files),
        },
    }


def load_fixture(data, identity):
    """Accept exactly the compiled fixture, including policy and provenance, before scoring."""
    if encode(data) != encode(fixture(identity)):
        raise ValueError("untrusted or incompatible fixture, revision, policy or annotation snapshot")
    frame = data["frame"]
    nodes = frame["class_ids"]
    selection = data["selection"]["selection"]
    cells = check_draw(selection)
    paths = {p for row in cells.values() for p in row["drawn"]}
    mapping = {row["reviewer_id"]: row["relative_path"] for row in data["mapping"]["mapping"]}
    if set(mapping.values()) != paths or len(mapping) != len(paths):
        raise ValueError("mapping differs from selection")
    predictions, refs, negatives = [], [], []
    for oid, row in sorted(frame["operations"].items()):
        mapped = frame["entities"][row["EntityId"]]
        episode = frame["episodes"].get(row["TrackingEvidenceKey"], {})
        predictions.append(
            Site(
                oid,
                row["File"],
                row["Span"],
                row["ClassId"],
                row["ContextId"],
                mapped["EntityType"],
                row["Category"],
                method=row["MethodId"],
                save_span=episode.get("SaveSite", ""),
                changes=tuple(episode.get("ModificationLocations", [])),
                local=episode.get("LocalInstance", ""),
                lookup_span=episode.get("RetrievalSite", ""),
            )
        )
    for row in data["decisions"]:
        rid = row["reviewer_id"]
        path = mapping[rid]
        if set(row) - set(ANNOTATION_COLUMNS) or row["relative_path"] != f"files/{rid}/source.cs":
            raise ValueError("incompatible decision projection")
        if row["explicit_negative_file"] == "true":
            negatives.append(path)
            continue
        refs.append(
            Site(
                rid + "-" + row["operation_index"],
                path,
                row["source_span"],
                row["class_or_record"],
                row["context"],
                row["mapped_entity"],
                row["operation_family"],
                row["unsupported_intent"],
                row["method"],
                row.get("save_span", ""),
                tuple(row["assignment_spans"].split(";")) if "assignment_spans" in row else (),
                local=row.get("local_instance", ""),
                lookup_span=row.get("lookup_span", ""),
            )
        )
    for s in predictions + refs:
        if s.owner not in frame["files"][s.file]["classes"] or s.entity not in frame["entities"]:
            raise ValueError("site outside frozen frame")
    records = [LabelRecord(**x) for x in data["modules"]]
    if any(not r.source or not r.reason or r.revision != REVISION for r in records):
        raise ValueError("invalid label provenance")
    labels = validate_labels(nodes, records)
    if labels.unknown or labels.duplicates:
        raise ValueError("invalid label identities")
    accesses, writers, reads = {}, {}, defaultdict(set)
    for rule in "ET":
        a, w = defaultdict(set), defaultdict(set)
        for s in predictions:
            if s.family not in ("Read", "WriteA") and not (rule == "T" and s.family == "WriteB"):
                continue
            a[s.owner].add(s.entity)
            if s.write:
                w[s.owner].add(s.entity)
            else:
                reads[s.entity].add(s.owner)
        accesses[rule], writers[rule] = ({c: frozenset(ids) for c, ids in m.items()} for m in (a, w))
    inputs = ExtractionInputs(
        Path("."),
        {"frame": digest(frame)},
        nodes,
        {},
        data["calls"],
        accesses,
        writers,
        {e: x["ContextId"] for e, x in frame["entities"].items()},
    )
    return (
        inputs,
        {e: sorted(v) for e, v in reads.items()},
        labels,
        refs,
        [s for s in predictions if s.file in paths],
        sorted(paths),
        negatives,
    )
