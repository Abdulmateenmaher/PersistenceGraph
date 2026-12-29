"""Independent architectural reference labels (Stage 6, Proposal Section 4.8/4.9).

Module labels are documented responsibilities recorded BEFORE viewing
partitions, stored outside graph construction/weight selection/clustering.
Conflicting, shared or undocumented classes remain unassigned. Coverage is
the fraction of V carrying one unambiguous label.

External agreement (Proposal Section 4.9, no invented metrics):
- separation = fraction of same-module labelled pairs assigned apart;
- mixing     = fraction of different-module labelled pairs assigned together.
A missing pair category makes its rate unavailable (None), never zero.
Counts use O(N) contingency counting, not a dense pair matrix.

Labels must never be generated from the persistence graph being evaluated;
this module only imports, validates and compares researcher-supplied labels.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class LabelRecord:
    class_id: str
    module: str | None
    source: str = ""
    reason: str = ""
    status: str = ""
    revision: str = ""


@dataclass
class LabelValidation:
    class_count: int
    labelled: dict[str, str] = field(default_factory=dict)   # class -> module (unambiguous only)
    ambiguous: list[str] = field(default_factory=list)       # conflicting modules / shared
    unassigned: list[str] = field(default_factory=list)      # no label row
    unknown: list[str] = field(default_factory=list)         # labelled but not in V
    conflicts: list[dict] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)      # exact duplicate rows seen
    coverage: float | None = None                            # labelled / |V|; None when |V| = 0

    def to_dict(self) -> dict:
        return {
            "class_count": self.class_count,
            "labelled_count": len(self.labelled),
            "coverage": self.coverage,
            "labelled": dict(sorted(self.labelled.items())),
            "ambiguous": self.ambiguous,
            "ambiguous_count": len(self.ambiguous),
            "unassigned_count": len(self.unassigned),
            "unassigned": self.unassigned,
            "unknown_class_ids": self.unknown,
            "conflicts": self.conflicts,
            "duplicate_rows": self.duplicates,
        }


def load_labels_csv(path: Path) -> list[LabelRecord]:
    """Loads columns class_id,module,source,reason (header-based, case-insensitive).

    An empty module cell means explicitly unassigned/ambiguous as recorded
    with a reason; the module string "ambiguous" is treated as ambiguous."""
    path = Path(path)
    records: list[LabelRecord] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"label CSV has no header row: {path}")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        if len(headers) != len(reader.fieldnames):
            raise ValueError("duplicate or empty reference headers")
        for required in ("class_id", "module"):
            if required not in headers:
                raise ValueError(f"label CSV missing required column '{required}': {path}")
        for line_no, row in enumerate(reader, start=2):
            if None in row or None in row.values():
                raise ValueError("malformed label CSV row")
            class_id = (row.get(headers["class_id"]) or "").strip()
            if not class_id:
                raise ValueError(f"label CSV line {line_no}: empty class_id")
            module = (row.get(headers["module"]) or "").strip()
            records.append(LabelRecord(
                class_id=class_id,
                module=module or None,
                status=row.get(headers.get("status"), "").strip(),
                revision=row.get(headers.get("revision"), "").strip(),
                source=(row.get(headers.get("source", ""), "") or "").strip() if "source" in headers else "",
                reason=(row.get(headers.get("reason", ""), "") or "").strip() if "reason" in headers else "",
            ))
    return records


def load_labels_json(path: Path) -> list[LabelRecord]:
    """Loads a JSON list of {class_id, module, source?, reason?} objects, or a
    {class_id: module-or-null} object."""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    records: list[LabelRecord] = []
    if isinstance(data, dict):
        for class_id in sorted(data):
            module = data[class_id]
            if module is not None and not isinstance(module, str):
                raise ValueError("expected a module string or null")
            records.append(LabelRecord(class_id=str(class_id),
                                       module=str(module) if module else None))
        return records
    if isinstance(data, list):
        for idx, item in enumerate(data):
            if not isinstance(item, dict) or "class_id" not in item:
                raise ValueError(f"label JSON record {idx + 1}: expected object with class_id")
            if any(not isinstance(item.get(k, ""), str) for k in ("class_id", "source", "reason", "revision", "status")):
                raise ValueError("expected string reference fields")
            module = item.get("module")
            if module is not None and not isinstance(module, str):
                raise ValueError("expected a module string or null")
            records.append(LabelRecord(class_id=str(item["class_id"]),
                                       module=str(module).strip() if module and str(module).strip() else None,
                                       source=item.get("source", ""), reason=item.get("reason", ""),
                                       status=item.get("status", ""), revision=item.get("revision", "")))
        return records
    raise ValueError("label JSON must be a list of records or a class->module object")


def load_labels(path: Path) -> list[LabelRecord]:
    path = Path(path)
    if path.suffix.lower() == ".csv":
        return load_labels_csv(path)
    if path.suffix.lower() == ".json":
        return load_labels_json(path)
    raise ValueError(f"unsupported label file type: {path.suffix} (expected .csv or .json)")


def validate_labels(class_ids: list[str], records: list[LabelRecord]) -> LabelValidation:
    """Validates researcher-supplied labels against the node set V.

    - duplicate rows with the same module: reported, harmless;
    - duplicate rows with different modules: conflict -> ambiguous (unassigned);
    - module recorded as "ambiguous" (case-insensitive) or empty: unassigned/ambiguous;
    - labels for classes outside V: reported as unknown, excluded from coverage."""
    if any(not isinstance(c, str) or not c.strip() for c in class_ids) or len(set(class_ids)) != len(class_ids):
        raise ValueError("class identifiers must be unique")
    node_set = set(class_ids)
    by_class: dict[str, list[str | None]] = defaultdict(list)
    seen_rows: set[tuple[str, str | None]] = set()
    duplicates: list[str] = []
    unknown: list[str] = []
    for rec in records:
        if not rec.class_id:
            raise ValueError("label record with empty class_id")
        status = rec.status.lower()
        if status not in {"", "assigned", "shared", "conflicting", "ambiguous", "undocumented", "unassigned"}:
            raise ValueError("unknown assignment status")
        module = rec.module if status in {"", "assigned"} else None
        key = (rec.class_id, module)
        if key in seen_rows:
            duplicates.append(rec.class_id)
            continue
        seen_rows.add(key)
        by_class[rec.class_id].append(module)
        if rec.class_id not in node_set:
            unknown.append(rec.class_id)

    labelled: dict[str, str] = {}
    ambiguous: list[str] = []
    conflicts: list[dict] = []
    for class_id in sorted(by_class):
        if class_id not in node_set:
            continue
        modules = by_class[class_id]
        distinct = sorted({m for m in modules if m and m.lower() != "ambiguous"})
        has_ambiguous_marker = any(m is None or m.lower() == "ambiguous" for m in modules)
        if len(distinct) > 1:
            ambiguous.append(class_id)
            conflicts.append({"class_id": class_id, "modules": distinct,
                              "reason": "conflicting module labels; class remains unassigned"})
        elif len(distinct) == 1 and not has_ambiguous_marker:
            labelled[class_id] = distinct[0]
        elif len(distinct) == 1 and has_ambiguous_marker:
            ambiguous.append(class_id)
            conflicts.append({"class_id": class_id, "modules": distinct,
                              "reason": "labelled and concurrently marked ambiguous; class remains unassigned"})
        else:
            ambiguous.append(class_id)
    unassigned = sorted(node_set - set(by_class))
    coverage = (len(labelled) / len(class_ids)) if class_ids else None
    return LabelValidation(class_count=len(class_ids), labelled=labelled,
                           ambiguous=sorted(ambiguous), unassigned=unassigned,
                           unknown=sorted(set(unknown)), conflicts=conflicts,
                           duplicates=duplicates, coverage=coverage)


def separation_mixing(class_ids: list[str], labelled: dict[str, str], membership) -> dict:
    """Separation/mixing over unambiguously labelled pairs (Proposal 4.9).

    ``membership`` aligns with ``class_ids``. Rates are None when their pair
    denominator is zero, and counts always accompany the rates."""
    labels = list(membership)
    if len(labels) != len(class_ids):
        raise ValueError("membership length must match class list")
    index_of = {c: i for i, c in enumerate(class_ids)}
    unknown = set(labelled) - set(class_ids)
    if unknown:
        raise ValueError(f"labelled classes outside the class list: {sorted(unknown)}")

    # Per module: total same-module pairs and together pairs (by community).
    module_members: dict[str, list[int]] = defaultdict(list)
    for class_id, module in labelled.items():
        module_members[module].append(index_of[class_id])
    same_total = 0
    same_together = 0
    for members in module_members.values():
        n = len(members)
        same_total += n * (n - 1) // 2
        together = Counter(labels[i] for i in members)
        same_together += sum(c * (c - 1) // 2 for c in together.values())
    same_apart = same_total - same_together

    labelled_idx = [index_of[c] for c in labelled]
    together_all = sum(c * (c - 1) // 2 for c in Counter(labels[i] for i in labelled_idx).values())
    total_labelled_pairs = len(labelled_idx) * (len(labelled_idx) - 1) // 2
    diff_total = total_labelled_pairs - same_total
    diff_together = together_all - same_together

    return {
        "labelled_classes": len(labelled),
        "same_module_pairs": same_total,
        "same_module_apart": same_apart,
        "same_module_together": same_together,
        "separation_rate": (same_apart / same_total) if same_total else None,
        "different_module_pairs": diff_total,
        "different_module_together": diff_together,
        "mixing_rate": (diff_together / diff_total) if diff_total else None,
    }

def lock_labels(path: Path, class_ids: list[str], revision: str, out: Path) -> str:
    """Only evidence-backed, revision-specific assignments can enter a lock."""
    from .review_lock import seal
    records = load_labels(path)
    for row in records:
        if (row.revision != revision or not row.status or not row.reason.strip()
                or (row.status.lower() == "assigned" and (not row.source.strip() or not row.module))):
            raise ValueError("missing reference provenance or stale revision")
    report = validate_labels(class_ids, records)
    if report.unknown or report.duplicates:
        raise ValueError("resolve unknown or duplicate reference identities before locking")
    return seal(out, revision, "modules", {
        "original" + path.suffix.lower(): path.read_bytes(),
        "coverage.json": json.dumps(report.to_dict(), sort_keys=True).encode(),
    })
