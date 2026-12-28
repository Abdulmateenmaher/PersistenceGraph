"""Table C9 pilot manual review sampling and blank form generation (Stage 5).

Classifies eligible production C# source files into three mutually exclusive groups
in strict precedence order:
  Group 1: Production files containing relevant DbContext references.
  Group 2: Other repository or service files (not in Group 1).
  Group 3: All remaining eligible production files.

Paths are sorted using stable ordinal ordering, and at most ``per_group_limit``
(default 4, max total 12) files are selected from each group without duplication.

All generated manual review and timing forms are strictly blank: human decisions,
ground-truth labels, durations, and outcomes are never prefilled.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

GROUP_1_LABEL = "Group 1 - Context-referencing production files"
GROUP_2_LABEL = "Group 2 - Other repository or service files"
GROUP_3_LABEL = "Group 3 - Remaining eligible production files"

DEFAULT_PER_GROUP_LIMIT = 4

REVIEW_FORM_COLUMNS = [
    "file_id",
    "relative_path",
    "group",
    "class_or_record",
    "method",
    "source_line",
    "source_span",
    "context",
    "mapped_entity",
    "operation_family",
    "read_evidence",
    "explicit_write_evidence",
    "tracked_modification_evidence",
    "unsupported_operation_evidence",
    "unresolved_evidence",
    "explicit_negative_file",
    "reviewer_notes",
    "review_date",
]

TIMING_FORM_COLUMNS = [
    "file_id",
    "relative_path",
    "group",
    "start_time",
    "finish_time",
    "paused_minutes",
    "active_review_minutes",
    "identified_operations",
    "negative_file_indicator",
    "reviewer_notes",
]

INVENTORY_COLUMNS = [
    "file_id",
    "relative_path",
    "group",
    "group_label",
    "has_context_reference",
    "is_repository_or_service",
    "selected_for_pilot",
]


@dataclass(frozen=True)
class PilotFileRecord:
    """Single eligible production source file for pilot Table C9 sampling."""

    relative_path: str
    has_context_reference: bool = False
    is_repository_or_service: bool = False

    def group(self) -> int:
        if self.has_context_reference:
            return 1
        if self.is_repository_or_service:
            return 2
        return 3


def group_label(group: int) -> str:
    if group == 1:
        return GROUP_1_LABEL
    if group == 2:
        return GROUP_2_LABEL
    if group == 3:
        return GROUP_3_LABEL
    raise ValueError(f"Unknown pilot sampling group: {group}")


def _file_id(relative_path: str) -> str:
    digest = hashlib.sha256(relative_path.encode("utf-8")).hexdigest()[:12]
    return f"PILOT-{digest}"


def normalize_relative_path(path: str) -> str:
    """Normalize separators to POSIX forward slashes for cross-platform ordinal order."""
    return path.replace("\\", "/").lstrip("./")


def classify_and_select(
    records: list[PilotFileRecord],
    per_group_limit: int = DEFAULT_PER_GROUP_LIMIT,
) -> tuple[list[dict], list[dict]]:
    """Classify eligible files into mutually exclusive groups and select up to limit each.

    Returns ``(inventory_rows, selected_rows)`` sorted deterministically by ordinal path.
    Duplicate paths are rejected.
    """
    if per_group_limit < 1:
        raise ValueError("per_group_limit must be at least 1.")

    seen_paths: set[str] = set()
    normalized: list[PilotFileRecord] = []
    for rec in records:
        rel = normalize_relative_path(rec.relative_path)
        if not rel:
            raise ValueError("Empty relative_path is not allowed.")
        if rel in seen_paths:
            raise ValueError(f"Duplicate relative_path in pilot inventory: {rel}")
        seen_paths.add(rel)
        normalized.append(
            PilotFileRecord(
                relative_path=rel,
                has_context_reference=bool(rec.has_context_reference),
                is_repository_or_service=bool(rec.is_repository_or_service),
            )
        )

    # Strict ordinal sort (Python str sort is Unicode code-point / ordinal order).
    normalized.sort(key=lambda r: r.relative_path)

    buckets: dict[int, list[PilotFileRecord]] = {1: [], 2: [], 3: []}
    for rec in normalized:
        buckets[rec.group()].append(rec)

    selected_paths: set[str] = set()
    selected_rows: list[dict] = []
    for grp in (1, 2, 3):
        chosen = buckets[grp][:per_group_limit]
        for rec in chosen:
            selected_paths.add(rec.relative_path)
            selected_rows.append(
                {
                    "file_id": _file_id(rec.relative_path),
                    "relative_path": rec.relative_path,
                    "group": grp,
                    "group_label": group_label(grp),
                    "has_context_reference": rec.has_context_reference,
                    "is_repository_or_service": rec.is_repository_or_service,
                    "selected_for_pilot": True,
                }
            )

    inventory_rows: list[dict] = []
    for rec in normalized:
        grp = rec.group()
        inventory_rows.append(
            {
                "file_id": _file_id(rec.relative_path),
                "relative_path": rec.relative_path,
                "group": grp,
                "group_label": group_label(grp),
                "has_context_reference": rec.has_context_reference,
                "is_repository_or_service": rec.is_repository_or_service,
                "selected_for_pilot": rec.relative_path in selected_paths,
            }
        )

    return inventory_rows, selected_rows


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in fieldnames})


def _annotation_guide_markdown() -> str:
    return (
        "# Pilot Manual Annotation Guide (Table C9)\n\n"
        "This guide governs manual review of the pilot files selected from MyMeetings.\n"
        "Keep automated tool outputs strictly separate from your manual annotations.\n\n"
        "## Precedence of Pilot File Groups\n\n"
        f"1. **{GROUP_1_LABEL}**\n"
        f"2. **{GROUP_2_LABEL}**\n"
        f"3. **{GROUP_3_LABEL}**\n\n"
        "## Rules\n\n"
        "- Do **not** inspect automated extraction predictions before completing your review.\n"
        "- `Attach`/`AttachRange` alone supplies **no write** (Table C6). Category A requires "
        "qualifying explicit write evidence (`Add`/`Update`/`Remove`/bulk/entry-state); "
        "Category B requires a tracked read, a mapped-property mutation, and a feasible "
        "later save through the same context.\n"
        "- Record an explicit `true` in `explicit_negative_file` when a file contains no persistence operations.\n"
        "- Never leave a negative file blank without recording the explicit negative decision.\n"
        "- Record `start_time`, `finish_time`, `paused_minutes`, and `active_review_minutes` in `pilot-timing-form.csv`.\n"
        "- Active review minutes must be non-negative; zero durations are ignored when computing the median `m`.\n"
        "- Distinguish EF Core operations from Dapper or other non-EF data access.\n"
    )


def _review_instructions_markdown(selected_count: int, group_counts: dict[str, int]) -> str:
    return (
        "# Pilot Manual Review Instructions\n\n"
        f"Selected files for pilot review: **{selected_count}**\n\n"
        "## Available Group Counts\n\n"
        f"- Group 1 (Context-referencing): {group_counts.get('1', 0)}\n"
        f"- Group 2 (Other repository/service): {group_counts.get('2', 0)}\n"
        f"- Group 3 (Remaining eligible): {group_counts.get('3', 0)}\n\n"
        "## Workflow\n\n"
        "1. Open `pilot-selected-files.csv` to see the assigned files.\n"
        "2. For each file, start a timer and record the start time in `pilot-timing-form.csv`.\n"
        "3. Annotate every observed persistence operation (or mark `explicit_negative_file=true`) in `pilot-review-form.csv`.\n"
        "4. Record finish time, paused minutes, and active review minutes in `pilot-timing-form.csv`.\n"
        "5. Do not edit `pilot-file-inventory.csv` or `pilot-sampling-manifest.json`.\n"
        "6. Run `scripts/calculate-pilot-workload.ps1` after completing all pilot files.\n"
    )


def write_pilot_review_package(
    records: list[PilotFileRecord],
    output_dir: Path,
    *,
    per_group_limit: int = DEFAULT_PER_GROUP_LIMIT,
    source_commit: str | None = None,
    overwrite: bool = False,
) -> dict:
    """Generate the complete Table C9 blank pilot review package in ``output_dir``."""
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
        raise FileExistsError(
            f"Output directory is not empty: {output_dir}. Refusing to overwrite existing files."
        )
    output_dir.mkdir(parents=True, exist_ok=True)

    inventory_rows, selected_rows = classify_and_select(records, per_group_limit=per_group_limit)

    available_counts = {"1": 0, "2": 0, "3": 0}
    for row in inventory_rows:
        available_counts[str(row["group"])] += 1

    selected_counts = {"1": 0, "2": 0, "3": 0}
    for row in selected_rows:
        selected_counts[str(row["group"])] += 1

    # Strictly blank review and timing rows (identity columns only; all human fields empty).
    review_rows = [
        {
            "file_id": row["file_id"],
            "relative_path": row["relative_path"],
            "group": row["group"],
        }
        for row in selected_rows
    ]
    timing_rows = [
        {
            "file_id": row["file_id"],
            "relative_path": row["relative_path"],
            "group": row["group"],
        }
        for row in selected_rows
    ]

    _write_csv(output_dir / "pilot-file-inventory.csv", INVENTORY_COLUMNS, inventory_rows)
    _write_csv(output_dir / "pilot-selected-files.csv", INVENTORY_COLUMNS, selected_rows)
    _write_csv(output_dir / "pilot-review-form.csv", REVIEW_FORM_COLUMNS, review_rows)
    _write_csv(output_dir / "pilot-timing-form.csv", TIMING_FORM_COLUMNS, timing_rows)

    (output_dir / "pilot-annotation-guide.md").write_text(
        _annotation_guide_markdown(), encoding="utf-8"
    )
    (output_dir / "pilot-review-instructions.md").write_text(
        _review_instructions_markdown(len(selected_rows), available_counts),
        encoding="utf-8",
    )

    manifest = {
        "protocol_table": "Table C9",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit": source_commit or "PENDING_LOCAL_VERIFICATION",
        "per_group_limit": per_group_limit,
        "total_eligible_files": len(inventory_rows),
        "total_selected_files": len(selected_rows),
        "available_group_counts": available_counts,
        "selected_group_counts": selected_counts,
        "human_review_status": "PENDING_MANUAL_REVIEW",
        "forms_prefilled": False,
        "files": [
            "pilot-file-inventory.csv",
            "pilot-selected-files.csv",
            "pilot-review-form.csv",
            "pilot-timing-form.csv",
            "pilot-annotation-guide.md",
            "pilot-review-instructions.md",
            "pilot-sampling-manifest.json",
        ],
    }
    (output_dir / "pilot-sampling-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest
