"""Unit tests for Table C9 review reconciliation (Phase H)."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_review import PilotFileRecord, write_pilot_review_package
from analysis.persistence_graph.reconciliation import (
    archive_completed_review,
    compute_metrics,
    match_file_operations,
    reconcile,
    sha256_file,
)


def _write_operations(path: Path, ops: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for op in ops:
            handle.write(json.dumps(op) + "\n")


class TestReconciliation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.review = self.root / "manual-review"
        write_pilot_review_package(
            [
                PilotFileRecord("src/ContextA.cs", has_context_reference=True),
                PilotFileRecord("src/RepoB.cs", is_repository_or_service=True),
            ],
            self.review,
            source_commit="test",
        )
        self._fill_review()
        self._fill_timing()
        self.extraction = self.root / "extraction"
        self.extraction.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _fill_review(self) -> None:
        fields = ["file_id", "relative_path", "group", "class_or_record", "method", "source_line",
                  "source_span", "context", "mapped_entity", "operation_family", "read_evidence",
                  "explicit_write_evidence", "tracked_modification_evidence",
                  "unsupported_operation_evidence", "unresolved_evidence", "explicit_negative_file",
                  "reviewer_notes", "review_date"]
        rows = [
            {"file_id": "PILOT-A", "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "10", "read_evidence": "FirstOrDefault"},
            {"file_id": "PILOT-A", "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "WriteA", "source_line": "20", "explicit_write_evidence": "AddAsync"},
            {"file_id": "PILOT-B", "relative_path": "src/RepoB.cs", "group": "2",
             "explicit_negative_file": "true"},
        ]
        with (self.review / "pilot-review-form.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def _fill_timing(self) -> None:
        rows = [
            {"file_id": "PILOT-A", "relative_path": "src/ContextA.cs", "group": "1",
             "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:10:00",
             "paused_minutes": "0", "active_review_minutes": "10", "identified_operations": "2",
             "negative_file_indicator": "false"},
            {"file_id": "PILOT-B", "relative_path": "src/RepoB.cs", "group": "2",
             "start_time": "2026-12-28 11:00:00", "finish_time": "2026-12-28 11:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "true"},
        ]
        with (self.review / "pilot-timing-form.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    def test_exact_matches_yield_perfect_metrics(self) -> None:
        _write_operations(self.extraction / "operations.jsonl", [
            {"operationid": "op-1", "category": "Read", "file": "src/ContextA.cs", "line": 10},
            {"operationid": "op-2", "category": "WriteA", "file": "src/ContextA.cs", "line": 20},
        ])
        result = reconcile(self.review, self.extraction, self.root / "recon", matching_rules_approved=True)
        metrics = result["metrics"]
        self.assertEqual(metrics["true_positives"], 2)
        self.assertEqual(metrics["false_positives"], 0)
        self.assertEqual(metrics["false_negatives"], 0)
        self.assertEqual(metrics["precision"], 1.0)
        self.assertEqual(metrics["recall"], 1.0)
        self.assertEqual(metrics["f1"], 1.0)
        self.assertEqual(metrics["negative_file"]["true_positive"], 1)

    def test_metrics_withheld_without_matching_approval(self) -> None:
        _write_operations(self.extraction / "operations.jsonl", [
            {"operationid": "op-1", "category": "Read", "file": "src/ContextA.cs", "line": 10},
        ])
        result = reconcile(self.review, self.extraction, self.root / "recon", matching_rules_approved=False)
        metrics = result["metrics"]
        self.assertTrue(result["researcher_decision_required"])
        self.assertIsNone(metrics["negative_file"]["agreement"])
        self.assertIsNone(metrics["precision"])
        self.assertIsNone(metrics["recall"])
        self.assertIsNone(metrics["f1"])
        # Raw counts still reported.
        self.assertEqual(metrics["true_positives"], 1)

    def test_unmatched_human_is_false_negative(self) -> None:
        # Human annotates a Read at line 99; no automated op within tolerance.
        with (self.review / "pilot-review-form.csv").open("w", newline="", encoding="utf-8") as handle:
            fields = ["file_id", "relative_path", "group", "operation_family", "source_line",
                      "read_evidence", "explicit_negative_file"]
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerow({"file_id": "PILOT-A", "relative_path": "src/ContextA.cs", "group": "1",
                             "operation_family": "Read", "source_line": "99", "read_evidence": "x",
                             "explicit_negative_file": ""})
            writer.writerow({"file_id": "PILOT-B", "relative_path": "src/RepoB.cs", "group": "2",
                             "operation_family": "", "source_line": "", "read_evidence": "",
                             "explicit_negative_file": "true"})
        _write_operations(self.extraction / "operations.jsonl", [
            {"operationid": "op-1", "category": "Read", "file": "src/ContextA.cs", "line": 10},
        ])
        result = reconcile(self.review, self.extraction, self.root / "recon", matching_rules_approved=True)
        metrics = result["metrics"]
        self.assertEqual(metrics["false_negatives"], 1)
        self.assertEqual(metrics["true_positives"], 0)
        self.assertEqual(metrics["recall"], 0.0)
        self.assertTrue(any(u["side"] == "human" for u in result["unmatched"]))

    def test_unmatched_automated_is_false_positive(self) -> None:
        _write_operations(self.extraction / "operations.jsonl", [
            {"operationid": "op-1", "category": "Read", "file": "src/ContextA.cs", "line": 10},
            {"operationid": "op-2", "category": "WriteA", "file": "src/ContextA.cs", "line": 20},
            {"operationid": "op-3", "category": "Read", "file": "src/ContextA.cs", "line": 99},
        ])
        result = reconcile(self.review, self.extraction, self.root / "recon", matching_rules_approved=True)
        metrics = result["metrics"]
        self.assertEqual(metrics["true_positives"], 2)
        self.assertEqual(metrics["false_positives"], 1)
        self.assertEqual(metrics["false_negatives"], 0)
        self.assertTrue(any(u["side"] == "automated" for u in result["unmatched"]))

    def test_archive_preserves_original_annotations(self) -> None:
        before_review = sha256_file(self.review / "pilot-review-form.csv")
        before_timing = sha256_file(self.review / "pilot-timing-form.csv")
        _write_operations(self.extraction / "operations.jsonl", [
            {"operationid": "op-1", "category": "Read", "file": "src/ContextA.cs", "line": 10},
        ])
        result = reconcile(self.review, self.extraction, self.root / "recon", matching_rules_approved=True)
        self.assertFalse(result["archive"]["original_files_modified"])
        self.assertEqual(sha256_file(self.review / "pilot-review-form.csv"), before_review)
        self.assertEqual(sha256_file(self.review / "pilot-timing-form.csv"), before_timing)
        # Archive contains fingerprints.
        self.assertIn("pilot-review-form.csv", result["archive"]["fingerprints"])

    def test_undefined_metrics_not_substituted(self) -> None:
        # No operations at all -> denominators are zero -> metrics undefined.
        m = compute_metrics([], negative_files_human=set(), negative_files_auto=set())
        self.assertIsNone(m["precision"])
        self.assertIsNone(m["recall"])
        self.assertIsNone(m["f1"])
        self.assertIsNone(m["operation_level_agreement"])

    def test_exact_before_nearby_and_missing_lines_unmatched(self):
        humans = [{"operation_family": "Read", "source_line": line} for line in ("9", "10", "")]
        auto = [{"operation_id": "a", "category": "Read", "line": 10},
                {"operation_id": "b", "category": "Read", "line": None}]
        result = match_file_operations(humans, auto)
        self.assertEqual([r["source_line"] for r in result.matched], ["10"])
        self.assertEqual(len(result.human_unmatched), 2)
        self.assertEqual(len(result.auto_unmatched), 1)

    def test_competing_candidates_require_review_in_either_direction(self):
        humans = [{"operation_family": "Read", "source_line": line} for line in ("9", "11")]
        auto = [{"operation_id": str(line), "category": "Read", "line": line} for line in (10, 12)]
        for h, a in [(humans, auto[:1]), (humans[1:], auto)]:
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                match_file_operations(h, a)

    def test_duplicate_prediction_id_refused(self):
        row = {"OperationId": "dup", "File": "src/ContextA.cs", "Category": "Read", "Line": 10}
        _write_operations(self.extraction / "operations.jsonl", [row, row])
        with self.assertRaisesRegex(ValueError, "duplicated"):
            reconcile(self.review, self.extraction, self.root / "archive", matching_rules_approved=True)

    def test_match_within_line_tolerance(self) -> None:
        human = [{"operation_family": "Read", "source_line": "10"}]
        auto = [{"operation_id": "op-1", "category": "Read", "line": 12}]
        m = match_file_operations(human, auto, line_tolerance=3)
        self.assertEqual(len(m.matched), 1)
        auto_far = [{"operation_id": "op-2", "category": "Read", "line": 20}]
        m2 = match_file_operations(human, auto_far, line_tolerance=3)
        self.assertEqual(len(m2.matched), 0)


if __name__ == "__main__":
    unittest.main()
