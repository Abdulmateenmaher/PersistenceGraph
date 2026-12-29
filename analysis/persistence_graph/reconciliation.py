"""Table C9 review reconciliation: completed human annotations vs automated extraction.

This module **prepares** reconciliation support. It is enabled only after the
human annotations have been validated in ``Completed`` mode and preserved. It
never modifies the original human annotations: the completed review is archived
first, SHA-256 fingerprints are recorded, and all output goes to a separate
directory.

Matching methodology (documented for researcher approval)
---------------------------------------------------------
A human annotation row and an automated operation are considered a match when:

1. they refer to the same selected file (the operation's ``File`` normalized to
   a selected relative path via a trailing-path match, so absolute and
   project-relative operation paths both resolve);
2. their operation category agrees (``operation_family`` == ``Category``);
3. their source lines are within ``line_tolerance`` lines of each other.

Precision / recall / F1 are computed over the **defined persistence families**
(``Read``, ``WriteA``, ``WriteB``). ``Unsupported`` and ``Unresolved`` cases are
reported with their own match statistics but are not mixed into the main
precision/recall, because they are not confirmed persistence operations.

Because the approved protocol does not fully specify these matching criteria,
the derived metrics are **gated**: they are only produced when the researcher
explicitly approves the matching rules (``matching_rules_approved=True``).
Raw matched / unmatched counts are always reported so disagreements can be
inspected. Unmatched cases are never treated as automatically adjudicated.
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .inputs import read_csv_rows

DEFINED_FAMILIES = ("Read", "WriteA", "WriteB")
ALL_FAMILIES = ("Read", "WriteA", "WriteB", "Unsupported", "Unresolved")

DEFAULT_LINE_TOLERANCE = 3

REVIEW_FORM_COLUMNS = (
    "file_id",
    "relative_path",
    "group",
    "operation_family",
    "source_line",
)


def sha256_file(path: Path) -> str:
    path = Path(path)
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _normalize_separators(path: str) -> str:
    return path.replace("\\", "/")


def _resolve_operation_path(op_file: str, selected_paths: set[str]) -> str | None:
    """Map an operation ``File`` to a selected relative path via trailing match."""
    norm = _normalize_separators(op_file or "")
    if not norm:
        return None
    candidates = [rel for rel in selected_paths if norm == _normalize_separators(rel)
                  or norm.endswith("/" + _normalize_separators(rel))]
    if len(candidates) > 1:
        raise ValueError(f"Ambiguous selected file for {norm}. Researcher review required.")
    return candidates[0] if candidates else None


def load_selected_paths(manual_review_dir: Path) -> dict[str, dict[str, str]]:
    """Load ``file_id -> {relative_path, group}`` from pilot-selected-files.csv."""
    rows = read_csv_rows(Path(manual_review_dir) / "pilot-selected-files.csv", ("file_id", "relative_path", "group"))
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        result[row["file_id"]] = {"relative_path": row["relative_path"], "group": row["group"]}
    return result


def load_human_annotations(manual_review_dir: Path) -> dict[str, list[dict]]:
    """Load human operation annotations grouped by selected relative path."""
    rows = read_csv_rows(
        Path(manual_review_dir) / "pilot-review-form.csv",
        REVIEW_FORM_COLUMNS,
    )
    by_path: dict[str, list[dict]] = {}
    for row in rows:
        family = row["operation_family"].strip()
        if not family:
            continue  # identity / negative rows carry no operation annotation
        by_path.setdefault(row["relative_path"], []).append(
            {
                "operation_family": family,
                "source_line": row["source_line"],
                "method": row.get("method", ""),
                "context": row.get("context", ""),
                "mapped_entity": row.get("mapped_entity", ""),
            }
        )
    return by_path


def load_negative_files(manual_review_dir: Path) -> set[str]:
    """Return the set of selected relative paths marked as explicit negative files."""
    rows = read_csv_rows(
        Path(manual_review_dir) / "pilot-review-form.csv",
        ("file_id", "relative_path", "explicit_negative_file"),
    )
    negatives: set[str] = set()
    for row in rows:
        if row["explicit_negative_file"].strip().lower() in ("true", "1", "yes", "y", "t"):
            negatives.add(row["relative_path"])
    return negatives


def load_automated_operations(
    extraction_dir: Path,
    selected_paths: set[str],
) -> dict[str, list[dict]]:
    """Load automated operations from operations.jsonl, grouped by selected relative path."""
    extraction_dir = Path(extraction_dir)
    ops_path = extraction_dir / "operations.jsonl"
    if not ops_path.is_file():
        raise FileNotFoundError(f"Missing operations.jsonl: {ops_path}")
    by_path: dict[str, list[dict]] = {}
    seen_ids = set()
    with ops_path.open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            op = json.loads(line)
            lowered = {str(k).lower(): v for k, v in op.items()}
            rel = _resolve_operation_path(str(lowered.get("file", "")), selected_paths)
            if rel is None:
                continue
            op_id = lowered.get("operationid")
            if not op_id or op_id in seen_ids:
                raise ValueError("Missing or duplicated automated operation ID.")
            seen_ids.add(op_id)
            category = str(lowered.get("category", "")).strip()
            line_no = lowered.get("line")
            try:
                line_no = int(line_no) if line_no is not None else None
            except (TypeError, ValueError):
                line_no = None
            by_path.setdefault(rel, []).append(
                {
                    "operation_id": lowered.get("operationid", ""),
                    "category": category,
                    "line": line_no,
                    "kind": lowered.get("operationkind", ""),
                }
            )
    return by_path


@dataclass
class FileMatch:
    relative_path: str
    matched: list[dict] = field(default_factory=list)
    human_unmatched: list[dict] = field(default_factory=list)
    auto_unmatched: list[dict] = field(default_factory=list)


def match_file_operations(
    human_ops: list[dict],
    auto_ops: list[dict],
    *,
    line_tolerance: int = DEFAULT_LINE_TOLERANCE,
) -> FileMatch:
    """Reserve exact matches first. Stop for researcher review on competing candidates."""
    if line_tolerance < 0:
        raise ValueError("Line tolerance cannot be negative.")
    match = FileMatch(relative_path="")
    available = set(range(len(auto_ops)))
    pending = set(range(len(human_ops)))
    for tolerance in (0, line_tolerance):
        pairs = {}
        for i in sorted(pending):
            human = human_ops[i]
            line = _to_int(human.get("source_line"))
            if not line or line < 1:
                continue
            candidates = []
            for j in sorted(available):
                auto = auto_ops[j]
                target = _to_int(auto.get("line"))
                if (auto["category"] == human["operation_family"] and target and target > 0
                        and abs(line - target) <= tolerance):
                    candidates.append(j)
            if not candidates:
                continue
            if len(candidates) > 1 or candidates[0] in pairs.values():
                raise ValueError(f"Ambiguous {human['operation_family']} near line {line}. Researcher review required.")
            pairs[i] = candidates[0]
        for i, j in pairs.items():
            pending.remove(i)
            available.remove(j)
            match.matched.append({**human_ops[i], "matched_operation_id": auto_ops[j]["operation_id"],
                                  "automated_line": auto_ops[j]["line"]})
    match.human_unmatched = [human_ops[i] for i in sorted(pending)]
    match.auto_unmatched = [auto_ops[j] for j in sorted(available)]
    return match


def _to_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _safe_ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None  # mathematically undefined; never substituted with 0 or 1
    return numerator / denominator


def compute_metrics(
    matches: list[FileMatch],
    *,
    negative_files_human: set[str],
    negative_files_auto: set[str],
) -> dict:
    """Compute gated reconciliation metrics over the defined persistence families."""
    tp = fp = fn = 0
    unsupported_matched = unsupported_unmatched = 0
    unresolved_matched = unresolved_unmatched = 0
    files_with_disagreement = 0
    total_files = len(matches)

    for m in matches:
        disagreement = False
        for op in m.matched:
            if op["operation_family"] in DEFINED_FAMILIES:
                tp += 1
            elif op["operation_family"] == "Unsupported":
                unsupported_matched += 1
            elif op["operation_family"] == "Unresolved":
                unresolved_matched += 1
        for op in m.human_unmatched:
            if op["operation_family"] in DEFINED_FAMILIES:
                fn += 1
                disagreement = True
            elif op["operation_family"] == "Unsupported":
                unsupported_unmatched += 1
            elif op["operation_family"] == "Unresolved":
                unresolved_unmatched += 1
        for op in m.auto_unmatched:
            if op["category"] in DEFINED_FAMILIES:
                fp += 1
                disagreement = True
            elif op["category"] == "Unsupported":
                unsupported_unmatched += 1
            elif op["category"] == "Unresolved":
                unresolved_unmatched += 1
        if disagreement:
            files_with_disagreement += 1

    precision = _safe_ratio(tp, tp + fp)
    recall = _safe_ratio(tp, tp + fn)
    if precision is None or recall is None or (precision + recall) == 0:
        f1 = None
    else:
        f1 = 2 * precision * recall / (precision + recall)

    operation_agreement = _safe_ratio(tp, tp + fp + fn)
    file_agreement = _safe_ratio(total_files - files_with_disagreement, total_files)

    # Negative-file agreement: human negative vs automated absence of operations.
    neg_tp = len(negative_files_human & negative_files_auto)
    neg_fp = len(negative_files_auto - negative_files_human)
    neg_fn = len(negative_files_human - negative_files_auto)
    negative_agreement = _safe_ratio(neg_tp, len(negative_files_human | negative_files_auto))

    return {
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "operation_level_agreement": operation_agreement,
        "file_level_agreement": file_agreement,
        "files_with_disagreement": files_with_disagreement,
        "total_files": total_files,
        "unsupported_matched": unsupported_matched,
        "unsupported_unmatched": unsupported_unmatched,
        "unresolved_matched": unresolved_matched,
        "unresolved_unmatched": unresolved_unmatched,
        "negative_file": {
            "true_positive": neg_tp,
            "false_positive": neg_fp,
            "false_negative": neg_fn,
            "agreement": negative_agreement,
        },
    }


def archive_completed_review(
    manual_review_dir: Path,
    archive_dir: Path,
    *,
    now: datetime | None = None,
) -> dict:
    """Copy the completed review forms and manifest into ``archive_dir`` and record fingerprints.

    The original files are left untouched. Returns a manifest with SHA-256
    fingerprints of the archived review and timing files.
    """
    manual_review_dir = Path(manual_review_dir)
    archive_dir = Path(archive_dir)
    if archive_dir.exists() and any(archive_dir.iterdir()):
        raise FileExistsError(f"Archive directory is not empty: {archive_dir}")
    archive_dir.mkdir(parents=True, exist_ok=True)

    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d_%H%M%S")
    copied: dict[str, str] = {}
    for name in (
        "pilot-selected-files.csv",
        "pilot-review-form.csv",
        "pilot-timing-form.csv",
        "pilot-sampling-manifest.json",
        "pilot-review-disclosure.md",
        "pilot-file-inventory.csv",
        "pilot-annotation-guide.md",
        "pilot-review-instructions.md",
    ):
        src = manual_review_dir / name
        if src.is_file():
            shutil.copy2(src, archive_dir / name)
            copied[name] = str(archive_dir / name)

    fingerprints = {
        name: sha256_file(archive_dir / name)
        for name in copied
    }
    manifest = {
        "archived_at_utc": (now or datetime.now(timezone.utc)).isoformat(),
        "archive_stamp": stamp,
        "source_dir": str(manual_review_dir),
        "archived_files": copied,
        "fingerprints": fingerprints,
        "original_files_modified": False,
    }
    (archive_dir / "reconciliation-archive-manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def reconcile(
    manual_review_dir: Path,
    extraction_dir: Path,
    archive_dir: Path,
    *,
    line_tolerance: int = DEFAULT_LINE_TOLERANCE,
    matching_rules_approved: bool = False,
    now: datetime | None = None,
) -> dict:
    """Run the full reconciliation pipeline and return a structured result."""
    selected = load_selected_paths(manual_review_dir)
    selected_paths = {info["relative_path"] for info in selected.values()}

    archive_manifest = archive_completed_review(manual_review_dir, archive_dir, now=now)

    human_by_path = load_human_annotations(archive_dir)
    auto_by_path = load_automated_operations(extraction_dir, selected_paths)
    negatives_human = load_negative_files(archive_dir)

    matches: list[FileMatch] = []
    for rel in sorted(selected_paths):
        fm = match_file_operations(
            human_by_path.get(rel, []),
            auto_by_path.get(rel, []),
            line_tolerance=line_tolerance,
        )
        fm.relative_path = rel
        matches.append(fm)

    negatives_auto = {rel for rel in selected_paths if rel not in auto_by_path or not auto_by_path[rel]}
    metrics = compute_metrics(matches, negative_files_human=negatives_human, negative_files_auto=negatives_auto)

    unmatched_report = []
    for m in matches:
        for op in m.human_unmatched:
            unmatched_report.append({"file": m.relative_path, "side": "human", "operation": op})
        for op in m.auto_unmatched:
            unmatched_report.append({"file": m.relative_path, "side": "automated", "operation": op})

    decision_note = (
        "Matching criteria are not yet approved by the researcher. Raw matched/unmatched counts are "
        "reported above; derived precision/recall/F1/agreement metrics are withheld pending an explicit "
        "researcher decision on the matching rule (file path normalization, category equality and line "
        "tolerance). Unmatched cases are reported for investigation and are never auto-adjudicated."
    )
    if matching_rules_approved:
        decision_note = "Matching rules approved for this comparison."
    else:
        metrics["negative_file"]["agreement"] = None
        for key in (
            "precision",
            "recall",
            "f1",
            "operation_level_agreement",
            "file_level_agreement",
        ):
            metrics[key] = None

    return {
        "archive": archive_manifest,
        "matching_rules": {
            "file_match": "normalized trailing-path match of operation File against selected relative_path",
            "category_match": "operation_family == Category",
            "line_tolerance": line_tolerance,
            "defined_families": list(DEFINED_FAMILIES),
        },
        "matching_rules_approved": matching_rules_approved,
        "researcher_decision_required": not matching_rules_approved,
        "decision_note": decision_note,
        "metrics": metrics,
        "files": [
            {
                "relative_path": m.relative_path,
                "matched": m.matched,
                "human_unmatched": m.human_unmatched,
                "automated_unmatched": m.auto_unmatched,
            }
            for m in matches
        ],
        "unmatched": unmatched_report,
        "pilot_feasibility_only": True,
        "caveat": (
            "The pilot uses a small, deterministically selected feasibility sample; these numbers do not "
            "support broad extractor-accuracy claims."
        ),
    }


def write_reconciliation_reports(result: dict, output_dir: Path) -> dict:
    """Write reconciliation JSON and Markdown reports into ``output_dir``."""
    output_dir = Path(output_dir)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"Output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    (output_dir / "reconciliation-report.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )

    metrics = result["metrics"]
    lines = [
        "# Stage 5 Review Reconciliation Report",
        "",
        f"- Matching rules approved: **{result['matching_rules_approved']}**",
        f"- Researcher decision required: **{result['researcher_decision_required']}**",
        "",
        "## Matching methodology",
        "",
        f"- File match: {result['matching_rules']['file_match']}",
        f"- Category match: {result['matching_rules']['category_match']}",
        f"- Line tolerance: {result['matching_rules']['line_tolerance']} lines",
        "",
        "## Metrics (defined persistence families: Read, WriteA, WriteB)",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| True positives | {metrics['true_positives']} |",
        f"| False positives | {metrics['false_positives']} |",
        f"| False negatives | {metrics['false_negatives']} |",
        f"| Precision | {_fmt_metric(metrics['precision'])} |",
        f"| Recall | {_fmt_metric(metrics['recall'])} |",
        f"| F1 | {_fmt_metric(metrics['f1'])} |",
        f"| Operation-level agreement | {_fmt_metric(metrics['operation_level_agreement'])} |",
        f"| File-level agreement | {_fmt_metric(metrics['file_level_agreement'])} |",
        f"| Files with disagreement | {metrics['files_with_disagreement']} / {metrics['total_files']} |",
        "",
        "## Unsupported / Unresolved cases",
        "",
        f"- Unsupported matched: {metrics['unsupported_matched']}, unmatched: {metrics['unsupported_unmatched']}",
        f"- Unresolved matched: {metrics['unresolved_matched']}, unmatched: {metrics['unresolved_unmatched']}",
        "",
        "## Negative files",
        "",
        f"- True positive: {metrics['negative_file']['true_positive']}",
        f"- False positive: {metrics['negative_file']['false_positive']}",
        f"- False negative: {metrics['negative_file']['false_negative']}",
        f"- Agreement: {_fmt_metric(metrics['negative_file']['agreement'])}",
        "",
        "## Unmatched cases (for researcher investigation)",
        "",
    ]
    if result["unmatched"]:
        for item in result["unmatched"]:
            lines.append(
                f"- {item['file']} [{item['side']}]: {json.dumps(item['operation'], sort_keys=True)}"
            )
    else:
        lines.append("- None.")
    lines += [
        "",
        "## Caveat",
        "",
        result["caveat"],
        "",
    ]
    if result["researcher_decision_required"]:
        lines += ["## Required researcher decision", "", result["decision_note"], ""]
    (output_dir / "reconciliation-report.md").write_text("\n".join(lines), encoding="utf-8")
    return {"json": str(output_dir / "reconciliation-report.json"), "markdown": str(output_dir / "reconciliation-report.md")}


def _fmt_metric(value: float | None) -> str:
    if value is None:
        return "undefined"
    return f"{value:.4f}"
