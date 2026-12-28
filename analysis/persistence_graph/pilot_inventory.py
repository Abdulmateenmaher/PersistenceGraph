"""Deterministic pilot inventory generation (Stage 5C, Table C9).

This module produces ``inventory/pilot-inventory.json`` — the missing input that
``analysis/prepare_pilot_review.py`` requires — from a pinned MyMeetings source
checkout plus an existing Stage 2 extraction directory. It never reruns
extraction, graph construction, or partitioning.

Frame and eligibility
---------------------
Every ``.cs`` file under the source root (excluding ``.git``, ``obj`` and
``bin`` build-output directories) is considered. File-level exclusions mirror
``ProductionClassScanner`` (C#) and ``protocol/source-exclusions.json`` in
strict precedence order (first matching reason wins and is counted):

1. ``testProject`` — the nearest ancestor ``.csproj`` is a test project
   (project name contains ``Tests`` or the project file references
   ``Microsoft.NET.Test.Sdk``), mirroring ``IsTestProject``.
2. ``generated`` — file name matches the scanner's generated-file pattern
   (``*.g.cs``, ``*.Designer.cs``, ``*.generated.cs``,
   ``*.AssemblyAttributes.cs``, ``AssemblyInfo.cs``).
3. ``migrations`` — a path segment is ``Migrations`` (mirroring the
   scanner's project-path check).
4. ``startupSeeding`` — the file is ``Startup.cs`` or ``Program.cs``.
   NOTE: ``ProductionClassScanner`` declares this reason but never applies it
   in ``IsExcluded``; the file-level rule here follows the approved protocol
   (Proposal §4.4: startup seeding excluded) and the discrepancy is recorded
   in ``docs/pilot-inventory.md`` for researcher approval.
5. ``noProductionClass`` — the file declares no production class according to
   the Roslyn-produced ``classes.jsonl``. This is where the class-level
   exclusions (interfaces, record structs, external types) manifest at file
   level: a file that declares only interfaces, record structs, enums, or
   top-level statements is not an eligible production file.

A file is eligible only when none of the above applies. Eligibility is
therefore file-level (one inventory row per file) while production-class
evidence remains Roslyn-semantic (``classes.jsonl``). Multiple classes in one
file produce one row; partial classes produce one row per declaration file
(Proposal §4.4: both file locations retained); nested classes share their
file's single row. Files without persistence operations, without extractor
predictions, and outside any persistence keyword search remain eligible, so
Group 3 can contain genuinely negative files. Predicted outcomes
(``operations.jsonl``, ``writers-*.csv``) are never used for eligibility or
classification.

Classification (Table C9 groups, strict precedence Group 1 > Group 2 > 3)
------------------------------------------------------------------------
- ``has_context_reference``: the file's source (comments and string/char
  literals stripped, so they cannot establish a reference) mentions a
  discovered ``DbContext`` simple type name (from ``contexts.jsonl``) as a
  whole word, including fully-qualified and ``global::`` forms, constructor
  injection parameters, and ``using`` aliases whose target names a context.
  A bare ``using Microsoft.EntityFrameworkCore;``, ``DbSet<T>`` /
  ``SaveChanges`` usage without naming a context, and interface-typed
  context receivers whose interface is not itself a discovered context do
  NOT count. See ``docs/pilot-inventory.md`` for the recorded ambiguities.
- ``is_repository_or_service``: any production class declared in the file
  (Roslyn symbol from ``classes.jsonl``, or a ``class``/``record``
  declaration in source) has a simple name ending in ``Repository`` or
  ``Service``, or its base list names a type ending in ``Repository`` or
  ``Service`` (e.g. ``IOrderRepository``), or the file name stem ends in
  ``Repository`` or ``Service``.

Group assignment and selection reuse
``pilot_review.classify_and_select`` unchanged: first four files per group in
ordinal relative-path order, maximum twelve, no duplicates, no cross-group
backfill, no randomness.

Provenance and determinism
--------------------------
The inventory JSON is byte-deterministic for identical inputs (ordinal sort,
fixed key order, UTF-8). A separate ``pilot-inventory-manifest.json`` records
the source repository, verified commit, extraction manifest reference and
SHA-256, generator version, eligibility/classification/normalization rules,
eligible total, exclusion counts by reason, group counts, and the inventory
SHA-256. The volatile ``generated_at_utc`` timestamp is a separate key;
``manifest_deterministic_sha256`` hashes the manifest without it so repeated
runs can be compared. The pinned checkout commit and working-tree cleanliness
are validated with ``git`` unless ``skip_git_validation`` is set (synthetic
fixtures only). Existing output is never overwritten.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import __version__ as PACKAGE_VERSION
from .pilot_review import PilotFileRecord, classify_and_select, normalize_relative_path

INVENTORY_GENERATOR_VERSION = "1.0.0"
INVENTORY_FILENAME = "pilot-inventory.json"
INVENTORY_MANIFEST_FILENAME = "pilot-inventory-manifest.json"
DEFAULT_SOURCE_REPOSITORY = "https://github.com/kgrzybek/modular-monolith-with-ddd"
DEFAULT_EXPECTED_COMMIT = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8"
PER_GROUP_LIMIT = 4

REQUIRED_EXTRACTION_FILES = ("manifest.json", "classes.jsonl", "contexts.jsonl")
SKIPPED_DIRECTORY_NAMES = frozenset({".git", "obj", "bin"})

# Mirrors ProductionClassScanner.GeneratedFile (case-insensitive).
_GENERATED_FILENAME_RE = re.compile(
    r"\.(g|designer|generated)\.cs$|\.AssemblyAttributes\.cs$|^AssemblyInfo\.cs$",
    re.IGNORECASE,
)
_STARTUP_FILENAMES = frozenset({"startup.cs", "program.cs"})
# class/record declarations (record struct excluded: not a production class).
_CLASS_DECL_RE = re.compile(
    r"(?:^|[\s;{}])(?:(?:public|private|protected|internal|static|sealed|abstract|partial|readonly|unsafe|new)\s+)*"
    r"(class|record(?!\s+struct))\s+(\w+)\s*(?:<[^>{}]*>)?\s*(?::\s*([^{;]*))?",
    re.MULTILINE,
)
_USING_ALIAS_RE = re.compile(r"\busing\s+(\w+)\s*=\s*([^;\n]+);")
_REPO_SERVICE_SUFFIX_RE = re.compile(r"\b\w*(?:Repository|Service)\b")
_DRIVE_RE = re.compile(r"^[A-Za-z]:")


class PilotInventoryError(ValueError):
    """Raised when inventory inputs are missing, malformed, or inconsistent."""


# ---------------------------------------------------------------------------
# C# source handling
# ---------------------------------------------------------------------------


def strip_comments_and_strings(text: str) -> str:
    """Remove C# comments and string/char literals, preserving newlines.

    Handles ``//`` and ``/* */`` comments, ``"..."`` and ``'...'`` literals
    with escapes, verbatim ``@"..."`` literals, interpolated ``$"..."`` /
    ``$@"..."`` / ``@$"..."`` literals (interpolation holes are stripped
    together with the literal — documented limitation), and raw ``\"\"\"``
    strings. Removed regions become spaces so token boundaries are preserved.
    """
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        # Line comment.
        if ch == "/" and nxt == "/":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        # Block comment.
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n and not (text[i] == "*" and i + 1 < n and text[i + 1] == "/"):
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("  ")
                i += 2
            continue
        # Raw string literal """..."""
        if ch == '"' and text[i : i + 3] == '"""':
            out.append("   ")
            i += 3
            while i < n and text[i : i + 3] != '"""':
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            if i < n:
                out.append("   ")
                i += 3
            continue
        # Verbatim / interpolated prefixes.
        prefix_len = 0
        verbatim = False
        if ch == "@" and nxt == '"':
            prefix_len, verbatim = 2, True
        elif ch == "$" and nxt == '"':
            prefix_len = 2
        elif ch == "$" and nxt == "@" and i + 2 < n and text[i + 2] == '"':
            prefix_len, verbatim = 3, True
        elif ch == "@" and nxt == "$" and i + 2 < n and text[i + 2] == '"':
            prefix_len, verbatim = 3, True
        if prefix_len:
            out.append(" " * prefix_len)
            i += prefix_len
            while i < n:
                if verbatim and text[i] == '"' and i + 1 < n and text[i + 1] == '"':
                    out.append("  ")
                    i += 2
                    continue
                if not verbatim and text[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if text[i] == '"':
                    out.append(" ")
                    i += 1
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        # Regular string literal.
        if ch == '"':
            out.append(" ")
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if text[i] == '"':
                    out.append(" ")
                    i += 1
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        # Char literal.
        if ch == "'":
            out.append(" ")
            i += 1
            while i < n:
                if text[i] == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if text[i] == "'":
                    out.append(" ")
                    i += 1
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _simple_type_name(symbol: str) -> str:
    """Last segment of a fully-qualified symbol (handles ``+`` nesting, arity)."""
    cleaned = symbol.strip()
    if cleaned.startswith("global::"):
        cleaned = cleaned[len("global::") :]
    parts = re.split(r"[.+]", cleaned)
    name = parts[-1] if parts else cleaned
    return name.split("`", 1)[0]


def _read_source_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise PilotInventoryError(
            f"Source file is not valid UTF-8: {path.name} ({exc}). "
            "The pinned checkout must be readable as UTF-8 C# source."
        ) from exc
    except OSError as exc:
        raise PilotInventoryError(f"Cannot read source file '{path.name}': {exc}") from exc


# ---------------------------------------------------------------------------
# Extraction artifact loading
# ---------------------------------------------------------------------------


def _read_jsonl(path: Path) -> list[dict]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise PilotInventoryError(f"Cannot read required extraction file '{path.name}': {exc}") from exc
    records: list[dict] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise PilotInventoryError(f"{path.name}:{line_number}: invalid JSON record: {exc}") from exc
        if not isinstance(obj, dict):
            raise PilotInventoryError(f"{path.name}:{line_number}: record is not a JSON object")
        records.append({str(k).lower(): v for k, v in obj.items()})
    return records


def _load_extraction(extraction_dir: Path) -> dict:
    """Load and validate the Stage 2 extraction artifacts (read-only)."""
    if not extraction_dir.is_dir():
        raise PilotInventoryError(
            f"Extraction directory does not exist: {extraction_dir}. "
            "Run the Stage 1+2 extraction first (scripts\\run-pilot.ps1) and point "
            "--extraction-dir at its output directory."
        )
    for name in REQUIRED_EXTRACTION_FILES:
        if not (extraction_dir / name).is_file():
            raise PilotInventoryError(
                f"Missing required extraction artifact '{name}' in {extraction_dir}. "
                "The extraction directory must contain manifest.json, classes.jsonl and "
                "contexts.jsonl from a completed Stage 1+2 extraction."
            )
    manifest_path = extraction_dir / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise PilotInventoryError(f"manifest.json is not valid JSON: {exc}") from exc
    if not isinstance(manifest, dict):
        raise PilotInventoryError("manifest.json must contain a JSON object.")
    counts = manifest.get("Counts") or {}
    compile_errors = counts.get("compileErrors")
    if compile_errors is not None and compile_errors != 0:
        raise PilotInventoryError(
            f"Extraction manifest reports compileErrors={compile_errors!r}; refusing to build an "
            "inventory from an incomplete extraction. Re-run extraction on a clean build."
        )
    notes = str(manifest.get("Notes") or "")
    if "incompleteBuild" in notes:
        raise PilotInventoryError(
            "Extraction manifest Notes contain 'incompleteBuild'; refusing to build an inventory "
            "from an incomplete extraction. Re-run extraction on a clean build."
        )

    classes = _read_jsonl(extraction_dir / "classes.jsonl")
    contexts = _read_jsonl(extraction_dir / "contexts.jsonl")

    # file (normalized) -> set of production class symbols declared there.
    file_to_symbols: dict[str, set[str]] = {}
    for idx, record in enumerate(classes, start=1):
        where = f"classes.jsonl record {idx}"
        class_id = record.get("classid")
        symbol = record.get("symbol")
        if not isinstance(symbol, str) or not symbol:
            if isinstance(class_id, str) and "|" in class_id:
                symbol = class_id.split("|", 1)[1]
            else:
                raise PilotInventoryError(f"{where}: missing Symbol (and no '|' in ClassId).")
        declarations = record.get("declarations")
        if not isinstance(declarations, list) or not declarations:
            raise PilotInventoryError(f"{where}: missing or empty Declarations.")
        for decl in declarations:
            if not isinstance(decl, dict):
                raise PilotInventoryError(f"{where}: declaration is not a JSON object.")
            # Nested declaration keys keep their PascalCase JSON casing
            # (System.Text.Json defaults); match case-insensitively.
            decl_lower = {str(k).lower(): v for k, v in decl.items()}
            raw_file = decl_lower.get("file")
            if not isinstance(raw_file, str) or not raw_file:
                raise PilotInventoryError(f"{where}: declaration missing File.")
            # Validate the declared path before normalization (the shared
            # normalizer silently drops '..' segments).
            raw_slashes = raw_file.replace("\\", "/")
            if (
                _DRIVE_RE.match(raw_slashes)
                or raw_slashes.startswith("/")
                or any(segment in ("", ".", "..") for segment in raw_slashes.split("/"))
            ):
                raise PilotInventoryError(
                    f"{where}: declaration File '{raw_file}' is outside the source root; "
                    "the extraction artifacts are incompatible with this source checkout."
                )
            normalized = normalize_relative_path(raw_file)
            file_to_symbols.setdefault(normalized, set()).add(symbol)

    context_names: set[str] = set()
    for idx, record in enumerate(contexts, start=1):
        symbol = record.get("symbol")
        if not isinstance(symbol, str) or not symbol:
            context_id = record.get("contextid")
            if isinstance(context_id, str) and "|" in context_id:
                symbol = context_id.split("|", 1)[1]
            else:
                raise PilotInventoryError(f"contexts.jsonl record {idx}: missing Symbol.")
        context_names.add(_simple_type_name(symbol))

    return {
        "manifest": manifest,
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "file_to_symbols": file_to_symbols,
        "context_names": sorted(context_names),
    }


# ---------------------------------------------------------------------------
# Git provenance validation
# ---------------------------------------------------------------------------


def _git(source_root: Path, args: list[str]) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(source_root), *args],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except FileNotFoundError as exc:
        raise PilotInventoryError(
            "git executable not found. Install git or pass --skip-git-validation for "
            "synthetic fixtures only."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise PilotInventoryError(f"git {' '.join(args)} timed out in {source_root}.") from exc
    if proc.returncode != 0:
        raise PilotInventoryError(
            f"git {' '.join(args)} failed in {source_root}: {proc.stderr.strip() or proc.stdout.strip()}. "
            "The source root must be a git checkout of the pinned pilot repository."
        )
    return proc.stdout


def validate_source_checkout(source_root: Path, expected_commit: str) -> str:
    """Verify HEAD equals the pinned commit and the working tree is clean."""
    head = _git(source_root, ["rev-parse", "HEAD"]).strip()
    if head != expected_commit:
        raise PilotInventoryError(
            f"Source commit mismatch: HEAD is {head}, expected pinned commit {expected_commit}. "
            "Check out the exact pinned revision (scripts\\setup-pilot.ps1) and retry."
        )
    status = _git(source_root, ["status", "--porcelain"])
    if status.strip():
        raise PilotInventoryError(
            "Source checkout has local modifications (git status --porcelain is not empty). "
            "The pilot inventory must be generated from the pristine pinned revision; "
            "stash or discard local changes in the pilot checkout and retry."
        )
    return head


# ---------------------------------------------------------------------------
# Eligibility and classification
# ---------------------------------------------------------------------------


def _nearest_project_is_test(directory: Path, cache: dict[Path, bool | None]) -> bool | None:
    """Test-project verdict for the nearest ancestor directory holding a .csproj.

    Returns None when no ancestor directory (up to the source root) holds a
    project file. The verdict is True when any project in that nearest
    directory is a test project (name contains ``Tests`` or the project file
    references ``Microsoft.NET.Test.Sdk``), mirroring ``IsTestProject``.
    """
    if directory in cache:
        return cache[directory]
    result = False
    try:
        projects = sorted(directory.glob("*.csproj"))
    except OSError:
        projects = []
    if not projects:
        cache[directory] = None
        return None
    for project in projects:
        if "tests" in project.name.lower():
            result = True
            break
        try:
            if "Microsoft.NET.Test.Sdk" in project.read_text(encoding="utf-8-sig", errors="replace"):
                result = True
                break
        except OSError:
            continue
    cache[directory] = result
    return result


def _file_exclusion_reason(
    relative_path: str,
    stripped_text: str,
    source_root: Path,
    file_to_symbols: dict[str, set[str]],
    test_project_cache: dict[Path, bool | None],
) -> str | None:
    """Return the exclusion reason for a file, or None when eligible.

    Reasons are checked in strict precedence order; the first match wins.
    """
    filename = relative_path.rsplit("/", 1)[-1]
    # 1. Test projects (nearest ancestor .csproj, mirroring IsTestProject).
    current = (source_root / relative_path).parent
    while True:
        verdict = _nearest_project_is_test(current, test_project_cache)
        if verdict is not None:
            if verdict:
                return "testProject"
            break
        if current == source_root or current.parent == current:
            break
        current = current.parent
    # 2. Generated code (scanner file-name pattern or generated attribute).
    if _GENERATED_FILENAME_RE.search(filename):
        return "generated"
    # 3. EF Core migrations (path-based, mirroring the scanner's project check).
    if any(segment.lower() == "migrations" for segment in relative_path.split("/")[:-1]):
        return "migrations"
    # 4. Startup / seeding entry points.
    if filename.lower() in _STARTUP_FILENAMES:
        return "startupSeeding"
    # 5. No production class declared (Roslyn evidence from classes.jsonl).
    if relative_path not in file_to_symbols:
        return "noProductionClass"
    return None


def _has_context_reference(stripped_text: str, context_names: list[str]) -> bool:
    """True when stripped source names a discovered context type.

    Comments and literals are already stripped, so they cannot establish a
    reference. ``using`` aliases whose target names a context also count.
    """
    if not context_names:
        return False
    names = list(context_names)
    for alias, target in _USING_ALIAS_RE.findall(stripped_text):
        if any(re.search(rf"\b{re.escape(name)}\b", target) for name in context_names):
            names.append(alias)
    return any(re.search(rf"\b{re.escape(name)}\b", stripped_text) for name in names)


def _is_repository_or_service(
    relative_path: str,
    stripped_text: str,
    symbols: set[str],
) -> bool:
    """True when a declared class/record or the file name marks a repository/service."""
    filename_stem = relative_path.rsplit("/", 1)[-1][: -len(".cs")]
    if filename_stem.endswith(("Repository", "Service")):
        return True
    for symbol in symbols:
        if _simple_type_name(symbol).endswith(("Repository", "Service")):
            return True
    for match in _CLASS_DECL_RE.finditer(stripped_text):
        class_name = match.group(2)
        base_list = match.group(3) or ""
        if class_name.endswith(("Repository", "Service")):
            return True
        if base_list and _REPO_SERVICE_SUFFIX_RE.search(base_list):
            return True
    return False


def _enumerate_source_files(source_root: Path) -> list[str]:
    """All ``.cs`` files under the root as normalized relative paths, ordinally sorted."""
    relative_paths: list[str] = []
    for path in source_root.rglob("*.cs"):
        if any(part in SKIPPED_DIRECTORY_NAMES for part in path.relative_to(source_root).parts[:-1]):
            continue
        relative_paths.append(path.relative_to(source_root).as_posix())
    relative_paths.sort()
    return relative_paths


# ---------------------------------------------------------------------------
# Strict inventory schema validation (shared with prepare_pilot_review)
# ---------------------------------------------------------------------------

INVENTORY_REQUIRED_FIELDS = ("relative_path", "has_context_reference", "is_repository_or_service")


def normalize_inventory_path(path: str) -> str:
    """Normalize and validate one inventory relative path; reject unsafe paths."""
    if not isinstance(path, str):
        raise PilotInventoryError(f"relative_path must be a string, got {type(path).__name__}.")
    if not path:
        raise PilotInventoryError("relative_path must not be empty.")
    if "\x00" in path:
        raise PilotInventoryError(f"relative_path contains a NUL character: {path!r}.")
    normalized = path.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE_RE.match(normalized):
        raise PilotInventoryError(
            f"relative_path must be repository-relative, not absolute: {path!r}."
        )
    segments = normalized.split("/")
    for segment in segments:
        if segment in ("", ".", ".."):
            raise PilotInventoryError(
                f"relative_path contains an unsafe segment ({segment!r}): {path!r}. "
                "Paths must be normalized repository-relative paths without '.', '..' or empty segments."
            )
    if not normalized.lower().endswith(".cs"):
        raise PilotInventoryError(f"relative_path must name a C# source file (*.cs): {path!r}.")
    return normalized


def validate_inventory_data(data: object) -> list[PilotFileRecord]:
    """Strictly validate parsed inventory JSON and return file records.

    Rejects non-list payloads, non-object records, missing or unknown fields,
    non-boolean flags (JSON ``true``/``false`` only — never strings or
    numbers), unsafe paths, and duplicate normalized paths.
    """
    if not isinstance(data, list):
        raise PilotInventoryError("Inventory JSON must be a list of file records.")
    records: list[PilotFileRecord] = []
    seen: set[str] = set()
    for idx, item in enumerate(data, start=1):
        where = f"inventory record {idx}"
        if not isinstance(item, dict):
            raise PilotInventoryError(f"{where}: record must be a JSON object.")
        missing = [field for field in INVENTORY_REQUIRED_FIELDS if field not in item]
        if missing:
            raise PilotInventoryError(f"{where}: missing required field(s): {', '.join(missing)}.")
        unknown = sorted(set(item) - set(INVENTORY_REQUIRED_FIELDS))
        if unknown:
            raise PilotInventoryError(f"{where}: unknown field(s): {', '.join(unknown)}.")
        relative_path = normalize_inventory_path(item["relative_path"])
        for field in ("has_context_reference", "is_repository_or_service"):
            if type(item[field]) is not bool:
                raise PilotInventoryError(
                    f"{where}: field '{field}' must be a JSON boolean (true/false), "
                    f"got {item[field]!r} ({type(item[field]).__name__})."
                )
        if relative_path in seen:
            raise PilotInventoryError(f"{where}: duplicate normalized relative_path: {relative_path}.")
        seen.add(relative_path)
        records.append(
            PilotFileRecord(
                relative_path=relative_path,
                has_context_reference=item["has_context_reference"],
                is_repository_or_service=item["is_repository_or_service"],
            )
        )
    return records


def load_inventory_records(path: Path) -> list[PilotFileRecord]:
    """Read and strictly validate an inventory JSON file."""
    path = Path(path)
    if not path.is_file():
        raise PilotInventoryError(
            f"Inventory JSON not found: {path}. Generate it first with "
            "scripts\\build-pilot-inventory.ps1 (analysis.build_pilot_inventory)."
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise PilotInventoryError(f"Inventory JSON is not valid JSON ({path}): {exc}") from exc
    except OSError as exc:
        raise PilotInventoryError(f"Cannot read inventory JSON ({path}): {exc}") from exc
    return validate_inventory_data(data)


# ---------------------------------------------------------------------------
# Inventory generation
# ---------------------------------------------------------------------------

ELIGIBILITY_RULES = [
    "Enumerate every .cs file under the source root except .git/, obj/ and bin/ directories.",
    "testProject: nearest ancestor .csproj is a test project (name contains 'Tests' or references Microsoft.NET.Test.Sdk).",
    "generated: file name matches *.g.cs / *.Designer.cs / *.generated.cs / *.AssemblyAttributes.cs / AssemblyInfo.cs (ProductionClassScanner pattern).",
    "migrations: a path segment is 'Migrations' (ProductionClassScanner project-path rule).",
    "startupSeeding: file name is Startup.cs or Program.cs.",
    "noProductionClass: file declares no production class in classes.jsonl (Roslyn evidence; covers interface-only, record-struct-only, enum-only and top-level-only files).",
    "Otherwise eligible: one inventory row per file regardless of class count, partial declarations, nested classes, persistence operations, or extractor predictions.",
]

CLASSIFICATION_RULES = [
    "has_context_reference: stripped source (comments and string/char literals removed) mentions a discovered DbContext simple type name from contexts.jsonl as a whole word, including qualified/global:: forms, constructor-injection parameters, and using-aliases targeting a context. Bare EF Core usings, DbSet/SaveChanges without a context name, and non-context interface receivers do not count.",
    "is_repository_or_service: a production class/record declared in the file (classes.jsonl symbol or class/record declaration) has a simple name ending in Repository or Service, or its base list names a type ending in Repository or Service, or the file name stem ends in Repository or Service.",
    "Group precedence is strict: Group 1 (context reference) > Group 2 (repository/service) > Group 3 (remaining). Selection reuses pilot_review.classify_and_select: first four per group in ordinal relative-path order, maximum twelve, no duplicates, no cross-group backfill, no randomness.",
]

PATH_NORMALIZATION_RULES = [
    "Backslashes are converted to forward slashes; paths are repository-relative POSIX paths.",
    "Absolute paths, drive-qualified paths, and '.', '..' or empty segments are rejected.",
    "Inventory records are sorted in ordinal (Unicode code-point) relative-path order.",
    "Inventory JSON uses genuine JSON booleans and fixed key order (relative_path, has_context_reference, is_repository_or_service) with UTF-8 encoding.",
]


def build_pilot_inventory(
    source_root: Path,
    extraction_dir: Path,
    output_dir: Path,
    *,
    expected_commit: str = DEFAULT_EXPECTED_COMMIT,
    source_repository: str = DEFAULT_SOURCE_REPOSITORY,
    per_group_limit: int = PER_GROUP_LIMIT,
    skip_git_validation: bool = False,
) -> dict:
    """Generate ``pilot-inventory.json`` and its provenance manifest.

    Refuses to overwrite a non-empty output directory. Returns the manifest
    dict (also written to ``pilot-inventory-manifest.json``).
    """
    source_root = Path(source_root)
    extraction_dir = Path(extraction_dir)
    output_dir = Path(output_dir)

    if not source_root.is_dir():
        raise PilotInventoryError(
            f"Pilot source root does not exist: {source_root}. Point --source-root at the "
            "pinned MyMeetings checkout (e.g. D:\\Research\\Pilot\\modular-monolith-with-ddd)."
        )
    if output_dir.exists() and any(output_dir.iterdir()):
        raise PilotInventoryError(
            f"Output directory is not empty: {output_dir}. Refusing to overwrite existing files. "
            "Choose an empty or nonexistent output directory; previously generated research "
            "artifacts and human annotations are never overwritten."
        )

    extraction = _load_extraction(extraction_dir)
    file_to_symbols: dict[str, set[str]] = extraction["file_to_symbols"]
    context_names: list[str] = extraction["context_names"]

    if skip_git_validation:
        verified_commit = expected_commit
        git_validation = "skipped"
    else:
        verified_commit = validate_source_checkout(source_root, expected_commit)
        git_validation = "verified"

    extraction_manifest = extraction["manifest"]
    extraction_commit = extraction_manifest.get("Commit")
    if extraction_commit is not None and extraction_commit != expected_commit:
        raise PilotInventoryError(
            f"Extraction manifest Commit ({extraction_commit}) does not match the expected "
            f"source commit ({expected_commit}); the extraction artifacts are incompatible "
            "with this source checkout. Re-run extraction against the pinned revision."
        )
    extraction_commit_verified = extraction_commit == expected_commit

    # Cross-check: every Roslyn declaration file must exist in this checkout
    # (exclusion consistency is enforced in the eligibility loop below).
    all_files = _enumerate_source_files(source_root)
    all_files_set = set(all_files)
    for declared in sorted(file_to_symbols):
        if declared not in all_files_set:
            raise PilotInventoryError(
                f"classes.jsonl declares '{declared}' but that file does not exist under the "
                "source root; the extraction artifacts are incompatible with this checkout."
            )

    test_project_cache: dict[Path, bool | None] = {}
    exclusion_counts: dict[str, int] = {}
    records: list[PilotFileRecord] = []
    for relative_path in all_files:
        text = _read_source_text(source_root / relative_path)
        stripped = strip_comments_and_strings(text)
        reason = _file_exclusion_reason(
            relative_path, stripped, source_root, file_to_symbols, test_project_cache
        )
        if reason is not None:
            if relative_path in file_to_symbols:
                raise PilotInventoryError(
                    f"classes.jsonl declares a production class in '{relative_path}' but the "
                    f"file-level eligibility rules exclude it ({reason}); the extraction "
                    "artifacts are inconsistent with the approved exclusions. Re-run "
                    "extraction against the pinned revision."
                )
            exclusion_counts[reason] = exclusion_counts.get(reason, 0) + 1
            continue
        records.append(
            PilotFileRecord(
                relative_path=relative_path,
                has_context_reference=_has_context_reference(stripped, context_names),
                is_repository_or_service=_is_repository_or_service(
                    relative_path, stripped, file_to_symbols.get(relative_path, set())
                ),
            )
        )

    # Self-validate through the strict schema, then reuse the approved
    # Table C9 classification/selection (group counts only; selection itself
    # happens in prepare_pilot_review).
    inventory_data = [
        {
            "relative_path": rec.relative_path,
            "has_context_reference": rec.has_context_reference,
            "is_repository_or_service": rec.is_repository_or_service,
        }
        for rec in records
    ]
    validate_inventory_data(inventory_data)
    inventory_rows, selected_rows = classify_and_select(records, per_group_limit=per_group_limit)
    group_counts_available = {"1": 0, "2": 0, "3": 0}
    for row in inventory_rows:
        group_counts_available[str(row["group"])] += 1
    group_counts_selected = {"1": 0, "2": 0, "3": 0}
    for row in selected_rows:
        group_counts_selected[str(row["group"])] += 1

    inventory_text = json.dumps(inventory_data, indent=2, ensure_ascii=True) + "\n"
    inventory_bytes = inventory_text.encode("utf-8")
    inventory_sha256 = hashlib.sha256(inventory_bytes).hexdigest()

    manifest: dict = {
        "source_repository": source_repository,
        "verified_source_commit": verified_commit,
        "expected_source_commit": expected_commit,
        "git_validation": git_validation,
        "extraction_manifest_reference": "manifest.json",
        "extraction_manifest_sha256": extraction["manifest_sha256"],
        "extraction_commit": extraction_commit,
        "extraction_commit_verified": extraction_commit_verified,
        "generator": "analysis.persistence_graph.pilot_inventory",
        "generator_version": INVENTORY_GENERATOR_VERSION,
        "package_version": PACKAGE_VERSION,
        "eligibility_rules": ELIGIBILITY_RULES,
        "classification_rules": CLASSIFICATION_RULES,
        "path_normalization_rules": PATH_NORMALIZATION_RULES,
        "skipped_directories": sorted(SKIPPED_DIRECTORY_NAMES),
        "total_eligible_source_files": len(records),
        "exclusion_counts": dict(sorted(exclusion_counts.items())),
        "group_counts_available": group_counts_available,
        "group_counts_selected": group_counts_selected,
        "per_group_limit": per_group_limit,
        "max_selected_files": per_group_limit * 3,
        "inventory_file": INVENTORY_FILENAME,
        "inventory_sha256": inventory_sha256,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    deterministic = {k: v for k, v in manifest.items() if k != "generated_at_utc"}
    manifest["manifest_deterministic_sha256"] = hashlib.sha256(
        json.dumps(deterministic, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    ).hexdigest()

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / INVENTORY_FILENAME).write_bytes(inventory_bytes)
    (output_dir / INVENTORY_MANIFEST_FILENAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    return manifest
