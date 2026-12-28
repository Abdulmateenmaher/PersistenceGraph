"""Stage 5B scientific diagnostics for pilot extraction outputs.

Reads existing extraction artifacts without modifying them and writes
entity-level diagnostics, empty shared-write (Q) analysis, zero tracked-write
(Category B) notes, and repository-example verification into a separate output
directory.

All calculations use the approved definitions:
- Entity identity: DbContext + mapped entity type.
- Writer identity: class + entity identity.
- Shared-access relationships: unordered class pairs sharing >= 1 accessed entity.
- Shared-write relationships: unordered class pairs sharing >= 1 written entity.
- Never redistributes missing graph layer weights or fabricates missing records.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

REQUIRED_DIAGNOSTIC_FILES = [
    "entities.jsonl",
    "operations.jsonl",
    "accesses-E.csv",
    "accesses-T.csv",
    "writers-E.csv",
    "writers-T.csv",
]

DEFAULT_EXAMPLE_FILE = "MeetingMemberCommentLikeRepository.cs"


def _read_jsonl(path: Path) -> list[dict]:
    records: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, raw in enumerate(handle, start=1):
            text = raw.strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Malformed JSONL in {path} at line {line_no}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"Expected JSON object in {path} at line {line_no}.")
            records.append(obj)
    return records


def _read_csv_pairs(path: Path) -> list[tuple[str, str]]:
    """Read (class_id, entity_id) pairs from accesses-*.csv or writers-*.csv."""
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None or len(header) < 2:
            raise ValueError(f"CSV file missing required two-column header: {path}")
        for line_no, row in enumerate(reader, start=2):
            if not row or all(cell.strip() == "" for cell in row):
                continue
            if len(row) < 2:
                raise ValueError(f"Malformed CSV row in {path} at line {line_no}.")
            pair = (row[0].strip(), row[1].strip())
            if pair in seen:
                raise ValueError(f"Duplicate pair {pair} in {path} at line {line_no}.")
            seen.add(pair)
            pairs.append(pair)
    return pairs


def _entity_key(rec: dict) -> str:
    """Normalize entity identifier from entities.jsonl or operations.jsonl."""
    for field in ("entityId", "entity_id", "EntityId"):
        val = rec.get(field)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict):
            ctx = str(val.get("contextId") or val.get("context") or "")
            etype = str(val.get("entityType") or val.get("type") or "")
            if ctx or etype:
                return f"{ctx}|{etype}"
    ctx = str(rec.get("contextId") or rec.get("context") or "")
    etype = str(rec.get("entityType") or rec.get("entity") or "")
    return f"{ctx}|{etype}".strip("|")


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
    accesses_e = _read_csv_pairs(extraction_dir / "accesses-E.csv")
    accesses_t = _read_csv_pairs(extraction_dir / "accesses-T.csv")
    writers_e = _read_csv_pairs(extraction_dir / "writers-E.csv")
    writers_t = _read_csv_pairs(extraction_dir / "writers-T.csv")

    entity_ids: list[str] = []
    seen_entities: set[str] = set()
    for rec in entities_raw:
        eid = _entity_key(rec)
        if not eid:
            continue
        if eid in seen_entities:
            raise ValueError(f"Duplicate entity record in entities.jsonl: {eid}")
        seen_entities.add(eid)
        entity_ids.append(eid)

    # Build per-entity sets for Rule E and Rule T.
    access_classes_e: dict[str, set[str]] = defaultdict(set)
    access_classes_t: dict[str, set[str]] = defaultdict(set)
    writer_classes_e: dict[str, set[str]] = defaultdict(set)
    writer_classes_t: dict[str, set[str]] = defaultdict(set)

    class_access_t: dict[str, set[str]] = defaultdict(set)
    class_writes_t: dict[str, set[str]] = defaultdict(set)
    class_writes_e: dict[str, set[str]] = defaultdict(set)

    for cls, ent in accesses_e:
        access_classes_e[ent].add(cls)
        if ent not in seen_entities:
            seen_entities.add(ent)
            entity_ids.append(ent)
    for cls, ent in accesses_t:
        access_classes_t[ent].add(cls)
        class_access_t[cls].add(ent)
        if ent not in seen_entities:
            seen_entities.add(ent)
            entity_ids.append(ent)
    for cls, ent in writers_e:
        writer_classes_e[ent].add(cls)
        class_writes_e[cls].add(ent)
    for cls, ent in writers_t:
        writer_classes_t[ent].add(cls)
        class_writes_t[cls].add(ent)

    entity_ids.sort()

    # Count operation sites per entity and category.
    read_sites_by_entity: dict[str, int] = defaultdict(int)
    write_a_sites_by_entity: dict[str, int] = defaultdict(int)
    write_b_sites_by_entity: dict[str, int] = defaultdict(int)
    total_reads = 0
    total_writes_a = 0
    total_writes_b = 0

    for op in operations_raw:
        eid = _entity_key(op)
        cat = str(op.get("category") or op.get("Category") or "").strip().lower()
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
            }
        )

    shared_access_pairs = _shared_pair_count(class_access_t)
    shared_write_pairs_t = _shared_pair_count(class_writes_t)
    shared_write_pairs_e = _shared_pair_count(class_writes_e)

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
        "rule_e_vs_t_writer_diff": len(set(writers_t) ^ set(writers_e)),
        "shared_access_pairs": shared_access_pairs,
        "shared_write_pairs_e": shared_write_pairs_e,
        "shared_write_pairs_t": shared_write_pairs_t,
        "q_layer_empty": shared_write_pairs_t == 0,
        "entity_rows": entity_rows,
    }


def verify_repository_example(
    extraction_dir: Path,
    filename_fragment: str = DEFAULT_EXAMPLE_FILE,
) -> dict:
    """Inspect extraction artifacts for a specific repository file example."""
    extraction_dir = Path(extraction_dir)
    ops = _read_jsonl(extraction_dir / "operations.jsonl")
    writers_e = _read_csv_pairs(extraction_dir / "writers-E.csv")
    writers_t = _read_csv_pairs(extraction_dir / "writers-T.csv")

    matched_ops = [
        op
        for op in ops
        if filename_fragment.lower() in json.dumps(op).lower()
    ]
    matched_classes = sorted(
        {
            str(op.get("classId") or op.get("caller") or op.get("class") or "")
            for op in matched_ops
            if op.get("classId") or op.get("caller") or op.get("class")
        }
    )
    matched_writers_e = [p for p in writers_e if any(c and c in p[0] for c in matched_classes)]
    matched_writers_t = [p for p in writers_t if any(c and c in p[0] for c in matched_classes)]

    return {
        "example_file": filename_fragment,
        "found": len(matched_ops) > 0,
        "operation_site_count": len(matched_ops),
        "matched_classes": matched_classes,
        "writer_relationships_e": len(matched_writers_e),
        "writer_relationships_t": len(matched_writers_t),
        "deduplicated_to_single_writer": (
            len(matched_ops) == 2 and len(matched_writers_e) == 1 and len(matched_writers_t) == 1
        ),
        "operations": matched_ops,
        "writers_e": [list(p) for p in matched_writers_e],
        "writers_t": [list(p) for p in matched_writers_t],
    }


def write_diagnostic_reports(
    extraction_dir: Path,
    output_dir: Path,
    *,
    run_id: str = "unknown",
    example_file: str = DEFAULT_EXAMPLE_FILE,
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
        "relationships extracted under the approved protocol.\n",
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
        "- Non-EF Core data access (e.g., Dapper) outside the approved EF Core scope.\n",
        encoding="utf-8",
    )

    (output_dir / "repository-example-verification.md").write_text(
        f"# Repository Example Verification: `{example_file}`\n\n"
        f"- Found in `operations.jsonl`: **{example['found']}**\n"
        f"- Operation site count: **{example['operation_site_count']}**\n"
        f"- Writer relationships (Rule E): **{example['writer_relationships_e']}**\n"
        f"- Writer relationships (Rule T): **{example['writer_relationships_t']}**\n"
        f"- Deduplicated to single writer (2 sites -> 1 writer): **{example['deduplicated_to_single_writer']}**\n",
        encoding="utf-8",
    )

    return {"summary": summary, "example": example}
