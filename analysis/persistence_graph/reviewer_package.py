"""Blinded reviewer package for formal manual validation (Stage 6).

Builds a reviewer-facing package that cannot disclose automated predictions:
no extractor predictions, writer classifications, sampling-cell membership,
keyword-hit status, automated outcomes, graph partitions or known-outcome
information appear in reviewer materials (checked by token scan in tests).

Design:
- Opaque sequential reviewer identifiers (``REV-001`` ...) assigned in the
  analyst-supplied presentation order. The analyst must shuffle that order
  beforehand (e.g. from the sampling draw); identifiers encode nothing else.
- Reviewer directory: generic instructions, a strictly blank annotation form
  and a strictly blank timing form (identity columns only; no group/cell/
  keyword/prediction columns), an optional copy of each source file under its
  opaque identifier, and a reviewer-safe manifest (no cell information).
- Analyst mapping (reviewer id <-> path <-> sampling cell) is written ONLY to
  a separate analyst path that must lie outside the reviewer directory.
- Overwrite protection: a non-empty reviewer directory is refused.

Human observations are never fabricated: every human field is blank.
"""

from __future__ import annotations

import csv
import json
import random
import re

from .review_packet import reviewer_index
from .stage6_evidence import source_file, write_new
from .stage6_reporting import hash_tree
from pathlib import Path

from .stage6_cases import ensure_empty_output_dir, fingerprint_file, normalize_relative_path

ANNOTATION_COLUMNS = [
    "reviewer_id", "relative_path", "operation_index", "class_or_record", "method",
    "source_line", "source_span", "context", "mapped_entity", "operation_family",
    "read_evidence", "explicit_write_evidence", "tracked_modification_evidence",
    "unsupported_operation_evidence", "unsupported_intent", "unresolved_evidence",
    "explicit_negative_file", "reviewer_notes", "review_date", "annotator", "confidence", "rationale",
    "lookup_span", "local_instance", "assignment_spans", "guard_evidence", "save_span",
]
TIMING_COLUMNS = [
    "reviewer_id", "relative_path", "start_time", "finish_time", "paused_minutes",
    "active_review_minutes", "identified_operations", "negative_file_indicator",
    "reviewer_notes",
]

# Tokens that must never appear in reviewer-generated materials. Copied source
# files under files/ are excluded from the scan (they are the object of review).
FORBIDDEN_REVIEWER_TOKENS = (
    "keyword hit", "keyword_hit", "prediction-positive", "prediction_positive",
    "predicted_positive", "sampling cell", "cell_label", '"C1"', '"C2"', '"C3"', '"C4"',
    '"contains_predictions": true', '"contains_sampling_cells": true',
    "extractor_prediction",
)


def _instructions_markdown(count: int) -> str:
    return (
        "# Manual Review Instructions\n\n"
        f"You are asked to review **{count}** source files, listed in `review-form.csv` "
        "and `timing-form.csv` by opaque review identifier.\n\n"
        "## Workflow\n\n"
        "1. Work through the files in the order listed. Read each whole file.\n"
        "2. Start timing for a file before you begin reading it, and record the "
        "start time in `timing-form.csv`.\n"
        "3. In `review-form.csv`, add one row per persistence operation you observe "
        "(you may add as many rows per file as needed). Record the class or record, "
        "method, source line/span, context, mapped entity and operation family, "
        "with brief evidence in the evidence columns.\n"
        "4. If a file contains no persistence operations, record `true` in "
        "`explicit_negative_file` for that file. A blank row is not a negative decision.\n"
        "5. Operations you cannot resolve from the source should be recorded under "
        "unsupported/unresolved evidence with a note, rather than omitted.\n"
        "6. Finish timing for the file: record finish time, paused minutes and active "
        "review minutes, the number of operations identified, and whether the file is "
        "a negative file.\n"
        "7. Complete your review independently. Do not look for automated analysis "
        "outputs concerning these files, and do not edit the review or timing forms "
        "for files you have already finished except to correct your own entries.\n\n"
        "## Evidence fields\n\n"
        "Use annotator, ISO review_date, confidence and rationale on every row. "
        "For each operation enter a sequential operation_index from 1, source_line and "
        "a one-based startLine:startColumn-endLine:endColumn span. Use Read, WriteA, WriteB, "
        "Unsupported or Unresolved and the corresponding evidence field. For an unsupported "
        "operation enter Read or Write in unsupported_intent. Leave uncertain bindings blank. "
        "For WriteB include lookup_span, local_instance, semicolon-separated assignment_spans, "
        "guard_evidence and save_span. Use the closing save as source_span for direct WriteB, "
        "one row per original local and lookup even when the save is shared. Keep aliases together. "
        "Preserve confirmed indirect omissions separately as unsupported writes with their assignment and save trace. "
        "Use ISO timestamps and decimal minutes. "
        "Mark both negative indicators true on a negative file and false otherwise.\n\n"
        "## Notes\n\n"
        "- EF Core operations only: distinguish them from other data-access approaches.\n"
        "- Attach/AttachRange alone supplies no write (Table C6). Category A requires "
        "qualifying explicit write evidence; Category B requires a tracked read, a "
        "mapped-property mutation, and a feasible later save through the same context.\n"
        "- Active review minutes must be non-negative.\n"
    )


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in fieldnames})


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def write_reviewer_package(selected_paths: list[str], output_dir: Path, *,
                           analyst_mapping_path: Path,
                           source_root: Path | None = None,
                           cell_of_path: dict[str, str] | None = None,
                           expected_hashes: dict[str, str] | None = None,
                           presentation_seed: int | None = None,
                           revision: str | None = None,
                           overwrite: bool = False) -> dict:
    """Writes the blinded reviewer package and the separate analyst mapping.

    ``selected_paths`` is the presentation order (already shuffled by the
    analyst). ``cell_of_path`` (analyst-only) is recorded solely in the analyst
    mapping file, never in reviewer materials. Returns the analyst mapping.
    """
    output_dir = Path(output_dir)
    analyst_mapping_path = Path(analyst_mapping_path)
    if overwrite:
        raise ValueError("review materials require a fresh directory")
    if _private_name(output_dir.name) or output_dir.is_symlink() or getattr(output_dir, "is_junction", lambda: False)():
        raise ValueError("review directory discloses private information")
    if _is_within(analyst_mapping_path, output_dir):
        raise ValueError("analyst mapping must be stored outside the reviewer directory")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in selected_paths:
        rel = normalize_relative_path(raw)
        if not rel:
            raise ValueError("selected paths must be non-empty")
        if rel in seen:
            raise ValueError(f"duplicate selected path: {rel}")
        seen.add(rel)
        normalized.append(rel)
    reviewer_index(normalized)
    if len(set(p.casefold() for p in normalized)) != len(normalized):
        raise ValueError("ambiguous source aliases")
    if presentation_seed is not None:
        if type(presentation_seed) is not int:
            raise ValueError("presentation_seed must be an integer")
        normalized.sort()
        random.Random(presentation_seed).shuffle(normalized)
    if cell_of_path is not None:
        unknown = set(cell_of_path) ^ seen
        if unknown or not all(cell in {"C1", "C2", "C3", "C4"} for cell in cell_of_path.values()):
            raise ValueError("cell mapping must cover the selection exactly with C1-C4")

    sources = {}
    if source_root is not None:
        for rel in normalized:
            path = source_file(Path(source_root), rel)
            content = path.read_bytes()
            if expected_hashes is not None and expected_hashes.get(rel) != fingerprint_file(path):
                raise ValueError("source fingerprint mismatch")
            sources[rel] = content
    elif expected_hashes is not None:
        raise ValueError("source root required for verified copies")
    ensure_empty_output_dir(output_dir)
    if analyst_mapping_path.exists() and not overwrite:
        raise FileExistsError(f"analyst mapping already exists: {analyst_mapping_path} (refusing to overwrite)")

    rows: list[dict] = []
    for index, rel in enumerate(normalized, start=1):
        rid = f"REV-{index:03d}"
        rows.append({"reviewer_id": rid, "relative_path": f"files/{rid}/source.cs"})
    (output_dir / "index.csv").write_bytes(reviewer_index([r["relative_path"] for r in rows]))

    _write_csv(output_dir / "review-form.csv", ANNOTATION_COLUMNS,
               [{**r, "operation_index": ""} for r in rows])
    _write_csv(output_dir / "timing-form.csv", TIMING_COLUMNS, rows)
    (output_dir / "reviewer-instructions.md").write_text(
        _instructions_markdown(len(rows)), encoding="utf-8")

    for row, rel in zip(rows, normalized):
        if sources:
            target = output_dir / row["relative_path"]
            target.parent.mkdir(parents=True)
            target.write_bytes(sources[rel])
            if expected_hashes is not None and fingerprint_file(target) != expected_hashes[rel]:
                raise ValueError("copy does not match source evidence")

    reviewer_manifest = {
        "package": "blinded-manual-review",
        "file_count": len(rows),
        "reviewer_ids": [r["reviewer_id"] for r in rows],
        "forms": ["review-form.csv", "timing-form.csv"],
        "instructions": "reviewer-instructions.md",
        "index": "index.csv",
        "contains_predictions": False,
        "contains_sampling_cells": False,
    }
    (output_dir / "package-manifest.json").write_text(
        json.dumps(reviewer_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    analyst_mapping = {
        "mapping": [
            {"reviewer_id": r["reviewer_id"], "relative_path": rel,
             "sampling_cell": (cell_of_path or {}).get(rel)}
            for r, rel in zip(rows, normalized)
        ],
        "revision": revision, "presentation_seed": presentation_seed,
        "blank_hashes": hash_tree(output_dir),
        "second_review": [r["reviewer_id"] for r in rows[4::5]],
        "note": "Analyst-only mapping. Keep outside the reviewer package.",
    }
    write_new(analyst_mapping_path, analyst_mapping)
    return analyst_mapping


def _private_name(name: str) -> bool:
    return bool(re.search(r"(?i)(?:^|[^a-z0-9])(?:c[1-4]|cell[ _-]*[1-4]|keyword|prediction|positive|negative|writer|graph|known|analyst)(?:$|[^a-z0-9])", name))


def scan_for_leakage(review_root: Path,
                     extra_forbidden_tokens: tuple[str, ...] = ()) -> list[dict]:
    """Scans reviewer-generated materials for forbidden disclosure tokens.

    Scans the instructions, both forms and the manifest (top-level files).
    Copied source files under ``files/`` are the object of review and are
    excluded. Returns a list of hits (empty = no leakage found)."""
    review_root = Path(review_root)
    tokens = [t.lower() for t in (*FORBIDDEN_REVIEWER_TOKENS, *extra_forbidden_tokens)]
    hits: list[dict] = []
    if _private_name(review_root.name):
        hits.append({"file": ".", "token": "private directory name"})
    for path in sorted(review_root.rglob("*")):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)() or _private_name(path.name):
            hits.append({"file": path.relative_to(review_root).as_posix(), "token": "unsafe name or link"})
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(review_root)
        if re.fullmatch(r"files/REV-\d{3,}/source\.cs", rel.as_posix()):
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            hits.append({"file": rel.as_posix(), "token": "unknown binary"})
            continue
        lowered = text.lower()
        for token in tokens:
            if token and token in lowered:
                hits.append({"file": rel.as_posix(), "token": token})
    return hits
