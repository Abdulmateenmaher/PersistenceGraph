"""Unit tests for Stage 5B pilot scientific diagnostics."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_diagnostics import (
    analyze_extraction_dir,
    verify_repository_example,
    write_diagnostic_reports,
)


def _create_extraction_fixture(
    root: Path,
    *,
    entities: list[dict],
    operations: list[dict],
    accesses_e: list[tuple[str, str]],
    accesses_t: list[tuple[str, str]],
    writers_e: list[tuple[str, str]],
    writers_t: list[tuple[str, str]],
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / "entities.jsonl").write_text(
        "\n".join(json.dumps(e) for e in entities) + ("\n" if entities else ""),
        encoding="utf-8",
    )
    (root / "operations.jsonl").write_text(
        "\n".join(json.dumps(o) for o in operations) + ("\n" if operations else ""),
        encoding="utf-8",
    )
    for name, rows in [
        ("accesses-E.csv", accesses_e),
        ("accesses-T.csv", accesses_t),
        ("writers-E.csv", writers_e),
        ("writers-T.csv", writers_t),
    ]:
        lines = ["class_id,entity_id"] + [f"{c},{e}" for c, e in rows]
        (root / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


class TestPilotDiagnostics(unittest.TestCase):
    def test_empty_shared_write_layer_and_single_writers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=[{"entityId": "CtxA|Entity1"}, {"entityId": "CtxA|Entity2"}],
                operations=[
                    {"entityId": "CtxA|Entity1", "category": "Read", "classId": "Reader1"},
                    {"entityId": "CtxA|Entity1", "category": "WriteA", "classId": "Repo1", "file": "MeetingMemberCommentLikeRepository.cs"},
                    {"entityId": "CtxA|Entity1", "category": "WriteA", "classId": "Repo1", "file": "MeetingMemberCommentLikeRepository.cs"},
                ],
                accesses_e=[("Reader1", "CtxA|Entity1"), ("Repo1", "CtxA|Entity1")],
                accesses_t=[("Reader1", "CtxA|Entity1"), ("Repo1", "CtxA|Entity1")],
                writers_e=[("Repo1", "CtxA|Entity1")],
                writers_t=[("Repo1", "CtxA|Entity1")],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["total_mapped_entities"], 2)
            self.assertEqual(summary["entities_no_identified_access"], 1)
            self.assertEqual(summary["entities_single_writer"], 1)
            self.assertEqual(summary["entities_multiple_writers"], 0)
            self.assertEqual(summary["total_write_a_sites"], 2)
            self.assertEqual(summary["total_write_b_sites"], 0)
            self.assertEqual(summary["rule_e_vs_t_writer_diff"], 0)
            self.assertEqual(summary["shared_write_pairs_t"], 0)
            self.assertTrue(summary["q_layer_empty"])

            example = verify_repository_example(ext)
            self.assertTrue(example["found"])
            self.assertEqual(example["operation_site_count"], 2)
            self.assertEqual(example["writer_relationships_e"], 1)
            self.assertTrue(example["deduplicated_to_single_writer"])

    def test_multiple_writers_produce_shared_write_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            _create_extraction_fixture(
                ext,
                entities=[{"entityId": "CtxA|Order"}],
                operations=[
                    {"entityId": "CtxA|Order", "category": "WriteA", "classId": "WriterA"},
                    {"entityId": "CtxA|Order", "category": "WriteA", "classId": "WriterB"},
                ],
                accesses_e=[("WriterA", "CtxA|Order"), ("WriterB", "CtxA|Order")],
                accesses_t=[("WriterA", "CtxA|Order"), ("WriterB", "CtxA|Order")],
                writers_e=[("WriterA", "CtxA|Order"), ("WriterB", "CtxA|Order")],
                writers_t=[("WriterA", "CtxA|Order"), ("WriterB", "CtxA|Order")],
            )
            summary = analyze_extraction_dir(ext)
            self.assertEqual(summary["entities_multiple_writers"], 1)
            self.assertEqual(summary["shared_write_pairs_t"], 1)
            self.assertFalse(summary["q_layer_empty"])

    def test_missing_artifacts_and_malformed_jsonl_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                analyze_extraction_dir(Path(tmp) / "missing")

            ext = Path(tmp) / "bad"
            _create_extraction_fixture(
                ext,
                entities=[],
                operations=[],
                accesses_e=[],
                accesses_t=[],
                writers_e=[],
                writers_t=[],
            )
            (ext / "entities.jsonl").write_text("{not valid json\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                analyze_extraction_dir(ext)

    def test_duplicate_entity_and_writer_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "dup"
            _create_extraction_fixture(
                ext,
                entities=[{"entityId": "Ctx|E"}, {"entityId": "Ctx|E"}],
                operations=[],
                accesses_e=[],
                accesses_t=[],
                writers_e=[],
                writers_t=[],
            )
            with self.assertRaises(ValueError):
                analyze_extraction_dir(ext)

            ext2 = Path(tmp) / "dupw"
            _create_extraction_fixture(
                ext2,
                entities=[{"entityId": "Ctx|E"}],
                operations=[],
                accesses_e=[],
                accesses_t=[],
                writers_e=[("C", "Ctx|E"), ("C", "Ctx|E")],
                writers_t=[],
            )
            with self.assertRaises(ValueError):
                analyze_extraction_dir(ext2)

    def test_write_diagnostic_reports_and_refuse_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ext = Path(tmp) / "extraction"
            out = Path(tmp) / "diagnostics"
            _create_extraction_fixture(
                ext,
                entities=[{"entityId": "Ctx|E"}],
                operations=[{"entityId": "Ctx|E", "category": "Read", "classId": "R"}],
                accesses_e=[("R", "Ctx|E")],
                accesses_t=[("R", "Ctx|E")],
                writers_e=[],
                writers_t=[],
            )
            write_diagnostic_reports(ext, out, run_id="test-run")
            for name in [
                "entity-writer-inventory.csv",
                "entity-access-summary.csv",
                "shared-write-diagnostics.json",
                "pilot-scientific-diagnostics.md",
                "tracked-write-diagnostics.md",
                "repository-example-verification.md",
            ]:
                self.assertTrue((out / name).is_file(), f"Missing {name}")

            with self.assertRaises(FileExistsError):
                write_diagnostic_reports(ext, out, run_id="test-run")


if __name__ == "__main__":
    unittest.main()
