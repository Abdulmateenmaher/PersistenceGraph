"""Unit tests for Table C9 pilot manual review / timing form validation."""

from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_review import (
    PilotFileRecord,
    write_pilot_review_package,
)
from analysis.persistence_graph.pilot_review_validation import (
    MODE_COMPLETED,
    MODE_STRUCTURE_ONLY,
    validate_manual_review_package,
)


def _rewrite(path: Path, rows: list[dict]) -> None:
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


class _PackageFixture(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name) / "review"
        self.records = [
            PilotFileRecord("src/ContextA.cs", has_context_reference=True),
            PilotFileRecord("src/RepoB.cs", is_repository_or_service=True),
            PilotFileRecord("src/OtherC.cs"),
        ]
        write_pilot_review_package(self.records, self.dir, source_commit="test")
        self.review_csv = self.dir / "pilot-review-form.csv"
        self.timing_csv = self.dir / "pilot-timing-form.csv"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _file_ids(self) -> list[str]:
        with self.review_csv.open(encoding="utf-8", newline="") as handle:
            return [r["file_id"] for r in csv.DictReader(handle)]

    def _fill_timing(self, rows: list[dict]) -> None:
        with self.timing_csv.open(encoding="utf-8", newline="") as handle:
            existing = list(csv.DictReader(handle))
        for row in rows:
            for existing_row in existing:
                if existing_row["file_id"] == row["file_id"]:
                    existing_row.update(row)
        _rewrite(self.timing_csv, existing)


class TestStructureOnlyMode(_PackageFixture):
    def test_blank_package_structure_only_is_valid(self) -> None:
        report = validate_manual_review_package(self.dir, mode=MODE_STRUCTURE_ONLY)
        self.assertEqual(report.status, "VALID")
        self.assertEqual(report.errors, [])
        self.assertEqual(report.selected_file_count, 3)
        self.assertEqual(report.timed_files, 0)

    def test_structure_only_counts_recorded_timings_in_partial_package(self) -> None:
        first, second, _ = self._file_ids()
        self._fill_timing([
            {"file_id": first, "start_time": "2026-12-28 10:00:00",
             "finish_time": "2026-12-28 10:03:00", "paused_minutes": "1",
             "active_review_minutes": "2"},
            {"file_id": second, "start_time": "2026-12-28 10:05:00"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_STRUCTURE_ONLY)
        self.assertEqual(report.status, "VALID")
        self.assertEqual(report.timed_files, 1)
        self.assertEqual(report.reviewed_files, 0)
        self.assertEqual(validate_manual_review_package(self.dir, mode=MODE_COMPLETED).status, "INVALID")

    def test_completed_mode_on_blank_package_is_invalid(self) -> None:
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("no operations" in e.message for e in report.errors))


class TestReviewFormValidation(_PackageFixture):
    def test_shortened_selection_cannot_satisfy_original_manifest(self):
        selected = self.dir / "pilot-selected-files.csv"
        with selected.open(encoding="utf8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        _rewrite(selected, rows[:-1])
        from analysis.persistence_graph.errors import GraphInputError
        with self.assertRaisesRegex(GraphInputError, "sampling manifest"):
            validate_manual_review_package(self.dir)

    def test_guided_requires_current_line_evidence_only(self):
        fid = self._file_ids()[0]
        row = {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
               "operation_family": "Read", "read_evidence": "fixture"}
        _rewrite(self.review_csv, [row])
        report = validate_manual_review_package(self.dir, mode=MODE_STRUCTURE_ONLY, annotation_file_id=fid)
        self.assertTrue(any("source_line" in e.message for e in report.errors))
        _rewrite(self.review_csv, [dict(row, source_line="4")])
        self.assertFalse(validate_manual_review_package(
            self.dir, mode=MODE_STRUCTURE_ONLY, annotation_file_id=fid).errors)

    def test_completed_requires_pause_and_negative_fields(self):
        report = validate_manual_review_package(self.dir)
        for name in ("paused_minutes", "negative_file_indicator"):
            self.assertTrue(any(name in e.message for e in report.errors))

    def test_multiple_operations_per_file_allowed(self) -> None:
        ids = self._file_ids()
        fid = ids[0]
        rows = [
            {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "10", "read_evidence": "FirstOrDefault"},
            {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "WriteA", "source_line": "20", "explicit_write_evidence": "AddAsync"},
            {"file_id": ids[1], "relative_path": "src/RepoB.cs", "group": "2",
             "explicit_negative_file": "true"},
            {"file_id": ids[2], "relative_path": "src/OtherC.cs", "group": "3",
             "explicit_negative_file": "true"},
        ]
        _rewrite(self.review_csv, rows)
        self._fill_timing([
            {"file_id": ids[0], "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:14:00",
             "paused_minutes": "2", "active_review_minutes": "12", "identified_operations": "2",
             "negative_file_indicator": "false"},
            {"file_id": ids[1], "start_time": "2026-12-28 11:00:00", "finish_time": "2026-12-28 11:03:00",
             "paused_minutes": "0", "active_review_minutes": "3", "identified_operations": "0",
             "negative_file_indicator": "true"},
            {"file_id": ids[2], "start_time": "2026-12-28 12:00:00", "finish_time": "2026-12-28 12:02:00",
             "paused_minutes": "0", "active_review_minutes": "2", "identified_operations": "0",
             "negative_file_indicator": "true"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "VALID", msg=str([e.message for e in report.errors]))
        self.assertEqual(report.reviewed_files, 3)  # includes explicit negatives

    def test_unknown_file_id_rejected(self) -> None:
        rows = [{"file_id": "PILOT-unknown", "relative_path": "x.cs", "group": "1",
                 "operation_family": "Read", "source_line": "1", "read_evidence": "e"}]
        _rewrite(self.review_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("Unknown file_id" in e.message for e in report.errors))

    def test_inconsistent_path_and_group_rejected(self) -> None:
        fid = self._file_ids()[0]
        rows = [{"file_id": fid, "relative_path": "src/Wrong.cs", "group": "3",
                 "operation_family": "Read", "source_line": "1", "read_evidence": "e"}]
        _rewrite(self.review_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        messages = " ".join(e.message for e in report.errors)
        self.assertIn("path mismatch", messages)
        self.assertIn("group mismatch", messages)

    def test_contradictory_positive_and_negative_rejected(self) -> None:
        fid = self._file_ids()[0]
        rows = [
            {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "1", "read_evidence": "e",
             "explicit_negative_file": "true"},
        ]
        _rewrite(self.review_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("contradicts" in e.message or "explicit negative" in e.message for e in report.errors))

    def test_duplicate_operation_annotation_rejected(self) -> None:
        fid = self._file_ids()[0]
        rows = [
            {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "10", "read_evidence": "e"},
            {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "10", "read_evidence": "e2"},
        ]
        _rewrite(self.review_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("duplicate operation annotation" in e.message for e in report.errors))

    def test_missing_evidence_rejected_in_completed_mode(self) -> None:
        fid = self._file_ids()[0]
        rows = [
            {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "WriteA", "source_line": "5"},  # no explicit_write_evidence
        ]
        _rewrite(self.review_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("no explicit_write_evidence" in e.message for e in report.errors))

    def test_invalid_operation_family_rejected(self) -> None:
        fid = self._file_ids()[0]
        rows = [
            {"file_id": fid, "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Magic", "source_line": "5", "read_evidence": "e"},
        ]
        _rewrite(self.review_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("invalid operation_family" in e.message for e in report.errors))

    def test_unsupported_and_unresolved_labels_preserved(self) -> None:
        ids = self._file_ids()
        rows = [
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Unsupported", "source_line": "5", "unsupported_operation_evidence": "raw SQL"},
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Unresolved", "source_line": "9", "unresolved_evidence": "ambiguous context"},
            {"file_id": ids[1], "relative_path": "src/RepoB.cs", "group": "2", "explicit_negative_file": "true"},
            {"file_id": ids[2], "relative_path": "src/OtherC.cs", "group": "3", "explicit_negative_file": "true"},
        ]
        _rewrite(self.review_csv, rows)
        self._fill_timing([
            {"file_id": ids[0], "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:05:00",
             "paused_minutes": "0", "active_review_minutes": "5", "identified_operations": "2",
             "negative_file_indicator": "false"},
            {"file_id": ids[1], "start_time": "2026-12-28 11:00:00", "finish_time": "2026-12-28 11:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "true"},
            {"file_id": ids[2], "start_time": "2026-12-28 12:00:00", "finish_time": "2026-12-28 12:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "true"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "VALID", msg=str([e.message for e in report.errors]))

    def test_negative_file_requires_explicit_decision(self) -> None:
        # One positive file; the other two keep their blank identity rows but have no
        # operations and no explicit negative decision.
        ids = self._file_ids()
        rows = [
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "1", "read_evidence": "e"},
            {"file_id": ids[1], "relative_path": "src/RepoB.cs", "group": "2"},
            {"file_id": ids[2], "relative_path": "src/OtherC.cs", "group": "3"},
        ]
        _rewrite(self.review_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("no explicit negative decision" in e.message for e in report.errors))


class TestTimingFormValidation(_PackageFixture):
    def _annotate_all_positive(self) -> None:
        ids = self._file_ids()
        rows = []
        for i, fid in enumerate(ids):
            rel = self.records[i].relative_path
            grp = str(self.records[i].group())
            rows.append({"file_id": fid, "relative_path": rel, "group": grp,
                         "operation_family": "Read", "source_line": str(i + 1), "read_evidence": "e"})
        _rewrite(self.review_csv, rows)

    def test_duplicate_timing_ids_rejected(self) -> None:
        ids = self._file_ids()
        _rewrite(self.timing_csv, [
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "false"},
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "false"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("Duplicate timing file_id" in e.message for e in report.errors))

    def test_missing_timing_row_for_selected_file_rejected(self) -> None:
        self._annotate_all_positive()
        ids = self._file_ids()
        _rewrite(self.timing_csv, [
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "1",
             "negative_file_indicator": "false"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("no timing row" in e.message for e in report.errors))

    def test_invalid_timestamp_rejected(self) -> None:
        self._annotate_all_positive()
        ids = self._file_ids()
        rows = []
        for i, fid in enumerate(ids):
            rel = self.records[i].relative_path
            grp = str(self.records[i].group())
            rows.append({"file_id": fid, "relative_path": rel, "group": grp,
                         "start_time": "not-a-time", "finish_time": "2026-12-28 10:01:00",
                         "paused_minutes": "0", "active_review_minutes": "1",
                         "identified_operations": "1", "negative_file_indicator": "false"})
        _rewrite(self.timing_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("not a valid timestamp" in e.message for e in report.errors))

    def test_negative_active_duration_rejected(self) -> None:
        self._annotate_all_positive()
        ids = self._file_ids()
        rows = []
        for i, fid in enumerate(ids):
            rel = self.records[i].relative_path
            grp = str(self.records[i].group())
            rows.append({"file_id": fid, "relative_path": rel, "group": grp,
                         "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:10:00",
                         "paused_minutes": "0", "active_review_minutes": "-2",
                         "identified_operations": "1", "negative_file_indicator": "false"})
        _rewrite(self.timing_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("negative" in e.message for e in report.errors))

    def test_active_duration_inconsistency_rejected(self) -> None:
        self._annotate_all_positive()
        ids = self._file_ids()
        rows = []
        for i, fid in enumerate(ids):
            rel = self.records[i].relative_path
            grp = str(self.records[i].group())
            # 10 min elapsed, 2 paused -> active must be ~8, but recorded 5.
            rows.append({"file_id": fid, "relative_path": rel, "group": grp,
                         "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:10:00",
                         "paused_minutes": "2", "active_review_minutes": "5",
                         "identified_operations": "1", "negative_file_indicator": "false"})
        _rewrite(self.timing_csv, rows)
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("inconsistent" in e.message for e in report.errors))

    def test_identified_operations_cross_check(self) -> None:
        ids = self._file_ids()
        rows = [
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "1", "read_evidence": "e"},
        ]
        for other in ids[1:]:
            rel = "src/RepoB.cs" if other == ids[1] else "src/OtherC.cs"
            grp = "2" if other == ids[1] else "3"
            rows.append({"file_id": other, "relative_path": rel, "group": grp,
                         "explicit_negative_file": "true"})
        _rewrite(self.review_csv, rows)
        self._fill_timing([
            {"file_id": ids[0], "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:05:00",
             "paused_minutes": "0", "active_review_minutes": "5", "identified_operations": "3",
             "negative_file_indicator": "false"},
            {"file_id": ids[1], "start_time": "2026-12-28 11:00:00", "finish_time": "2026-12-28 11:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "true"},
            {"file_id": ids[2], "start_time": "2026-12-28 12:00:00", "finish_time": "2026-12-28 12:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "true"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("identified_operations" in e.message and "!=" in e.message for e in report.errors))

    def test_negative_indicator_cross_check(self) -> None:
        ids = self._file_ids()
        rows = [{"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
                 "operation_family": "Read", "source_line": "1", "read_evidence": "e",
                 "explicit_negative_file": "true"}]
        # remove contradiction by making it a clean positive and negative files
        rows = [
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "1", "read_evidence": "e"},
            {"file_id": ids[1], "relative_path": "src/RepoB.cs", "group": "2",
             "explicit_negative_file": "true"},
            {"file_id": ids[2], "relative_path": "src/OtherC.cs", "group": "3",
             "explicit_negative_file": "true"},
        ]
        _rewrite(self.review_csv, rows)
        self._fill_timing([
            {"file_id": ids[0], "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:05:00",
             "paused_minutes": "0", "active_review_minutes": "5", "identified_operations": "1",
             "negative_file_indicator": "true"},  # should be false -> contradiction
            {"file_id": ids[1], "start_time": "2026-12-28 11:00:00", "finish_time": "2026-12-28 11:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "true"},
            {"file_id": ids[2], "start_time": "2026-12-28 12:00:00", "finish_time": "2026-12-28 12:01:00",
             "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
             "negative_file_indicator": "true"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "INVALID")
        self.assertTrue(any("negative_file_indicator" in e.message and "contradicts" in e.message for e in report.errors))

    def test_zero_duration_allowed_but_noted(self) -> None:
        ids = self._file_ids()
        rows = [
            {"file_id": ids[0], "relative_path": "src/ContextA.cs", "group": "1",
             "operation_family": "Read", "source_line": "1", "read_evidence": "e"},
            {"file_id": ids[1], "relative_path": "src/RepoB.cs", "group": "2",
             "explicit_negative_file": "true"},
            {"file_id": ids[2], "relative_path": "src/OtherC.cs", "group": "3",
             "explicit_negative_file": "true"},
        ]
        _rewrite(self.review_csv, rows)
        self._fill_timing([
            {"file_id": ids[0], "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:00:00",
             "paused_minutes": "0", "active_review_minutes": "0", "identified_operations": "1",
             "negative_file_indicator": "false"},
            {"file_id": ids[1], "start_time": "2026-12-28 11:00:00", "finish_time": "2026-12-28 11:00:00",
             "paused_minutes": "0", "active_review_minutes": "0", "identified_operations": "0",
             "negative_file_indicator": "true"},
            {"file_id": ids[2], "start_time": "2026-12-28 12:00:00", "finish_time": "2026-12-28 12:00:00",
             "paused_minutes": "0", "active_review_minutes": "0", "identified_operations": "0",
             "negative_file_indicator": "true"},
        ])
        report = validate_manual_review_package(self.dir, mode=MODE_COMPLETED)
        self.assertEqual(report.status, "VALID", msg=str([e.message for e in report.errors]))


if __name__ == "__main__":
    unittest.main()
