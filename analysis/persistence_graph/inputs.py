"""Loading and validation of Stage 2 extraction outputs.

Inputs (produced by the C# extractor, consumed unchanged):
  classes.jsonl          one JSON object per eligible production class
  calls.jsonl            one JSON object per direct call site
  accesses-E.csv         Rule,ClassId,ContextId,EntityId
  accesses-T.csv         Rule,ClassId,ContextId,EntityId
  writers-E.csv          Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds
  writers-T.csv          Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds

JSON keys are matched case-insensitively (the C# extractor writes PascalCase names).
Anything malformed fails fast with GraphInputError; research inputs must be exact.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .errors import GraphInputError

REQUIRED_FILES = (
    "manifest.json",
    "classes.jsonl",
    "calls.jsonl",
    "accesses-E.csv",
    "accesses-T.csv",
    "writers-E.csv",
    "writers-T.csv",
)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _lower_keys(obj: dict) -> dict:
    return {str(k).lower(): v for k, v in obj.items()}


@dataclass
class ExtractionInputs:
    """Validated extraction outputs, ready for graph construction."""

    input_dir: Path
    input_hashes: dict[str, str]  # file name -> sha256 hex
    class_ids: list[str]  # sorted eligible class identifiers (node set)
    class_meta: dict[str, dict[str, str]]  # class id -> {"project":..., "symbol":...}
    calls: list[dict]  # normalized records with siteid/caller/target keys
    accesses: dict[str, dict[str, frozenset[str]]]  # rule -> class id -> entity id set
    writers: dict[str, dict[str, frozenset[str]]]  # rule -> class id -> entity id set
    entity_context: dict[str, str]  # entity id -> context id (validated consistent)
    ignored_call_sites: int = 0  # self-calls and calls outside the node set (set by layers)
    duplicate_call_records: int = 0  # exact SiteId repeats dropped while counting (set by layers)

    def accesses_of(self, rule: str, class_id: str) -> frozenset[str]:
        return self.accesses[rule].get(class_id, frozenset())

    def writers_of(self, rule: str, class_id: str) -> frozenset[str]:
        return self.writers[rule].get(class_id, frozenset())


def _read_jsonl(path: Path) -> list[dict]:
    records: list[dict] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise GraphInputError(f"Cannot read required input file '{path.name}': {exc}") from exc
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise GraphInputError(f"{path.name}:{line_number}: invalid JSON record: {exc}") from exc
        if not isinstance(obj, dict):
            raise GraphInputError(f"{path.name}:{line_number}: record is not a JSON object")
        records.append(_lower_keys(obj))
    return records


def _required_string(record: dict, key: str, where: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value:
        raise GraphInputError(f"{where}: field '{key}' must be a non-empty string")
    return value


def _read_classes(input_dir: Path) -> tuple[list[str], dict[str, dict[str, str]]]:
    records = _read_jsonl(input_dir / "classes.jsonl")
    meta: dict[str, dict[str, str]] = {}
    for idx, record in enumerate(records):
        where = f"classes.jsonl record {idx + 1}"
        class_id = _required_string(record, "classid", where)
        if class_id in meta:
            raise GraphInputError(f"{where}: duplicate ClassId '{class_id}'")
        project = record.get("project")
        symbol = record.get("symbol")
        if not (isinstance(project, str) and project and isinstance(symbol, str) and symbol):
            # Fall back to the ClassId encoding "Project|Symbol".
            if "|" not in class_id:
                raise GraphInputError(f"{where}: ClassId '{class_id}' has no '|' separator and no Project/Symbol fields")
            project, symbol = class_id.split("|", 1)
        meta[class_id] = {"project": project, "symbol": symbol}
    return sorted(meta.keys()), meta


def _read_calls(input_dir: Path) -> list[dict]:
    records = _read_jsonl(input_dir / "calls.jsonl")
    calls: list[dict] = []
    for idx, record in enumerate(records):
        where = f"calls.jsonl record {idx + 1}"
        calls.append(
            {
                "siteid": _required_string(record, "siteid", where),
                "caller": _required_string(record, "caller", where),
                "target": _required_string(record, "target", where),
            }
        )
    return calls


def read_csv_rows(path: Path, required_columns: tuple[str, ...]) -> list[dict[str, str]]:
    """Read a header-based CSV file into normalized ``{lowercased_column: value}`` rows.

    This is the single authoritative CSV reader for extractor exports, shared by the
    Stage 3 graph pipeline (``_read_csv``) and the Stage 5B pilot diagnostics module so
    that the two never maintain contradictory parsers.

    Guarantees (fail-fast, never silently degrades malformed input to an empty inventory):

    - Opens with ``utf-8-sig`` so a leading UTF-8 BOM is stripped (also tolerated on
      files written without one).
    - ``newline=""`` so quoted fields spanning multiple physical lines and Windows
      ``CRLF`` / POSIX ``LF`` endings are parsed identically.
    - Resolves columns by verified header name (case/whitespace-insensitive), never by
      position.
    - Rejects a missing header row, missing required columns and ambiguous duplicate
      header names.
    - Rejects rows with extra fields (detected through ``csv.DictReader``'s ``None``
      restkey) so a shifted or padded record is not silently misread.
    - Normalizes values to stripped strings (``None`` becomes ``""``).
    - All diagnostics include the filename and the 1-based physical line number.
    """
    try:
        handle = path.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise GraphInputError(f"Cannot read required input file '{path.name}': {exc}") from exc
    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise GraphInputError(f"{path.name}: missing header row")
        normalized_headers = [(name or "").strip().lower() for name in reader.fieldnames]
        if not all(normalized_headers):
            raise GraphInputError(f"{path.name}: header contains an empty column name")
        seen: set[str] = set()
        duplicates: list[str] = []
        for name in normalized_headers:
            if name in seen and name not in duplicates:
                duplicates.append(name)
            seen.add(name)
        if duplicates:
            raise GraphInputError(
                f"{path.name}: ambiguous duplicate header column(s): {', '.join(duplicates)}"
            )
        missing = [c for c in required_columns if c not in seen]
        if missing:
            raise GraphInputError(f"{path.name}: missing required column(s): {', '.join(missing)}")
        rows: list[dict[str, str]] = []
        for line_number, row in enumerate(reader, start=2):
            if None in row:
                extra = row[None]
                count = len(extra) if isinstance(extra, list) else 1
                raise GraphInputError(
                    f"{path.name} line {line_number}: malformed row with {count} extra "
                    f"value(s) beyond the declared header"
                )
            normalized = {
                (key or "").strip().lower(): (value.strip() if isinstance(value, str) else "")
                for key, value in row.items()
                if key is not None
            }
            rows.append(normalized)
        return rows


def _read_csv(path: Path, required_columns: tuple[str, ...]) -> list[dict[str, str]]:
    return read_csv_rows(path, required_columns)


def _load_access_sets(input_dir: Path, rule: str, known_classes: set[str], entity_context: dict[str, str]) -> dict[str, set[str]]:
    path = input_dir / f"accesses-{rule}.csv"
    rows = _read_csv(path, ("rule", "classid", "contextid", "entityid"))
    accesses: dict[str, set[str]] = {class_id: set() for class_id in known_classes}
    for line_number, row in enumerate(rows, start=2):
        where = f"{path.name} line {line_number}"
        if row.get("rule", "") != rule:
            raise GraphInputError(f"{where}: Rule '{row.get('rule')}' does not match file rule '{rule}'")
        class_id = row.get("classid", "")
        entity_id = row.get("entityid", "")
        context_id = row.get("contextid", "")
        if not class_id or not entity_id or not context_id:
            raise GraphInputError(f"{where}: ClassId, ContextId and EntityId must all be non-empty")
        if class_id not in known_classes:
            raise GraphInputError(f"{where}: unknown ClassId '{class_id}' (not in classes.jsonl)")
        previous = entity_context.setdefault(entity_id, context_id)
        if previous != context_id:
            raise GraphInputError(
                f"{where}: EntityId '{entity_id}' declared with conflicting ContextId "
                f"('{context_id}' here, '{previous}' elsewhere)"
            )
        accesses[class_id].add(entity_id)
    return accesses


def _load_writer_sets(
    input_dir: Path, rule: str, known_classes: set[str], entity_context: dict[str, str]
) -> dict[str, set[str]]:
    path = input_dir / f"writers-{rule}.csv"
    rows = _read_csv(path, ("rule", "contextid", "entityid", "writerclassid"))
    writers: dict[str, set[str]] = {class_id: set() for class_id in known_classes}
    for line_number, row in enumerate(rows, start=2):
        where = f"{path.name} line {line_number}"
        if row.get("rule", "") != rule:
            raise GraphInputError(f"{where}: Rule '{row.get('rule')}' does not match file rule '{rule}'")
        class_id = row.get("writerclassid", "")
        entity_id = row.get("entityid", "")
        context_id = row.get("contextid", "")
        if not class_id or not entity_id or not context_id:
            raise GraphInputError(f"{where}: WriterClassId, ContextId and EntityId must all be non-empty")
        if class_id not in known_classes:
            raise GraphInputError(f"{where}: unknown WriterClassId '{class_id}' (not in classes.jsonl)")
        previous = entity_context.setdefault(entity_id, context_id)
        if previous != context_id:
            raise GraphInputError(
                f"{where}: EntityId '{entity_id}' declared with conflicting ContextId "
                f"('{context_id}' here, '{previous}' elsewhere)"
            )
        writers[class_id].add(entity_id)
    return writers


def _validate_extraction_manifest(input_dir: Path, class_count: int) -> None:
    """Rejects missing/corrupt manifests and incomplete (compile-error) extractions.

    The extractor writes manifest.json with PascalCase keys and camelCase count keys;
    matching is case-insensitive. compileErrors must be a present non-negative integer;
    a productionClasses count, when recorded, must agree with classes.jsonl.
    """
    path = input_dir / "manifest.json"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise GraphInputError(f"Cannot read required input file 'manifest.json': {exc}") from exc
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise GraphInputError(f"manifest.json: invalid JSON document: {exc}") from exc
    if not isinstance(obj, dict):
        raise GraphInputError("manifest.json: top-level value is not a JSON object")
    manifest = _lower_keys(obj)

    notes = manifest.get("notes")
    if isinstance(notes, str) and "incompleteBuild" in notes:
        raise GraphInputError(
            "manifest.json: extraction is marked incompleteBuild; refusing to build graphs "
            "from an incomplete extraction"
        )

    counts = manifest.get("counts")
    if not isinstance(counts, dict):
        raise GraphInputError("manifest.json: missing or malformed 'Counts' object (corrupted manifest)")
    counts = _lower_keys(counts)

    compile_errors = counts.get("compileerrors")
    if compile_errors is None or isinstance(compile_errors, bool) or not isinstance(compile_errors, int):
        raise GraphInputError("manifest.json: Counts.compileErrors must be an integer (corrupted manifest)")
    if compile_errors > 0:
        raise GraphInputError(
            f"manifest.json: extraction recorded {compile_errors} compilation error(s); "
            "refusing to build graphs from an incomplete extraction"
        )
    if compile_errors < 0:
        raise GraphInputError("manifest.json: Counts.compileErrors is negative (corrupted manifest)")

    recorded_classes = counts.get("productionclasses")
    if recorded_classes is not None:
        if isinstance(recorded_classes, bool) or not isinstance(recorded_classes, int):
            raise GraphInputError("manifest.json: Counts.productionClasses must be an integer (corrupted manifest)")
        if recorded_classes != class_count:
            raise GraphInputError(
                f"manifest.json: Counts.productionClasses={recorded_classes} disagrees with "
                f"classes.jsonl ({class_count} classes); inconsistent extraction evidence"
            )


def load_inputs(input_dir: Path) -> ExtractionInputs:
    """Load and validate all Stage 2 outputs in a directory. Raises GraphInputError on any problem."""
    input_dir = Path(input_dir)
    if not input_dir.is_dir():
        raise GraphInputError(f"Input directory '{input_dir}' does not exist or is not a directory")

    missing = [name for name in REQUIRED_FILES if not (input_dir / name).is_file()]
    if missing:
        raise GraphInputError(f"Missing required input file(s) in '{input_dir}': {', '.join(missing)}")

    hashes: dict[str, str] = {}
    for name in REQUIRED_FILES:
        hashes[name] = sha256_hex((input_dir / name).read_bytes())

    class_ids, class_meta = _read_classes(input_dir)
    _validate_extraction_manifest(input_dir, len(class_ids))
    known = set(class_ids)
    calls = _read_calls(input_dir)

    entity_context: dict[str, str] = {}
    accesses: dict[str, dict[str, frozenset[str]]] = {}
    writers: dict[str, dict[str, frozenset[str]]] = {}
    for rule in ("E", "T"):
        raw_accesses = _load_access_sets(input_dir, rule, known, entity_context)
        raw_writers = _load_writer_sets(input_dir, rule, known, entity_context)

        violations: list[str] = []
        for class_id in class_ids:
            extra = raw_writers.get(class_id, set()) - raw_accesses.get(class_id, set())
            for entity_id in sorted(extra):
                violations.append(f"class '{class_id}' writes '{entity_id}' without accessing it")
        if violations:
            preview = "; ".join(violations[:5])
            raise GraphInputError(
                f"Rule {rule}: writer entities must be a subset of accessed entities (Wi subset of Ai). "
                f"First violations: {preview}"
            )

        accesses[rule] = {class_id: frozenset(raw_accesses.get(class_id, set())) for class_id in class_ids}
        writers[rule] = {class_id: frozenset(raw_writers.get(class_id, set())) for class_id in class_ids}

    return ExtractionInputs(
        input_dir=input_dir,
        input_hashes=hashes,
        class_ids=class_ids,
        class_meta=class_meta,
        calls=calls,
        accesses=accesses,
        writers=writers,
        entity_context=entity_context,
    )
