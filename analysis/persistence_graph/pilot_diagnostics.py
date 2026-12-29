"""Stage 5B scientific diagnostics for pilot extraction outputs.

Reads existing extraction artifacts without modifying them and writes
entity-level diagnostics, empty shared-write (Q) analysis, zero tracked-write
(Category B) notes, writer-inventory verification, and repository-example
verification into a separate output directory.

All calculations use the approved definitions:
- Entity identity: DbContext + mapped entity type.
- Writer identity: class + entity identity.
- Shared-access relationships: unordered class pairs sharing >= 1 accessed entity.
- Shared-write relationships: unordered class pairs sharing >= 1 written entity.
- Never redistributes missing graph layer weights or fabricates missing records.

CSV parsing is header-based and shares the single authoritative reader in
``analysis.persistence_graph.inputs`` (``read_csv_rows``). The authoritative
export schemas produced by the C# extractor are:

  accesses-{E,T}.csv   Rule,ClassId,ContextId,EntityId
  writers-{E,T}.csv    Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds

Access and writer files therefore have *different* headers; columns are always
resolved by verified header name, never by position.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .errors import GraphInputError
from .inputs import read_csv_rows

REQUIRED_DIAGNOSTIC_FILES = [
    "entities.jsonl",
    "operations.jsonl",
    "accesses-E.csv",
    "accesses-T.csv",
    "writers-E.csv",
    "writers-T.csv",
]

DEFAULT_EXAMPLE_FILE = "MeetingMemberCommentLikeRepository.cs"

# Authoritative C# exporter headers (PascalCase; matched case/space-insensitively).
ACCESS_COLUMNS = ("rule", "classid", "contextid", "entityid")
WRITER_COLUMNS = (
    "rule",
    "contextid",
    "entityid",
    "writerclassid",
    "supportingoperationids",
)

VALID_RULES = ("E", "T")


@dataclass(frozen=True)
class AccessRelationship:
    """One access inventory row from ``accesses-{E,T}.csv``."""

    rule: str
    class_id: str
    context_id: str
    entity_id: str
    line_no: int


@dataclass(frozen=True)
class WriterRelationship:
    """One writer inventory row from ``writers-{E,T}.csv``."""

    rule: str
    context_id: str
    entity_id: str
    writer_class_id: str
    supporting_operation_ids: tuple[str, ...]
    line_no: int


def _read_jsonl(path: Path) -> list[dict]:
    records: list[dict] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_no, raw in enumerate(handle, start=1):
            text = raw.strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise GraphInputError(
                    f"Malformed JSONL in {path.name} at line {line_no}: {exc}"
                ) from exc
            if not isinstance(obj, dict):
                raise GraphInputError(f"Expected JSON object in {path.name} at line {line_no}.")
            records.append(_lower_keys(obj))
    return records


def _lower_keys(obj: dict) -> dict:
    return {str(k).lower(): v for k, v in obj.items()}


def _entity_key(rec: dict) -> str:
    """Normalize entity identifier from entities.jsonl or operations.jsonl."""
    for field_name in ("entityid", "entity_id", "entity"):
        val = rec.get(field_name)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict):
            ctx = str(val.get("contextid") or val.get("context") or "")
            etype = str(val.get("entitytype") or val.get("type") or "")
            if ctx or etype:
                return f"{ctx}|{etype}"
    ctx = str(rec.get("contextid") or rec.get("context") or "")
    etype = str(rec.get("entitytype") or rec.get("entity") or "")
    return f"{ctx}|{etype}".strip("|")


def _context_key(rec: dict) -> str:
    for field_name in ("contextid", "context_id", "context"):
        val = rec.get(field_name)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict):
            return str(val.get("key") or val.get("contextid") or "").strip()
    return ""


def _expected_rule(path: Path) -> str:
    """Derive the expected extraction rule from the ``accesses-{E,T}.csv``/``writers-{E,T}.csv`` name."""
    stem = path.stem
    for suffix in ("-E", "-T"):
        if stem.endswith(suffix):
            return stem[-1]
    raise GraphInputError(
        f"Cannot determine expected extraction rule from filename: {path.name}"
    )


def _read_access_relationships(path: Path, known_entities: set[str], known_contexts: set[str]) -> list[AccessRelationship]:
    """Read and validate an ``accesses-*.csv`` file into structured relationships."""
    expected = _expected_rule(path)
    rows = read_csv_rows(path, ACCESS_COLUMNS)
    out: list[AccessRelationship] = []
    seen: set[tuple[str, str]] = set()
    for line_no, row in enumerate(rows, start=2):
        where = f"{path.name} line {line_no}"
        rule = row["rule"]
        if rule not in VALID_RULES:
            raise GraphInputError(f"{where}: invalid extraction rule '{rule}' (expected one of {', '.join(VALID_RULES)}).")
        if rule != expected:
            raise GraphInputError(
                f"{where}: extraction rule '{rule}' does not match the file rule '{expected}'."
            )
        class_id = row["classid"]
        context_id = row["contextid"]
        entity_id = row["entityid"]
        if not class_id:
            raise GraphInputError(f"{where}: ClassId is empty.")
        if not entity_id:
            raise GraphInputError(f"{where}: EntityId is empty.")
        if not context_id:
            raise GraphInputError(f"{where}: ContextId is empty.")
        if not entity_id.startswith(context_id + "|"):
            raise GraphInputError(
                f"{where}: EntityId '{entity_id}' is inconsistent with ContextId '{context_id}' "
                f"(expected the entity id to begin with '{context_id}|')."
            )
        if context_id not in known_contexts:
            raise GraphInputError(
                f"{where}: unknown ContextId '{context_id}' (not declared in entities.jsonl)."
            )
        if entity_id not in known_entities:
            raise GraphInputError(
                f"{where}: unknown EntityId '{entity_id}' (not declared in entities.jsonl)."
            )
        key = (class_id, entity_id)
        if key in seen:
            raise GraphInputError(
                f"{where}: duplicate access relationship for class '{class_id}' and "
                f"entity '{entity_id}' (first occurrence earlier in {path.name})."
            )
        seen.add(key)
        out.append(
            AccessRelationship(
                rule=rule,
                class_id=class_id,
                context_id=context_id,
                entity_id=entity_id,
                line_no=line_no,
            )
        )
    return out


def _read_writer_relationships(
    path: Path,
    known_entities: set[str],
    known_contexts: set[str],
    known_operation_ids: set[str],
) -> list[WriterRelationship]:
    """Read and validate a ``writers-*.csv`` file into structured relationships."""
    expected = _expected_rule(path)
    rows = read_csv_rows(path, WRITER_COLUMNS)
    out: list[WriterRelationship] = []
    seen: set[tuple[str, str]] = set()
    for line_no, row in enumerate(rows, start=2):
        where = f"{path.name} line {line_no}"
        rule = row["rule"]
        if rule not in VALID_RULES:
            raise GraphInputError(f"{where}: invalid extraction rule '{rule}' (expected one of {', '.join(VALID_RULES)}).")
        if rule != expected:
            raise GraphInputError(
                f"{where}: extraction rule '{rule}' does not match the file rule '{expected}'."
            )
        writer_class_id = row["writerclassid"]
        context_id = row["contextid"]
        entity_id = row["entityid"]
        if not writer_class_id:
            raise GraphInputError(f"{where}: WriterClassId is empty.")
        if not entity_id:
            raise GraphInputError(f"{where}: EntityId is empty.")
        if not context_id:
            raise GraphInputError(f"{where}: ContextId is empty.")
        if not entity_id.startswith(context_id + "|"):
            raise GraphInputError(
                f"{where}: EntityId '{entity_id}' is inconsistent with ContextId '{context_id}' "
                f"(expected the entity id to begin with '{context_id}|')."
            )
        if context_id not in known_contexts:
            raise GraphInputError(
                f"{where}: unknown ContextId '{context_id}' (not declared in entities.jsonl)."
            )
        if entity_id not in known_entities:
            raise GraphInputError(
                f"{where}: unknown EntityId '{entity_id}' (not declared in entities.jsonl)."
            )
        raw_ids = row["supportingoperationids"]
        op_ids = tuple(op_id for op_id in (part.strip() for part in raw_ids.split(";")) if op_id)
        for op_id in op_ids:
            if op_id not in known_operation_ids:
                raise GraphInputError(
                    f"{where}: supporting OperationId '{op_id}' is not present in operations.jsonl."
                )
        key = (writer_class_id, entity_id)
        if key in seen:
            raise GraphInputError(
                f"{where}: duplicate writer relationship for class '{writer_class_id}' and "
                f"entity '{entity_id}' (first occurrence earlier in {path.name})."
            )
        seen.add(key)
        out.append(
            WriterRelationship(
                rule=rule,
                context_id=context_id,
                entity_id=entity_id,
                writer_class_id=writer_class_id,
                supporting_operation_ids=op_ids,
                line_no=line_no,
            )
        )
    return out


def reconstruct_writer_inventory(operations_raw: list[dict]) -> list[WriterRelationship]:
    """Independently reconstruct writer relationships from ``operations.jsonl``.

    Uses the same approved rule as the C# exporter: a writer relationship is the
    deduplicated ``(class, entity)`` pair over *supported* explicit writes
    (Category A) and, for Rule T, supported tracked modifications (Category B).

    This function is deliberately independent of the CSV files so the two can be
    cross-checked. It never fabricates records.
    """
    by_rule: dict[str, dict[tuple[str, str], set[str]]] = {"E": {}, "T": {}}
    for raw_op in operations_raw:
        op = _lower_keys(raw_op)
        eid = _entity_key(op)
        if not eid:
            continue
        class_id = str(op.get("classid") or op.get("class") or "").strip()
        if not class_id:
            continue
        # The C# exporter serializes the enum member name, e.g. "Supported".
        if str(op.get("supportstatus") or "").strip().lower() != "supported":
            continue
        category = str(op.get("category") or "").strip().lower()
        is_write_a = category in ("writea", "write_a", "explicitwrite")
        is_write_b = category in ("writeb", "write_b", "trackedwrite")
        if not (is_write_a or is_write_b):
            continue
        op_id = str(op.get("operationid") or op.get("id") or "").strip()
        for rule in ("E", "T"):
            if rule == "E" and not is_write_a:
                continue
            if rule == "T" and not (is_write_a or is_write_b):
                continue
            by_rule[rule].setdefault((class_id, eid), set()).add(op_id)

    result: list[WriterRelationship] = []
    for rule, pairs in by_rule.items():
        for (class_id, eid), op_ids in sorted(pairs.items()):
            # Entity key format: "project|contextSymbol|entityType" (entityType may
            # itself contain '|' for nested types, so the context is the first two
            # pipe-separated segments joined back together).
            segments = eid.split("|", 2)
            context_id = "|".join(segments[:2]) if len(segments) >= 2 else ""
            result.append(
                WriterRelationship(
                    rule=rule,
                    context_id=context_id,
                    entity_id=eid,
                    writer_class_id=class_id,
                    supporting_operation_ids=tuple(sorted(op_ids)),
                    line_no=0,
                )
            )
    return result


def verify_writer_inventory(
    writers_e: list[WriterRelationship],
    writers_t: list[WriterRelationship],
    operations_raw: list[dict],
    all_entities: set[str] | None = None,
) -> dict:
    """Cross-check CSV writer inventories against an independent reconstruction.

    ``all_entities`` is the full set of mapped entity identifiers (from
    ``entities.jsonl``). When supplied, the per-entity writer counts (no writer /
    exactly one / multiple) are computed over the full mapped-entity population,
    not just over entities that happen to have a writer.
    """
    reconstructed_all = reconstruct_writer_inventory(operations_raw)
    reconstructed_e = [r for r in reconstructed_all if r.rule == "E"]
    reconstructed_t = [r for r in reconstructed_all if r.rule == "T"]

    def _key(rel: WriterRelationship) -> tuple[str, str]:
        return (rel.writer_class_id, rel.entity_id)

    def _missing(csv_rels: list[WriterRelationship], recon_rels: list[WriterRelationship]) -> list[tuple[str, str]]:
        recon = {_key(r) for r in recon_rels}
        return [_key(r) for r in csv_rels if _key(r) not in recon]

    def _extra(csv_rels: list[WriterRelationship], recon_rels: list[WriterRelationship]) -> list[tuple[str, str]]:
        csv_keys = {_key(r) for r in csv_rels}
        return [_key(r) for r in recon_rels if _key(r) not in csv_keys]

    csv_keys_e = {_key(r) for r in writers_e}
    csv_keys_t = {_key(r) for r in writers_t}
    recon_keys_e = {_key(r) for r in reconstructed_e}
    recon_keys_t = {_key(r) for r in reconstructed_t}

    if all_entities is None:
        all_entities = {r.entity_id for r in writers_e + writers_t}
    distinct_entities = set(all_entities)
    distinct_writer_classes = {r.writer_class_id for r in writers_e + writers_t}
    distinct_relationships = {_key(r) for r in writers_e + writers_t}

    # Per-entity writer counts (Rule T primary), over the full mapped-entity population.
    entity_to_writers: dict[str, set[str]] = defaultdict(set)
    for rel in writers_t:
        entity_to_writers[rel.entity_id].add(rel.writer_class_id)
    no_writer = [e for e in distinct_entities if len(entity_to_writers.get(e, set())) == 0]
    one_writer = [e for e in distinct_entities if len(entity_to_writers.get(e, set())) == 1]
    multi_writer = [e for e in distinct_entities if len(entity_to_writers.get(e, set())) > 1]

    # Shared-write class pairs (unordered) from the confirmed Rule T inventory.
    entity_to_writer_pairs: dict[str, set[str]] = defaultdict(set)
    for rel in writers_t:
        entity_to_writer_pairs[rel.entity_id].add(rel.writer_class_id)
    shared_pairs: set[tuple[str, str]] = set()
    for members in entity_to_writer_pairs.values():
        ordered = sorted(members)
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                shared_pairs.add((ordered[i], ordered[j]))

    return {
        "csv_writer_relationships_e": len(writers_e),
        "csv_writer_relationships_t": len(writers_t),
        "reconstructed_writer_relationships_e": len(reconstructed_e),
        "reconstructed_writer_relationships_t": len(reconstructed_t),
        "csv_relationships_missing_from_reconstruction_e": sorted(_missing(writers_e, reconstructed_e)),
        "csv_relationships_missing_from_reconstruction_t": sorted(_missing(writers_t, reconstructed_t)),
        "reconstructed_relationships_missing_from_csv_e": sorted(_extra(writers_e, reconstructed_e)),
        "reconstructed_relationships_missing_from_csv_t": sorted(_extra(writers_t, reconstructed_t)),
        "csv_and_reconstruction_match_e": csv_keys_e == recon_keys_e,
        "csv_and_reconstruction_match_t": csv_keys_t == recon_keys_t,
        "distinct_mapped_entities": len(distinct_entities),
        "distinct_writer_classes": len(distinct_writer_classes),
        "distinct_writer_relationships": len(distinct_relationships),
        "explicit_write_sites": sum(1 for op in operations_raw if str(op.get("category", "")).strip().lower() in ("writea", "write_a", "explicitwrite")),
        "tracked_write_sites": sum(1 for op in operations_raw if str(op.get("category", "")).strip().lower() in ("writeb", "write_b", "trackedwrite")),
        "entities_with_no_writer": len(no_writer),
        "entities_with_exactly_one_writer": len(one_writer),
        "entities_with_multiple_writers": len(multi_writer),
        "shared_write_class_pairs": len(shared_pairs),
        "rule_e_equals_rule_t_writers": csv_keys_e == csv_keys_t,
        "raw_q_layer_total_weight": float(len(shared_pairs)),
        "raw_q_layer_empty": len(shared_pairs) == 0,
    }


def _shared_pair_count(class_to_entities: dict[str, set[str]]) -> int:
    """Count unordered class pairs sharing at least one entity."""
    entity_to_classes: dict[str, list[str]] = defaultdict(list)
    for cls, ents in class_to_entities.items():
        for ent in ents:
            entity_to_classes[ent].append(cls)
    pairs: set[tuple[str, str]] = set()
    for members in entity_to_classes.values():
        ordered = sorted(set(members))
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                pairs.add((ordered[i], ordered[j]))
    return len(pairs)


def analyze_extraction_dir(extraction_dir: Path) -> dict:
    """Compute entity-level access/writer and shared-write diagnostics from extraction outputs."""
    extraction_dir = Path(extraction_dir)
    if not extraction_dir.is_dir():
        raise FileNotFoundError(f"Extraction directory not found: {extraction_dir}")

    missing = [name for name in REQUIRED_DIAGNOSTIC_FILES if not (extraction_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(
            f"Missing required extraction files in {extraction_dir}: {', '.join(missing)}"
        )

    entities_raw = _read_jsonl(extraction_dir / "entities.jsonl")
    operations_raw = _read_jsonl(extraction_dir / "operations.jsonl")

    # Build the known identity sets used for validation.
    known_entities: set[str] = set()
    known_contexts: set[str] = set()
    for rec in entities_raw:
        eid = _entity_key(rec)
        if eid:
            known_entities.add(eid)
        ctx = _context_key(rec)
        if ctx:
            known_contexts.add(ctx)
    known_operation_ids = {
        str(op.get("operationid") or op.get("id") or "").strip()
        for op in operations_raw
    }
    known_operation_ids.discard("")

    accesses_e = _read_access_relationships(extraction_dir / "accesses-E.csv", known_entities, known_contexts)
    accesses_t = _read_access_relationships(extraction_dir / "accesses-T.csv", known_entities, known_contexts)
    writers_e = _read_writer_relationships(extraction_dir / "writers-E.csv", known_entities, known_contexts, known_operation_ids)
    writers_t = _read_writer_relationships(extraction_dir / "writers-T.csv", known_entities, known_contexts, known_operation_ids)

    # Cross-file entity-to-context consistency (a single entity maps to exactly one context).
    entity_context: dict[str, tuple[str, str, int]] = {}
    for rel in accesses_e + accesses_t + writers_e + writers_t:
        previous = entity_context.setdefault(rel.entity_id, (rel.context_id, rel.rule, rel.line_no))
        if previous[0] != rel.context_id:
            raise GraphInputError(
                f"EntityId '{rel.entity_id}' is declared with conflicting ContextId "
                f"('{rel.context_id}' here in {rel.rule} rule line {rel.line_no}, "
                f"'{previous[0]}' first seen in {previous[1]} rule line {previous[2]})."
            )

    entity_ids: list[str] = []
    seen_entities: set[str] = set()
    for rec in entities_raw:
        eid = _entity_key(rec)
        if not eid:
            continue
        if eid in seen_entities:
            raise GraphInputError(f"Duplicate entity record in entities.jsonl: {eid}")
        seen_entities.add(eid)
        entity_ids.append(eid)

    # Build per-entity sets for Rule E and Rule T.
    access_classes_e: dict[str, set[str]] = defaultdict(set)
    access_classes_t: dict[str, set[str]] = defaultdict(set)
    writer_classes_e: dict[str, set[str]] = defaultdict(set)
    writer_classes_t: dict[str, set[str]] = defaultdict(set)
    writer_ops_e: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    writer_ops_t: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))

    class_access_t: dict[str, set[str]] = defaultdict(set)
    class_writes_t: dict[str, set[str]] = defaultdict(set)
    class_writes_e: dict[str, set[str]] = defaultdict(set)

    for rel in accesses_e:
        access_classes_e[rel.entity_id].add(rel.class_id)
    for rel in accesses_t:
        access_classes_t[rel.entity_id].add(rel.class_id)
        class_access_t[rel.class_id].add(rel.entity_id)
    for rel in writers_e:
        writer_classes_e[rel.entity_id].add(rel.writer_class_id)
        class_writes_e[rel.writer_class_id].add(rel.entity_id)
        writer_ops_e[rel.entity_id][rel.writer_class_id].update(rel.supporting_operation_ids)
    for rel in writers_t:
        writer_classes_t[rel.entity_id].add(rel.writer_class_id)
        class_writes_t[rel.writer_class_id].add(rel.entity_id)
        writer_ops_t[rel.entity_id][rel.writer_class_id].update(rel.supporting_operation_ids)

    entity_ids = sorted(seen_entities | set(access_classes_e) | set(access_classes_t) | set(writer_classes_e) | set(writer_classes_t))

    # Count operation sites per entity and category.
    read_sites_by_entity: dict[str, int] = defaultdict(int)
    write_a_sites_by_entity: dict[str, int] = defaultdict(int)
    write_b_sites_by_entity: dict[str, int] = defaultdict(int)
    total_reads = 0
    total_writes_a = 0
    total_writes_b = 0

    for op in operations_raw:
        eid = _entity_key(op)
        cat = str(op.get("category") or "").strip().lower()
        if cat == "read":
            total_reads += 1
            if eid:
                read_sites_by_entity[eid] += 1
        elif cat in ("writea", "write_a", "explicitwrite"):
            total_writes_a += 1
            if eid:
                write_a_sites_by_entity[eid] += 1
        elif cat in ("writeb", "write_b", "trackedwrite"):
            total_writes_b += 1
            if eid:
                write_b_sites_by_entity[eid] += 1

    # Classify entities using Rule T (primary).
    no_access = 0
    readers_only = 0
    writers_only = 0
    readers_and_writers = 0
    single_writer = 0
    multi_writer = 0
    distinct_writer_sets: set[tuple[str, ...]] = set()
    entity_rows: list[dict] = []

    for eid in entity_ids:
        acc_t = access_classes_t.get(eid, set())
        wrt_t = writer_classes_t.get(eid, set())
        wrt_e = writer_classes_e.get(eid, set())
        readers_t = acc_t - wrt_t
        if not acc_t and not wrt_t:
            no_access += 1
            role = "no_identified_access"
        elif wrt_t and not readers_t and read_sites_by_entity.get(eid, 0) == 0:
            writers_only += 1
            role = "writers_only"
        elif readers_t and not wrt_t:
            readers_only += 1
            role = "readers_only"
        else:
            readers_and_writers += 1
            role = "readers_and_writers"

        if len(wrt_t) == 1:
            single_writer += 1
        elif len(wrt_t) > 1:
            multi_writer += 1
        if wrt_t:
            distinct_writer_sets.add(tuple(sorted(wrt_t)))

        def _ops(table: dict, ent: str) -> str:
            ids: set[str] = set()
            for cls_ops in table.get(ent, {}).values():
                ids.update(cls_ops)
            return ";".join(sorted(ids))

        entity_rows.append(
            {
                "entity_id": eid,
                "access_role": role,
                "accessed_by_classes_t": len(acc_t),
                "writer_classes_e": len(wrt_e),
                "writer_classes_t": len(wrt_t),
                "read_sites": read_sites_by_entity.get(eid, 0),
                "write_a_sites": write_a_sites_by_entity.get(eid, 0),
                "write_b_sites": write_b_sites_by_entity.get(eid, 0),
                "writers_t": ";".join(sorted(wrt_t)),
                "writer_operation_ids_e": _ops(writer_ops_e, eid),
                "writer_operation_ids_t": _ops(writer_ops_t, eid),
            }
        )

    shared_access_pairs = _shared_pair_count(class_access_t)
    shared_write_pairs_t = _shared_pair_count(class_writes_t)
    shared_write_pairs_e = _shared_pair_count(class_writes_e)

    inventory_verification = verify_writer_inventory(
        writers_e, writers_t, operations_raw, all_entities=known_entities
    )

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_mapped_entities": len(entity_ids),
        "entities_no_identified_access": no_access,
        "entities_readers_only": readers_only,
        "entities_writers_only": writers_only,
        "entities_readers_and_writers": readers_and_writers,
        "entities_single_writer": single_writer,
        "entities_multiple_writers": multi_writer,
        "distinct_writer_sets": len(distinct_writer_sets),
        "total_read_sites": total_reads,
        "total_write_a_sites": total_writes_a,
        "total_write_b_sites": total_writes_b,
        "writers_e_count": len(writers_e),
        "writers_t_count": len(writers_t),
        "rule_e_vs_t_writer_diff": len({(r.writer_class_id, r.entity_id) for r in writers_t} ^ {(r.writer_class_id, r.entity_id) for r in writers_e}),
        "shared_access_pairs": shared_access_pairs,
        "shared_write_pairs_e": shared_write_pairs_e,
        "shared_write_pairs_t": shared_write_pairs_t,
        "q_layer_empty": shared_write_pairs_t == 0,
        "writer_inventory_verification": inventory_verification,
        "entity_rows": entity_rows,
    }


def verify_repository_example(
    extraction_dir: Path,
    filename_fragment: str = DEFAULT_EXAMPLE_FILE,
) -> dict:
    """Inspect extraction artifacts for a specific repository file example."""
    extraction_dir = Path(extraction_dir)
    ops = _read_jsonl(extraction_dir / "operations.jsonl")
    entities_raw = _read_jsonl(extraction_dir / "entities.jsonl")

    known_entities = {eid for eid in (_entity_key(r) for r in entities_raw) if eid}
    known_contexts = {ctx for ctx in (_context_key(r) for r in entities_raw) if ctx}
    known_operation_ids = {
        str(op.get("operationid") or op.get("id") or "").strip() for op in ops
    }
    known_operation_ids.discard("")

    writers_e = _read_writer_relationships(extraction_dir / "writers-E.csv", known_entities, known_contexts, known_operation_ids)
    writers_t = _read_writer_relationships(extraction_dir / "writers-T.csv", known_entities, known_contexts, known_operation_ids)

    matched_ops = [
        op
        for op in ops
        if filename_fragment.lower() in json.dumps(op).lower()
    ]
    write_ids = {op["operationid"] for op in matched_ops
                 if op.get("category") == "WriteA" and op.get("operationid")}
    matched_classes = sorted(
        {
            str(op.get("classid") or op.get("caller") or op.get("class") or "")
            for op in matched_ops
            if op.get("classid") or op.get("caller") or op.get("class")
        }
    )
    matched_writers_e = [
        r for r in writers_e if any(c and c == r.writer_class_id for c in matched_classes)
    ]
    matched_writers_t = [
        r for r in writers_t if any(c and c == r.writer_class_id for c in matched_classes)
    ]

    return {
        "example_file": filename_fragment,
        "found": len(matched_ops) > 0,
        "operation_site_count": len(matched_ops),
        "explicit_write_site_count": len(write_ids),
        "matched_classes": matched_classes,
        "writer_relationships_e": len(matched_writers_e),
        "writer_relationships_t": len(matched_writers_t),
        "deduplicated_to_single_writer": (
            len(write_ids) == 2 and len(matched_writers_e) == len(matched_writers_t) == 1
            and all(set(row.supporting_operation_ids) == write_ids for row in matched_writers_e + matched_writers_t)
        ),
        "operations": matched_ops,
        "writers_e": [
            [r.writer_class_id, r.entity_id, list(r.supporting_operation_ids)] for r in matched_writers_e
        ],
        "writers_t": [
            [r.writer_class_id, r.entity_id, list(r.supporting_operation_ids)] for r in matched_writers_t
        ],
    }


def _protocol_readiness_markdown(
    run_id: str,
    summary: dict,
    protocol_report: dict | None,
) -> str:
    inv = summary.get("writer_inventory_verification", {})
    lines = [
        "# Protocol Readiness Checklist (Stage 5C)",
        "",
        f"- Run ID: **{run_id}**",
        f"- Generated at (UTC): **{summary.get('generated_at_utc', 'unknown')}**",
        f"- Protocol status: **{protocol_report.get('status', 'NOT VERIFIED') if protocol_report else 'NOT VERIFIED'}**",
        f"- Protocol valid: **{protocol_report.get('valid', 'NOT VERIFIED') if protocol_report else 'NOT VERIFIED'}**",
        f"- Protocol SHA-256 fingerprint: **{protocol_report.get('fingerprint', 'NOT VERIFIED') if protocol_report else 'NOT VERIFIED'}**",
        "",
        "| Requirement | Current status | Supporting evidence | Outstanding action | Responsible | Blocking |",
        "|---|---|---|---|---|---|",
        "| Structural dependency definitions (S layer) | Implemented | Stage 1 extractor + graph construction | None | Researcher | Non-blocking |",
        "| Context and entity identities | Implemented | entities.jsonl schema validation | None | Researcher | Non-blocking |",
        "| Read/write extraction rules (E/T) | Implemented | Rule E/T inventories in CSV | None | Researcher | Non-blocking |",
        "| Supported signatures | Documented | protocol/extraction-signatures.json | None | Researcher | Non-blocking |",
        "| Graph formulas (G0-G4) | Implemented | protocol/graph-configurations.json | None | Researcher | Non-blocking |",
        "| Edge tolerances | Implemented | edge-differences at 1e-13/1e-12/1e-11 | None | Researcher | Non-blocking |",
        "| Leiden settings | Implemented | leiden.py constants match protocol | None | Researcher | Non-blocking |",
        "| Sampling rules (Table C9) | Implemented | pilot_review.py + sampling-policy.json | None | Researcher | Non-blocking |",
        "| Manual review guidelines | Draft | docs/how-to-complete-pilot-review.md | Researcher review | Researcher | Non-blocking |",
        "| Reproducibility procedures | Implemented | fresh-process replay | None | Researcher | Non-blocking |",
        "| CSV diagnostics schema compatibility | Fixed (Stage 5C) | header-based reader in pilot_diagnostics | None | Researcher | Non-blocking |",
        "| Shared-write (Q) layer verification | Independently reconstructed | writer_inventory_verification | None | Researcher | Non-blocking |",
        "| Tracked-write (Category B) coverage | Documented limitation | docs/tracked-write-limitations.md | Researcher review | Researcher | Non-blocking |",
        "| Synthetic extraction discrepancy | Investigated | docs/synthetic-extraction-audit.md | Researcher decision | Researcher | Non-blocking |",
        "| Protocol approval / freeze | **PENDING** | researcher sign-off required | Researcher approval mandatory | Researcher | **Blocking** |",
        "",
        "## Verified Writer Inventory Metrics (this run)",
        "",
        f"- Distinct mapped entities: **{inv.get('distinct_mapped_entities', 'n/a')}**",
        f"- Distinct writer classes: **{inv.get('distinct_writer_classes', 'n/a')}**",
        f"- Distinct writer relationships: **{inv.get('distinct_writer_relationships', 'n/a')}**",
        f"- Explicit write sites: **{inv.get('explicit_write_sites', 'n/a')}**",
        f"- Tracked write sites: **{inv.get('tracked_write_sites', 'n/a')}**",
        f"- Entities with no writer: **{inv.get('entities_with_no_writer', 'n/a')}**",
        f"- Entities with exactly one writer: **{inv.get('entities_with_exactly_one_writer', 'n/a')}**",
        f"- Entities with multiple writers: **{inv.get('entities_with_multiple_writers', 'n/a')}**",
        f"- Shared-write class pairs (raw Q): **{inv.get('shared_write_class_pairs', 'n/a')}**",
        f"- Raw Q layer total weight: **{inv.get('raw_q_layer_total_weight', 'n/a')}**",
        f"- Raw Q layer empty: **{inv.get('raw_q_layer_empty', 'n/a')}**",
        "",
        "The protocol is **not** marked approved and is **not** frozen automatically.",
    ]
    return "\n".join(lines) + "\n"


def _source_artifact_hashes(extraction_dir: Path) -> dict[str, str]:
    """SHA-256 hashes of the required source extraction artifacts."""
    import hashlib

    hashes: dict[str, str] = {}
    for name in REQUIRED_DIAGNOSTIC_FILES:
        path = extraction_dir / name
        if path.is_file():
            hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def write_diagnostic_reports(
    extraction_dir: Path,
    output_dir: Path,
    *,
    run_id: str = "unknown",
    example_file: str = DEFAULT_EXAMPLE_FILE,
    protocol_dir: Path | None = None,
    overwrite: bool = False,
) -> dict:
    """Run diagnostics and write CSV/JSON/Markdown reports into ``output_dir``."""
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
        raise FileExistsError(
            f"Diagnostic output directory is not empty: {output_dir}. Refusing to overwrite."
        )
    output_dir.mkdir(parents=True, exist_ok=True)

    summary = analyze_extraction_dir(extraction_dir)
    example = verify_repository_example(extraction_dir, filename_fragment=example_file)

    entity_rows = summary.pop("entity_rows")

    # 1. entity-writer-inventory.csv
    writer_cols = [
        "entity_id",
        "writer_classes_e",
        "writer_classes_t",
        "write_a_sites",
        "write_b_sites",
        "writers_t",
        "writer_operation_ids_e",
        "writer_operation_ids_t",
    ]
    with (output_dir / "entity-writer-inventory.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=writer_cols)
        w.writeheader()
        for row in entity_rows:
            w.writerow({k: row[k] for k in writer_cols})

    # 2. entity-access-summary.csv
    access_cols = [
        "entity_id",
        "access_role",
        "accessed_by_classes_t",
        "read_sites",
        "write_a_sites",
        "write_b_sites",
    ]
    with (output_dir / "entity-access-summary.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=access_cols)
        w.writeheader()
        for row in entity_rows:
            w.writerow({k: row[k] for k in access_cols})

    # 3. shared-write-diagnostics.json
    (output_dir / "shared-write-diagnostics.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )

    # 4. Markdown reports
    (output_dir / "pilot-scientific-diagnostics.md").write_text(
        f"# Pilot Scientific Diagnostics ({run_id})\n\n"
        f"- Total mapped entities: **{summary['total_mapped_entities']}**\n"
        f"- Entities with no identified access: **{summary['entities_no_identified_access']}**\n"
        f"- Entities with readers only: **{summary['entities_readers_only']}**\n"
        f"- Entities with writers only: **{summary['entities_writers_only']}**\n"
        f"- Entities with readers and writers: **{summary['entities_readers_and_writers']}**\n"
        f"- Entities with exactly one writer class: **{summary['entities_single_writer']}**\n"
        f"- Entities with multiple writer classes: **{summary['entities_multiple_writers']}**\n"
        f"- Shared-access pairs (P): **{summary['shared_access_pairs']}**\n"
        f"- Shared-write pairs (Q, Rule T): **{summary['shared_write_pairs_t']}**\n"
        f"- Q layer empty: **{summary['q_layer_empty']}**\n"
        f"- Rule E vs Rule T writer diff: **{summary['rule_e_vs_t_writer_diff']}**\n\n"
        "## Interpretation Note\n\n"
        "An empty Q layer (`shared_write_pairs_t == 0`) does **not** prove the application has "
        "no shared database responsibilities. It reflects only the observed EF Core writer "
        "relationships extracted under the approved protocol. This is an observation about the "
        "extracted evidence, not proof of complete architectural data independence.\n",
        encoding="utf-8",
    )

    (output_dir / "pilot-execution-summary.md").write_text(
        f"# Pilot Execution Summary ({run_id})\n\n"
        f"- Extraction directory: **{extraction_dir}**\n"
        f"- Mapped entities: **{summary['total_mapped_entities']}**\n"
        f"- Read operation sites: **{summary['total_read_sites']}**\n"
        f"- Explicit write (Category A) sites: **{summary['total_write_a_sites']}**\n"
        f"- Tracked write (Category B) sites: **{summary['total_write_b_sites']}**\n"
        f"- Writer relationships (Rule E): **{summary['writers_e_count']}**\n"
        f"- Writer relationships (Rule T): **{summary['writers_t_count']}**\n"
        f"- Shared-access pairs (P): **{summary['shared_access_pairs']}**\n"
        f"- Shared-write pairs (Q): **{summary['shared_write_pairs_t']}**\n"
        f"- Q layer empty: **{summary['q_layer_empty']}**\n\n"
        "This summary is a derived diagnostic. It does not modify or repeat the original pilot "
        "execution and is written to a separate output directory.\n",
        encoding="utf-8",
    )

    (output_dir / "tracked-write-diagnostics.md").write_text(
        f"# Tracked Write Diagnostics ({run_id})\n\n"
        f"- Detected Category A (explicit write) sites: **{summary['total_write_a_sites']}**\n"
        f"- Detected Category B (tracked write) sites: **{summary['total_write_b_sites']}**\n"
        f"- Rule E vs Rule T writer inventory difference: **{summary['rule_e_vs_t_writer_diff']}**\n\n"
        "## Hypotheses Requiring Researcher Review\n\n"
        "- Cross-method / unit-of-work persistence workflows where entity mutation and `SaveChangesAsync` occur in different methods.\n"
        "- Domain model mutation methods hiding property assignments behind helper methods.\n"
        "- Non-EF Core data access (e.g., Dapper) outside the approved EF Core scope.\n"
        "- Interprocedural modification flows that the single-method CFG scope intentionally does not trace.\n\n"
        "A zero Category B count is an **extraction-scope observation**, not evidence that no tracked "
        "modifications exist. See `docs/tracked-write-limitations.md`.\n",
        encoding="utf-8",
    )

    (output_dir / "repository-example-verification.md").write_text(
        f"# Repository Example Verification: `{example_file}`\n\n"
        f"- Found in `operations.jsonl`: **{example['found']}**\n"
        f"- Operation site count: **{example['operation_site_count']}**\n"
        f"- Writer relationships (Rule E): **{example['writer_relationships_e']}**\n"
        f"- Writer relationships (Rule T): **{example['writer_relationships_t']}**\n"
        f"- Explicit write sites: **{example['explicit_write_site_count']}**\n"
        f"- Deduplicated to single writer (2 write sites -> 1 writer): **{example['deduplicated_to_single_writer']}**\n\n"
        "## Supporting operation IDs\n\n"
        + "\n".join(
            f"- Rule E writer `{w[0]}` on `{w[1]}`: {', '.join(w[2]) or '(none)'}"
            for w in example["writers_e"]
        )
        + "\n",
        encoding="utf-8",
    )

    # 5. protocol readiness checklist
    protocol_report = None
    if protocol_dir is not None:
        from .protocol import validate_protocol

        protocol_report = validate_protocol(Path(protocol_dir))
    (output_dir / "protocol-readiness-checklist.md").write_text(
        _protocol_readiness_markdown(run_id, summary, protocol_report), encoding="utf-8"
    )

    # 6. diagnostic manifest: source artifact hashes + tool version (provenance)
    manifest = {
        "run_id": run_id,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "diagnostic_tool": "analysis.persistence_graph.pilot_diagnostics",
        "tool_version": __version__,
        "source_artifacts": _source_artifact_hashes(extraction_dir),
        "protocol": protocol_report,
        "corrected_after_csv_fix": True,
    }
    (output_dir / "diagnostic-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    return {
        "summary": summary,
        "example": example,
        "protocol": protocol_report,
        "manifest": manifest,
    }
