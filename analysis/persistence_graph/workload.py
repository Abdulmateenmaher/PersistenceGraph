"""Table C9 pilot manual review workload calculator (Stage 5).

Formula (approved research protocol):
    m = median nonzero active review duration (minutes) per completed pilot file
    B = available manual review budget in minutes (default: 900)
    k = number of nonempty independent Jellyfin sampling cells
    cap = min(15, floor(B / (k * m)))

Rules:
- Never fabricate missing durations; missing entries are reported as pending.
- Reject negative durations.
- Ignore zero durations when computing the median ``m``.
- Handle ``k == 0`` (no nonempty sampling cells) cleanly as pending / unavailable.
- Flag ``cap < 1`` as requiring workload review.
"""

from __future__ import annotations

import csv
import math
import statistics
from dataclasses import dataclass
from pathlib import Path

DEFAULT_BUDGET_MINUTES = 900.0
MAX_PER_CELL_CAP = 15
MAX_TOTAL_PLANNED_SAMPLE = 60


@dataclass(frozen=True)
class WorkloadResult:
    """Structured result of the Table C9 workload calculation."""

    status: str
    budget_minutes: float
    nonempty_cells: int | None
    total_timing_rows: int
    completed_nonzero_durations: int
    ignored_zero_durations: int
    missing_durations: int
    median_minutes: float | None
    raw_cap: int | None
    cap_per_cell: int | None
    max_planned_sample: int | None
    requires_workload_review: bool
    message: str

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "budget_minutes": self.budget_minutes,
            "nonempty_cells": self.nonempty_cells,
            "total_timing_rows": self.total_timing_rows,
            "completed_nonzero_durations": self.completed_nonzero_durations,
            "ignored_zero_durations": self.ignored_zero_durations,
            "missing_durations": self.missing_durations,
            "median_minutes": self.median_minutes,
            "raw_cap": self.raw_cap,
            "cap_per_cell": self.cap_per_cell,
            "max_planned_sample": self.max_planned_sample,
            "requires_workload_review": self.requires_workload_review,
            "message": self.message,
        }


def calculate_workload(
    durations_minutes: list[float | None],
    *,
    budget_minutes: float = DEFAULT_BUDGET_MINUTES,
    nonempty_cells: int | None = None,
    max_per_cell: int = MAX_PER_CELL_CAP,
) -> WorkloadResult:
    """Compute the Table C9 per-cell sampling cap from active review durations."""
    if not math.isfinite(budget_minutes) or budget_minutes < 0:
        raise ValueError("budget_minutes cannot be negative.")
    if nonempty_cells is not None and nonempty_cells < 0:
        raise ValueError("nonempty_cells cannot be negative.")
    if max_per_cell < 1:
        raise ValueError("max_per_cell must be at least 1.")

    nonzero: list[float] = []
    ignored_zero = 0
    missing = 0

    for value in durations_minutes:
        if value is None:
            missing += 1
            continue
        if not math.isfinite(value):
            raise ValueError(f"Non-finite review duration: {value}")
        if value < 0:
            raise ValueError(f"Negative review duration is not allowed: {value}")
        if value == 0:
            ignored_zero += 1
            continue
        nonzero.append(float(value))

    if not nonzero:
        return WorkloadResult(
            status="PENDING_TIMING_DATA",
            budget_minutes=float(budget_minutes),
            nonempty_cells=nonempty_cells,
            total_timing_rows=len(durations_minutes),
            completed_nonzero_durations=0,
            ignored_zero_durations=ignored_zero,
            missing_durations=missing,
            median_minutes=None,
            raw_cap=None,
            cap_per_cell=None,
            max_planned_sample=None,
            requires_workload_review=False,
            message="No nonzero active review durations available; median and sample cap are pending.",
        )

    median_m = float(statistics.median(nonzero))

    if missing or nonempty_cells is None:
        return WorkloadResult(
            status="PENDING_TIMING_DATA" if missing else "PENDING_CELL_COUNT",
            budget_minutes=float(budget_minutes),
            nonempty_cells=nonempty_cells,
            total_timing_rows=len(durations_minutes),
            completed_nonzero_durations=len(nonzero),
            ignored_zero_durations=ignored_zero,
            missing_durations=missing,
            median_minutes=median_m,
            raw_cap=None,
            cap_per_cell=None,
            max_planned_sample=None,
            requires_workload_review=False,
            message="Incomplete timings; provisional median only." if missing else "Median active duration computed; final sample cap is pending nonempty cell count k.",
        )

    if nonempty_cells == 0:
        return WorkloadResult(
            status="NO_NONEMPTY_CELLS",
            budget_minutes=float(budget_minutes),
            nonempty_cells=0,
            total_timing_rows=len(durations_minutes),
            completed_nonzero_durations=len(nonzero),
            ignored_zero_durations=ignored_zero,
            missing_durations=missing,
            median_minutes=median_m,
            raw_cap=None,
            cap_per_cell=0,
            max_planned_sample=0,
            requires_workload_review=True,
            message="Zero nonempty sampling cells (k=0); no independent sample can be drawn.",
        )

    raw_cap = math.floor(budget_minutes / (nonempty_cells * median_m))
    cap = min(max_per_cell, raw_cap)
    requires_review = cap < 1
    max_sample = min(MAX_TOTAL_PLANNED_SAMPLE, max(0, cap) * nonempty_cells)

    return WorkloadResult(
        status="REQUIRES_WORKLOAD_REVIEW" if requires_review else "COMPUTED",
        budget_minutes=float(budget_minutes),
        nonempty_cells=nonempty_cells,
        total_timing_rows=len(durations_minutes),
        completed_nonzero_durations=len(nonzero),
        ignored_zero_durations=ignored_zero,
        missing_durations=missing,
        median_minutes=median_m,
        raw_cap=raw_cap,
        cap_per_cell=cap,
        max_planned_sample=max_sample,
        requires_workload_review=requires_review,
        message=(
            "Computed cap is below 1; review budget or sampling plan requires researcher review."
            if requires_review
            else "Sampling cap computed successfully from pilot active review durations."
        ),
    )


def load_timing_csv(path: Path) -> list[float | None]:
    """Load ``active_review_minutes`` from a pilot timing CSV form.

    Rejects duplicate ``file_id`` values and non-numeric or negative durations.
    Blank entries are returned as ``None`` (pending).
    """
    durations: list[float | None] = []
    seen_ids: set[str] = set()
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or "active_review_minutes" not in reader.fieldnames:
            raise ValueError(f"Timing CSV missing required column 'active_review_minutes': {path}")
        for line_no, row in enumerate(reader, start=2):
            fid = (row.get("file_id") or "").strip()
            if fid:
                if fid in seen_ids:
                    raise ValueError(f"Duplicate file_id '{fid}' at line {line_no} in {path}")
                seen_ids.add(fid)
            raw = (row.get("active_review_minutes") or "").strip()
            if raw == "":
                durations.append(None)
                continue
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid numeric active_review_minutes '{raw}' at line {line_no} in {path}"
                ) from exc
            if value < 0:
                raise ValueError(
                    f"Negative active_review_minutes '{raw}' at line {line_no} in {path}"
                )
            durations.append(value)
    return durations
