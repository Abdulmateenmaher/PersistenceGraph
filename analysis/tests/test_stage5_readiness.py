"""Unit tests for the Stage 5 readiness checker (Phases J/K)."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_review import PilotFileRecord, write_pilot_review_package
from analysis.persistence_graph.stage5_readiness import (
    STATUS_PASS,
    STATUS_PENDING_RESEARCHER,
    build_readiness,
    summarize,
    write_readiness_reports,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PROTOCOL_DIR = REPO_ROOT / "protocol"
PINNED_COMMIT = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8"


def _build_completed_review(dir_path: Path) -> None:
    write_pilot_review_package(
        [
            PilotFileRecord("src/ContextA.cs", has_context_reference=True),
            PilotFileRecord("src/RepoB.cs", is_repository_or_service=True),
        ],
        dir_path,
        source_commit=PINNED_COMMIT,
    )
    review_fields = ["file_id", "relative_path", "group", "class_or_record", "method", "source_line",
                     "source_span", "context", "mapped_entity", "operation_family", "read_evidence",
                     "explicit_write_evidence", "tracked_modification_evidence",
                     "unsupported_operation_evidence", "unresolved_evidence", "explicit_negative_file",
                     "reviewer_notes", "review_date"]
    with (dir_path / "pilot-selected-files.csv").open(encoding="utf-8", newline="") as handle:
        selected = list(csv.DictReader(handle))
    id_by_path = {row["relative_path"]: row["file_id"] for row in selected}
    id_a = id_by_path["src/ContextA.cs"]
    id_b = id_by_path["src/RepoB.cs"]
    review_rows = [
        {"file_id": id_a, "relative_path": "src/ContextA.cs", "group": "1",
         "operation_family": "Read", "source_line": "10", "read_evidence": "FirstOrDefault"},
        {"file_id": id_b, "relative_path": "src/RepoB.cs", "group": "2",
         "operation_family": "", "source_line": "", "explicit_negative_file": "true"},
    ]
    with (dir_path / "pilot-review-form.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=review_fields)
        writer.writeheader()
        writer.writerows(review_rows)
    timing_rows = [
        {"file_id": id_a, "relative_path": "src/ContextA.cs", "group": "1",
         "start_time": "2026-12-28 10:00:00", "finish_time": "2026-12-28 10:10:00",
         "paused_minutes": "0", "active_review_minutes": "10", "identified_operations": "1",
         "negative_file_indicator": "false"},
        {"file_id": id_b, "relative_path": "src/RepoB.cs", "group": "2",
         "start_time": "2026-12-28 11:00:00", "finish_time": "2026-12-28 11:01:00",
         "paused_minutes": "0", "active_review_minutes": "1", "identified_operations": "0",
         "negative_file_indicator": "true"},
    ]
    with (dir_path / "pilot-timing-form.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(timing_rows[0].keys()))
        writer.writeheader()
        writer.writerows(timing_rows)


def _build_full_run(run_dir: Path) -> None:
    (run_dir / "acquisition").mkdir(parents=True)
    (run_dir / "acquisition" / "acquisition-metadata.json").write_text(
        '{"status":"VERIFIED","verified_commit":"%s"}' % PINNED_COMMIT, encoding="utf-8")
    (run_dir / "extraction").mkdir(parents=True)
    (run_dir / "extraction" / "manifest.json").write_text(
        '{"compileErrors":0,"Notes":"","productionClasses":1}', encoding="utf-8")
    (run_dir / "graphs").mkdir(parents=True)
    (run_dir / "graphs" / "graph-summary.json").write_text(
        '{"invariants":{"passed":true}}', encoding="utf-8")
    (run_dir / "partitions").mkdir(parents=True)
    (run_dir / "partitions" / "partition-manifest.json").write_text('{"run_count":10}', encoding="utf-8")
    (run_dir / "partitions" / "memberships.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (run_dir / "reproducibility").mkdir(parents=True)
    (run_dir / "reproducibility" / "memberships.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (run_dir / "diagnostics-stage5b").mkdir(parents=True)
    (run_dir / "diagnostics-stage5b" / "pilot-diagnostics-summary.json").write_text("{}", encoding="utf-8")
    (run_dir / "inventory").mkdir(parents=True)
    # pilot-inventory.json is a JSON *list* of eligible-file records (the real
    # production format); the eligible count is its length.
    (run_dir / "inventory" / "pilot-inventory.json").write_text(
        json.dumps([
            {"relative_path": "src/ContextA.cs", "has_context_reference": True,
             "is_repository_or_service": False},
            {"relative_path": "src/RepoB.cs", "has_context_reference": False,
             "is_repository_or_service": True},
            {"relative_path": "src/ServiceC.cs", "has_context_reference": True,
             "is_repository_or_service": True},
        ], indent=2) + "\n", encoding="utf-8")


class TestReadiness(unittest.TestCase):
    def test_missing_local_artifacts_are_pending_not_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = build_readiness("20261228_122615", run_dir=None, manual_review_dir=None,
                                     protocol_dir=PROTOCOL_DIR)
            self.assertEqual(summarize(report)["engineering_readiness"], "INCOMPLETE")
            counts = report.counts
            # Artifact-dependent checks are pending, never success.
            self.assertGreater(counts.get("PENDING_LOCAL_EXECUTION", 0), 0)
            # Protocol validation still passes.
            item20 = next(i for i in report.items if i.check_id == "20")
            self.assertEqual(item20.status, STATUS_PASS)
            # Researcher approval is pending.
            item21 = next(i for i in report.items if i.check_id == "21")
            self.assertEqual(item21.status, STATUS_PENDING_RESEARCHER)

    def test_decisions_require_explicit_approval_matching_run_and_fingerprint(self):
        from analysis.persistence_graph.protocol import compute_protocol_fingerprint
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "stage5-output" / "researcher-decisions.json"
            target.parent.mkdir()
            record = dict(run_id="sample", authority="synthetic", recorded_at="2026-12-29",
                          approved_decisions=["D1", "D4", "D7"], D1="Static coupling",
                          D2="Not approved", D4="Defer observed k", D7="Exact only", line_tolerance=0,
                          protocol_fingerprint=compute_protocol_fingerprint(PROTOCOL_DIR))

            def check(run_id):
                target.write_text(json.dumps(record), encoding="utf-8")
                report = build_readiness(run_id, run_dir=root, protocol_dir=PROTOCOL_DIR)
                return {i.check_id: i for i in report.items}

            current = check("sample")
            for n in ("16", "19"):
                self.assertEqual(current[n].status, STATUS_PASS)
            for n in ("15", "17", "18", "21", "22"):
                self.assertEqual(current[n].status, STATUS_PENDING_RESEARCHER)
            self.assertIn("zero line tolerance", current["15"].remaining_action)
            self.assertEqual(check("different")["16"].status, STATUS_PENDING_RESEARCHER)
            record["protocol_fingerprint"] = "wrong"
            self.assertEqual(check("sample")["16"].status, STATUS_PENDING_RESEARCHER)

    def test_deferred_human_work_stays_blocking_and_scoped_to_run(self):
        from analysis.persistence_graph.protocol import compute_protocol_fingerprint
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _build_full_run(root)
            review = root / "manual-review"
            write_pilot_review_package([PilotFileRecord("src/Example.cs")], review, source_commit=PINNED_COMMIT)
            path = root / "stage5-output" / "researcher-decisions.json"
            path.parent.mkdir()
            path.write_text(json.dumps(dict(
                run_id="demo", authority="synthetic", recorded_at="2026-12-29", approved_decisions=[],
                human_validation="DEFERRED", protocol_fingerprint=compute_protocol_fingerprint(PROTOCOL_DIR)
            )), encoding="utf-8")
            def check(key):
                return build_readiness(key, run_dir=root, manual_review_dir=review, protocol_dir=PROTOCOL_DIR)

            report = check("demo")
            summary = summarize(report)
            self.assertEqual(summary["human_validation_readiness"], "DEFERRED")
            self.assertEqual(summary["overall_stage5_status"], "PENDING_WITH_BLOCKERS")
            self.assertEqual({i.check_id for i in report.blocking_items() if i.status == "DEFERRED"},
                             {"11", "12", "13", "14", "15"})
            self.assertEqual(summarize(check("other"))["human_validation_readiness"], "PENDING")
            self.assertEqual(report.counts["DEFERRED"], 5)
            for item in report.items:
                if item.check_id in ("16", "17", "18", "19", "21", "22"):
                    self.assertEqual(item.status, STATUS_PENDING_RESEARCHER)

    def test_full_run_engineering_passes_but_overall_not_complete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_dir = root / "run"
            _build_full_run(run_dir)
            review = root / "manual-review"
            _build_completed_review(review)
            disclosure = review / "pilot-review-disclosure.md"
            disclosure.write_text("# Disclosure\n\nRepeat human review.", encoding="utf-8")

            report = build_readiness(
                "20261228_122615",
                run_dir=run_dir,
                manual_review_dir=review,
                protocol_dir=PROTOCOL_DIR,
                disclosure_path=disclosure,
            )
            # Engineering and human-validation checks pass.
            for check_id in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14"):
                item = next(i for i in report.items if i.check_id == check_id)
                self.assertEqual(item.status, STATUS_PASS, msg=f"check {check_id}: {item.status} {item.evidence}")
            # Researcher decisions remain pending.
            for check_id in ("16", "17", "18", "19", "21", "22"):
                item = next(i for i in report.items if i.check_id == check_id)
                self.assertEqual(item.status, STATUS_PENDING_RESEARCHER, msg=f"check {check_id}")

            summary = summarize(report)
            self.assertEqual(summary["engineering_readiness"], "COMPLETE")
            self.assertEqual(summary["human_validation_readiness"], "COMPLETE")
            self.assertEqual(summary["protocol_readiness"], "PENDING")
            self.assertEqual(summary["overall_stage5_status"], "PENDING_WITH_BLOCKERS")

    def test_production_artifact_shapes_and_failed_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run"
            _build_full_run(run)
            (run / "extraction/manifest.json").write_text('{"Counts":{"compileErrors":0,"productionClasses":875}}')
            checks = [{"passed": True} for _ in range(10)]
            graph = run / "graphs/graph-summary.json"
            graph.write_text(json.dumps({"invariants": checks}))
            (run / "partitions/partition-manifest.json").write_text('{"selectedConfigurations":["G0"],"seeds":[1]}')
            ledger = run / "partitions/run-ledger.csv"
            ledger.write_text("ConfigId,Seed,Status\nG0,1,success\n")
            diag = run / "diagnostics-stage5b/diagnostic-manifest.json"
            import hashlib
            digest = hashlib.sha256((run / "extraction/manifest.json").read_bytes()).hexdigest()
            diag.write_text(json.dumps({"run_id": "run", "source_artifacts": {"manifest.json": digest}}))
            def statuses():
                report = build_readiness("run", run_dir=run, protocol_dir=PROTOCOL_DIR)
                return {i.check_id: i.status for i in report.items}
            good = statuses()
            for key in ("4", "5", "6", "8"):
                self.assertEqual(good[key], STATUS_PASS)
            checks[-1]["passed"] = False
            graph.write_text(json.dumps({"invariants": checks}))
            ledger.write_text("ConfigId,Seed,Status\nG0,1,failure\n")
            (run / "extraction/manifest.json").write_text('{"Counts":{"compileErrors":1}}')
            bad = statuses()
            for key in ("4", "5", "6", "8"):
                self.assertEqual(bad[key], "FAIL")

    def test_inventory_as_list_is_handled_without_attribute_error(self) -> None:
        # Regression: pilot-inventory.json is a JSON *list* of records (the real
        # production format), not a dict. The readiness checker must not call
        # .get() on it (AttributeError) and must report the eligible count as
        # the list length.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_dir = root / "run"
            _build_full_run(run_dir)
            report = build_readiness(
                "20261228_122615",
                run_dir=run_dir,
                manual_review_dir=None,
                protocol_dir=PROTOCOL_DIR,
            )
            item9 = next(i for i in report.items if i.check_id == "9")
            self.assertEqual(item9.status, STATUS_PASS)
            self.assertIn("3 eligible files", item9.evidence)

    def test_incomplete_human_review_blocks_human_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_dir = root / "run"
            _build_full_run(run_dir)
            review = root / "manual-review"
            write_pilot_review_package(
                [PilotFileRecord("src/ContextA.cs", has_context_reference=True)],
                review,
                source_commit=PINNED_COMMIT,
            )  # blank, not completed
            report = build_readiness("20261228_122615", run_dir=run_dir, manual_review_dir=review,
                                     protocol_dir=PROTOCOL_DIR)
            self.assertEqual(next(i.status for i in report.items if i.check_id == "11"), STATUS_PENDING_RESEARCHER)
            item12 = next(i for i in report.items if i.check_id == "12")
            self.assertEqual(item12.status, STATUS_PENDING_RESEARCHER)
            summary = summarize(report)
            self.assertEqual(summary["human_validation_readiness"], "PENDING")
            self.assertEqual(summary["overall_stage5_status"], "PENDING_WITH_BLOCKERS")

    def test_write_readiness_reports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = build_readiness("20261228_122615", run_dir=None, manual_review_dir=None,
                                     protocol_dir=PROTOCOL_DIR)
            out_json = Path(tmp) / "stage5-readiness.json"
            out_md = Path(tmp) / "stage5-readiness.md"
            result = write_readiness_reports(report, out_json, out_md)
            self.assertTrue(out_json.is_file())
            self.assertTrue(out_md.is_file())
            self.assertIn("overall_stage5_status", result["summary"])
            md = out_md.read_text(encoding="utf-8")
            self.assertIn("Stage 5 Readiness Report", md)


if __name__ == "__main__":
    unittest.main()
