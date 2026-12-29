"""Blinded reviewer package tests: isolation and prediction-leakage prevention."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.reviewer_package import (
    scan_for_leakage, write_reviewer_package)

PATHS = ["src/App/a.cs", "src/App/b.cs", "src/App/c.cs", "src/App/d.cs"]
CELLS = {"src/App/a.cs": "C1", "src/App/b.cs": "C2", "src/App/c.cs": "C3", "src/App/d.cs": "C4"}


def _source_root(root: Path) -> Path:
    app = root / "src" / "App"
    app.mkdir(parents=True)
    for name in ("a.cs", "b.cs", "c.cs", "d.cs"):
        # Source content may naturally mention EF Core terms (it is the review object).
        (app / name).write_text("class X { DbContext Ctx; void M() {} }\n", encoding="utf-8")
    return root


class TestReviewerPackage(unittest.TestCase):
    def test_package_contents_are_blank_and_blinded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _source_root(root / "source")
            reviewer_dir = root / "reviewer"
            mapping_path = root / "analyst" / "mapping.json"
            mapping = write_reviewer_package(
                PATHS, reviewer_dir, analyst_mapping_path=mapping_path,
                source_root=source, cell_of_path=CELLS)

            self.assertEqual([r["reviewer_id"] for r in mapping["mapping"]],
                             ["REV-001", "REV-002", "REV-003", "REV-004"])
            for name in ("review-form.csv", "timing-form.csv",
                         "reviewer-instructions.md", "package-manifest.json"):
                self.assertTrue((reviewer_dir / name).is_file(), name)
            self.assertTrue((reviewer_dir / "files" / "REV-001" / "source.cs").is_file())

            with (reviewer_dir / "review-form.csv").open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 4)
            human_cols = ["class_or_record", "method", "source_line", "context",
                          "mapped_entity", "read_evidence", "explicit_write_evidence",
                          "explicit_negative_file", "reviewer_notes"]
            for row in rows:
                for col in human_cols:
                    self.assertEqual(row[col], "", f"{col} must be blank for {row}")
            headers = list(rows[0].keys())
            for forbidden_col in ("group", "cell", "keyword", "prediction", "predicted"):
                self.assertNotIn(forbidden_col, " ".join(headers))

            with (reviewer_dir / "timing-form.csv").open(newline="", encoding="utf-8") as handle:
                timing = list(csv.DictReader(handle))
            for row in timing:
                self.assertEqual(row["active_review_minutes"], "")
                self.assertEqual(row["start_time"], "")

            manifest = json.loads((reviewer_dir / "package-manifest.json").read_text(encoding="utf-8"))
            self.assertFalse(manifest["contains_predictions"])
            self.assertFalse(manifest["contains_sampling_cells"])
            self.assertEqual(scan_for_leakage(reviewer_dir), [])

    def test_analyst_mapping_separate_and_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mapping_path = root / "analyst-mapping.json"
            mapping = write_reviewer_package(
                PATHS, root / "reviewer", analyst_mapping_path=mapping_path,
                cell_of_path=CELLS)
            on_disk = json.loads(mapping_path.read_text(encoding="utf-8"))
            self.assertEqual(on_disk, mapping)
            self.assertEqual({r["relative_path"]: r["sampling_cell"] for r in mapping["mapping"]}, CELLS)

    def test_mapping_inside_reviewer_dir_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                write_reviewer_package(
                    PATHS, root / "reviewer",
                    analyst_mapping_path=root / "reviewer" / "mapping.json",
                    cell_of_path=CELLS)

    def test_overwrite_refused_and_missing_source_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_reviewer_package(PATHS, root / "reviewer",
                                   analyst_mapping_path=root / "m1.json", cell_of_path=CELLS)
            with self.assertRaises(FileExistsError):
                write_reviewer_package(PATHS, root / "reviewer",
                                       analyst_mapping_path=root / "m2.json", cell_of_path=CELLS)
            with self.assertRaises(FileNotFoundError):
                write_reviewer_package(PATHS, root / "reviewer2",
                                       analyst_mapping_path=root / "m3.json",
                                       source_root=root / "no-such-source", cell_of_path=CELLS)
            with self.assertRaises(FileExistsError):  # existing analyst mapping protected
                write_reviewer_package(PATHS, root / "reviewer3",
                                       analyst_mapping_path=root / "m1.json", cell_of_path=CELLS)

    def test_duplicate_paths_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                write_reviewer_package(PATHS + [PATHS[0]], root / "reviewer",
                                       analyst_mapping_path=root / "m.json")

    def test_leakage_scanner_detects_planted_disclosure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_reviewer_package(PATHS, root / "reviewer",
                                   analyst_mapping_path=root / "m.json", cell_of_path=CELLS)
            (root / "reviewer" / "notes.md").write_text(
                "this file is a keyword hit with prediction-positive status\n", encoding="utf-8")
            hits = scan_for_leakage(root / "reviewer")
            self.assertTrue(hits)
            self.assertTrue(any("keyword hit" in h["token"] for h in hits))


if __name__ == "__main__":
    unittest.main()
