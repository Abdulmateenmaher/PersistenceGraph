"""Independent formal sampling infrastructure (Stage 6, Proposal Section 4.8 / Table C9).

Jellyfin four-cell design. The frame lists every eligible production C# file.
A case-insensitive search for ``DbContext``, ``DbSet``, ``SaveChanges``,
``EntityFrameworkCore`` or mapped set names splits the frame into keyword hits
and other files. Within each stratum a file is *prediction-positive* when
either frozen rule predicts a read or a write. The four cells are:

  C1 keyword hit + prediction-positive
  C2 keyword hit + prediction-negative
  C3 no keyword hit + prediction-positive
  C4 no keyword hit + prediction-negative

Files inspected during protocol development (known examples, pilot records)
are kept OUTSIDE the independent frame and reported separately.

Draw: a single ``random.Random(13013)`` generator applies Fisher-Yates to the
ordinally sorted paths, first to hits-with-predictions, then hits-without,
then non-hits-with, then non-hits-without; sampling is without replacement,
capped per cell by the Table C9 workload rule
``cap = min(15, floor(B / (k * m)))`` with ``k`` = number of nonempty cells,
``B`` the budget (default 900) and ``m`` the pilot median. This module never
invents ``m`` or ``k``: the median must be supplied explicitly, and ``k`` is
computed from the actual frame. Analyst-only manifests carry cell labels;
reviewer materials must not (see ``reviewer_package``).

Todo uses a census instead: every eligible application request handler is in
scope, with previously known examples tagged and reported separately.
"""

from __future__ import annotations

import math
import random
import platform
from dataclasses import dataclass, field

from .stage6_cases import file_eligibility, normalize_relative_path, stable_file_id
from .workload import DEFAULT_BUDGET_MINUTES, MAX_PER_CELL_CAP, calculate_workload

SAMPLING_SEED = 13013
BASE_KEYWORDS = ("DbContext", "DbSet", "SaveChanges", "EntityFrameworkCore")

CELL_ORDER = ("C1", "C2", "C3", "C4")
CELL_LABELS = {
    "C1": "Keyword hit with positive extractor prediction",
    "C2": "Keyword hit without positive extractor prediction",
    "C3": "No keyword hit with positive extractor prediction",
    "C4": "No keyword hit without positive extractor prediction",
}


@dataclass(frozen=True)
class FrameRecord:
    """One eligible production file in a formal sampling frame."""
    relative_path: str
    predicted_positive: bool
    keyword_hit: bool | None = None      # explicit override when source_text absent
    source_text: str | None = None       # when present, keyword hit is computed from it
    known_example: bool = False          # inspected during protocol development


def keyword_hit(source_text: str, mapped_set_names: tuple[str, ...] = ()) -> bool:
    """Case-insensitive substring search for the approved keyword families."""
    if not isinstance(source_text, str):
        raise ValueError("source_text must be a string")
    lowered = source_text.lower()
    for keyword in (*BASE_KEYWORDS, *mapped_set_names):
        if not keyword or not keyword.strip():
            raise ValueError("keyword/mapped-set names must be non-empty")
        if keyword.lower() in lowered:
            return True
    return False


def _validate_path(rel: str, *, where: str) -> str:
    if not rel or not rel.strip():
        raise ValueError(f"{where}: relative_path must be non-empty")
    eligible, reason = file_eligibility(rel)
    if not eligible:
        raise ValueError(f"{where}: ineligible frame path {rel!r} ({reason})")
    return rel


def classify_cells(records: list[FrameRecord],
                   mapped_set_names: tuple[str, ...] = ()) -> dict:
    """Classifies frame records into the four mutually exclusive cells.

    Returns a dict with per-cell sorted path lists, the known-example list
    (kept outside the independent frame) and the nonempty-cell count ``k``.
    Duplicate paths and ineligible paths are rejected."""
    seen: set[str] = set()
    cells: dict[str, list[str]] = {cell: [] for cell in CELL_ORDER}
    known: list[str] = []
    for idx, rec in enumerate(records):
        if type(rec.known_example) is not bool:
            raise ValueError("known_example must be boolean")
        rel = _validate_path(normalize_relative_path(rec.relative_path), where=f"frame record {idx + 1}")
        if rel in seen:
            raise ValueError(f"duplicate frame path: {rel}")
        seen.add(rel)
        if type(rec.predicted_positive) is not bool or (rec.keyword_hit is not None and type(rec.keyword_hit) is not bool):
            raise ValueError("prediction and keyword flags must be boolean")
        if rec.known_example:
            known.append(rel)
            continue
        if rec.source_text is not None:
            hit = keyword_hit(rec.source_text, mapped_set_names)
        elif rec.keyword_hit is not None:
            hit = bool(rec.keyword_hit)
        else:
            raise ValueError(f"{rel}: either source_text or keyword_hit must be supplied")
        cell = ("C1" if rec.predicted_positive else "C2") if hit else ("C3" if rec.predicted_positive else "C4")
        cells[cell].append(rel)
    for cell in cells:
        cells[cell].sort()  # ordinal (Unicode code-point) order
    nonempty = sum(1 for cell in CELL_ORDER if cells[cell])
    return {
        "cells": cells,
        "known_examples_excluded": sorted(known),
        "nonempty_cells": nonempty,
        "frame_size": sum(len(v) for v in cells.values()),
    }


def fisher_yates_shuffle(values: list[str], rng: random.Random) -> list[str]:
    """Explicit Fisher-Yates shuffle on a copy, driven by ``rng``."""
    result = list(values)
    for i in range(len(result) - 1, 0, -1):
        j = rng.randrange(i + 1)
        result[i], result[j] = result[j], result[i]
    return result


@dataclass
class SamplingResult:
    cells: dict = field(default_factory=dict)          # cell -> {label, available, shuffled_order, drawn, inclusion_probability}
    nonempty_cells: int = 0
    cap_per_cell: int | None = None
    workload: dict | None = None
    known_examples_excluded: list[str] = field(default_factory=list)
    total_drawn: int = 0
    status: str = ""

    def drawn_paths(self) -> list[str]:
        """All drawn paths in cell order C1..C4 (analyst ordering)."""
        out: list[str] = []
        for cell in CELL_ORDER:
            out.extend(self.cells[cell]["drawn"])
        return out

    def to_manifest(self) -> dict:
        """Analyst-only reproducibility manifest (contains cell labels)."""
        return {
            "seed": SAMPLING_SEED,
            "runtime": platform.python_version(),
            "empty_cells": [c for c in CELL_ORDER if not self.cells[c]["available"]],
            "forecast_minutes": (self.total_drawn * self.workload["median_minutes"]
                                 if self.workload and self.total_drawn else None),
            "method": "random.Random(13013), Fisher-Yates over ordinally sorted paths "
                      "in cell order C1, C2, C3, C4; draw without replacement",
            "nonempty_cells_k": self.nonempty_cells,
            "cap_per_cell": self.cap_per_cell,
            "status": self.status,
            "workload": self.workload,
            "known_examples_excluded": self.known_examples_excluded,
            "total_drawn": self.total_drawn,
            "cells": {
                cell: {
                    "label": self.cells[cell]["label"],
                    "available": self.cells[cell]["available"],
                    "ordered_paths": sorted(self.cells[cell]["shuffled_order"]),
                    "shuffled_order": self.cells[cell]["shuffled_order"],
                    "drawn": self.cells[cell]["drawn"],
                    "inclusion_probability": self.cells[cell]["inclusion_probability"],
                }
                for cell in CELL_ORDER
            },
        }


def draw_jellyfin_sample(records: list[FrameRecord],
                         *,
                         mapped_set_names: tuple[str, ...] = (),
                         median_minutes: float | None = None,
                         budget_minutes: float = DEFAULT_BUDGET_MINUTES,
                         cap_per_cell: int | None = None) -> SamplingResult:
    """Draws the independent Jellyfin sample without replacement.

    Exactly one cap source must be effective:
    - ``cap_per_cell`` given explicitly (validated 0..MAX_PER_CELL_CAP), or
    - ``median_minutes`` given (the measured/supplied pilot median ``m``):
      the Table C9 cap is then computed from the frame's actual ``k``.
    With neither, no draw is made and the status is PENDING_CAP_INPUTS --
    this module never invents a median or assumes ``k``.
    ``median_minutes`` must be positive and finite when supplied."""
    if type(budget_minutes) not in (int, float) or not math.isfinite(budget_minutes) or budget_minutes < 0:
        raise ValueError("expected finite nonnegative budget")
    if cap_per_cell is not None and median_minutes is not None:
        raise ValueError("supply either cap_per_cell or median_minutes, not both")
    classified = classify_cells(records, mapped_set_names)
    cells_sorted = classified["cells"]
    k = classified["nonempty_cells"]

    workload: dict | None = None
    effective_cap: int | None = None
    status = ""
    if cap_per_cell is not None:
        if isinstance(cap_per_cell, bool) or not isinstance(cap_per_cell, int):
            raise ValueError("cap_per_cell must be an integer")
        if cap_per_cell < 0 or cap_per_cell > MAX_PER_CELL_CAP:
            raise ValueError(f"cap_per_cell must be between 0 and {MAX_PER_CELL_CAP}")
        effective_cap = cap_per_cell
        status = "DRAWN_WITH_EXPLICIT_CAP"
    elif median_minutes is not None:
        if isinstance(median_minutes, bool) or not isinstance(median_minutes, (int, float)) \
                or not math.isfinite(median_minutes) or median_minutes <= 0:
            raise ValueError("median_minutes (pilot median m) must be a positive finite number when supplied")
        workload = calculate_workload([float(median_minutes)],
                                      budget_minutes=budget_minutes, nonempty_cells=k).to_dict()
        # Only a summary median was supplied. Do not report a fictional one-row timing study.
        for field in ("total_timing_rows", "completed_nonzero_durations", "ignored_zero_durations", "missing_durations"):
            workload.pop(field, None)
        workload["input"] = "supplied median"
        effective_cap = workload["cap_per_cell"]
        status = "DRAWN_WITH_WORKLOAD_CAP" if effective_cap else workload["status"]
    else:
        status = "PENDING_CAP_INPUTS"

    rng = random.Random(SAMPLING_SEED)
    cells: dict = {}
    total = 0
    for cell in CELL_ORDER:
        available = list(cells_sorted[cell])
        shuffled = fisher_yates_shuffle(available, rng)
        drawn = shuffled[:effective_cap] if effective_cap is not None else []
        n = len(drawn)
        total += n
        cells[cell] = {
            "label": CELL_LABELS[cell],
            "available": len(available),
            "shuffled_order": shuffled,
            "drawn": drawn,
            "inclusion_probability": (n / len(available)) if available and n else None,
        }
    if k == 0:
        status = "NO_NONEMPTY_CELLS"
        effective_cap = 0
    elif effective_cap is None:
        status = "PENDING_CAP_INPUTS"
    elif effective_cap == 0:
        status = "NO_DRAW_CAP_ZERO"
    return SamplingResult(cells=cells, nonempty_cells=k, cap_per_cell=effective_cap,
                          workload=workload, known_examples_excluded=classified["known_examples_excluded"],
                          total_drawn=total, status=status)


@dataclass(frozen=True)
class CensusRecord:
    """One Todo census handler file (all eligible handlers, no sampling)."""
    relative_path: str
    is_request_handler: bool = True
    known_example: bool = False


def build_todo_census(records: list[CensusRecord]) -> dict:
    """Todo census frame: every eligible application request handler.

    Non-handler and ineligible records are rejected (the census covers
    handlers; use the Jellyfin frame for whole-file sampling). Previously
    known examples stay flagged inside the census but are reported as a
    separate descriptive subset, never merged into independent estimates."""
    seen: set[str] = set()
    handlers: list[dict] = []
    for idx, rec in enumerate(records):
        if type(rec.known_example) is not bool:
            raise ValueError("known_example must be boolean")
        rel = _validate_path(normalize_relative_path(rec.relative_path), where=f"census record {idx + 1}")
        if rel in seen:
            raise ValueError(f"duplicate census path: {rel}")
        seen.add(rel)
        if rec.is_request_handler is not True:
            raise ValueError(f"{rel}: Todo census covers request handlers only; {rel} is not a handler")
        handlers.append({
            "file_id": stable_file_id(rel), "relative_path": rel,
            "known_example": bool(rec.known_example), "in_census": True,
        })
    handlers.sort(key=lambda r: r["relative_path"])
    known = [h["relative_path"] for h in handlers if h["known_example"]]
    return {
        "handlers": handlers,
        "known_examples": known,
        "handler_count": len(handlers),
        "independent_subset_count": len(handlers) - len(known),
        "method": "census: all eligible application request handlers; no sampling draw",
    }
