"""Unit tests for Table C9 pilot manual review sampling and blank form generation."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_review import (
    PilotFileRecord,
    classify_and_select,
    write_pilot_review_package,
)


class TestPilotReviewSampling(unittest.TestCase):
    def test_group_precedence_and_no_duplicates(self) -> None:
        records = [
            PilotFileRecord("src/A_Both.cs", has_context_reference=True, is_repository_or_service=True),
            PilotFileRecord("src/B_Repo.cs", has_context_reference=False, is_repository_or_service=True),
            PilotFileRecord("src/C_Other.cs", has_context_reference=False, is_repository_or_service=False),
        ]
        inventory, selected = classify_and_select(records, per_group_limit=4)
        by_path = {r["relative_path"]: r for r in inventory}
        self.assertEqual(by_path["src/A_Both.cs"]["group"], 1)
        self.assertEqual(by_path["src/B_Repo.cs"]["group"], 2)
        self.assertEqual(by_path["src/C_Other.cs"]["group"], 3)
        self.assertEqual(len(selected), 3)
        self.assertEqual(len({r["relative_path"] for r in selected}), 3)

    def test_ordinal_sorting_and_per_group_limit(self) -> None:
        records = [
            PilotFileRecord(f"src/file_{i}.cs", has_context_reference=True)
            for i in [5, 1, 4, 2, 3, 0]
        ]
        inventory, selected = classify_and_select(records, per_group_limit=4)
        self.assertEqual(len(inventory), 6)
        self.assertEqual(len(selected), 4)
        self.assertEqual(
            [r["relative_path"] for r in selected],
            ["src/file_0.cs", "src/file_1.cs", "src/file_2.cs", "src/file_3.cs"],
        )

    def test_fewer_than_four_and_empty_groups(self) -> None:
        records = [PilotFileRecord("src/only_other.cs")]
        inventory, selected = classify_and_select(records, per_group_limit=4)
        self.assertEqual(len(inventory), 1)
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["group"], 3)

    def test_duplicate_paths_rejected(self) -> None:
        records = [
            PilotFileRecord("src\\dup.cs"),
            PilotFileRecord("src/dup.cs"),
        ]
        with self.assertRaises(ValueError):
            classify_and_select(records)

    def test_group_precedence_caps_at_four_per_group_and_twelve_total(self) -> None:
        # Six context-referencing, six repository, six remaining -> 4 each, 12 total.
        records = []
        for i in range(6):
            records.append(PilotFileRecord(f"src/ctx_{i}.cs", has_context_reference=True))
            records.append(PilotFileRecord(f"src/repo_{i}.cs", is_repository_or_service=True))
            records.append(PilotFileRecord(f"src/other_{i}.cs"))
        inventory, selected = classify_and_select(records, per_group_limit=4)
        by_group: dict[int, list[str]] = {1: [], 2: [], 3: []}
        for row in selected:
            by_group[row["group"]].append(row["relative_path"])
        for grp in (1, 2, 3):
            self.assertEqual(len(by_group[grp]), 4)
            self.assertEqual(len(by_group[grp]), len(set(by_group[grp])))
        self.assertEqual(len(selected), 12)
        # No file appears twice across the whole selection.
        self.assertEqual(len({r["relative_path"] for r in selected}), 12)
        # Context-referencing takes precedence over repository classification.
        both = PilotFileRecord("src/both.cs", has_context_reference=True, is_repository_or_service=True)
        inventory, selected = classify_and_select([both])
        self.assertEqual(selected[0]["group"], 1)

    def test_empty_relative_path_rejected(self) -> None:
        with self.assertRaises(ValueError):
            classify_and_select([PilotFileRecord("")])

    def test_historical_distribution_selects_nine_files(self) -> None:
        """Reproduce the pilot-of-record distribution: 32/1/793 eligible -> 4/1/4 = 9 selected."""
        records: list[PilotFileRecord] = []
        for i in range(32):
            records.append(PilotFileRecord(f"src/ctx/file_{i:03d}.cs", has_context_reference=True))
        for i in range(1):
            records.append(PilotFileRecord(f"src/repo/file_{i:03d}.cs", is_repository_or_service=True))
        for i in range(793):
            records.append(PilotFileRecord(f"src/other/file_{i:04d}.cs"))
        inventory, selected = classify_and_select(records, per_group_limit=4)
        self.assertEqual(len(inventory), 826)
        self.assertEqual(len(selected), 9)
        by_group: dict[int, int] = {1: 0, 2: 0, 3: 0}
        for row in selected:
            by_group[row["group"]] += 1
        self.assertEqual(by_group, {1: 4, 2: 1, 3: 4})
        # Reproducible ordering and no replacement sampling.
        first = [r["relative_path"] for r in selected]
        inventory2, selected2 = classify_and_select(records, per_group_limit=4)
        self.assertEqual(first, [r["relative_path"] for r in selected2])
        self.assertEqual(len({r["relative_path"] for r in selected}), 9)

    def test_blank_forms_generated_and_overwrite_refused(self) -> None:
        records = [
            PilotFileRecord("src/Ctx.cs", has_context_reference=True),
            PilotFileRecord("src/Repo.cs", is_repository_or_service=True),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "review"
            manifest = write_pilot_review_package(records, out_dir, source_commit="abc123")
            self.assertEqual(manifest["human_review_status"], "PENDING_MANUAL_REVIEW")
            self.assertFalse(manifest["forms_prefilled"])

            with (out_dir / "pilot-review-form.csv").open(encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            for row in rows:
                self.assertEqual(row["explicit_negative_file"], "")
                self.assertEqual(row["reviewer_notes"], "")
                self.assertEqual(row["review_date"], "")

            with (out_dir / "pilot-timing-form.csv").open(encoding="utf-8", newline="") as f:
                trows = list(csv.DictReader(f))
            self.assertEqual(len(trows), 2)
            for row in trows:
                self.assertEqual(row["active_review_minutes"], "")

            self.assertTrue((out_dir / "pilot-annotation-guide.md").is_file())
            self.assertTrue((out_dir / "pilot-review-instructions.md").is_file())
            saved = json.loads((out_dir / "pilot-sampling-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["source_commit"], "abc123")

            with self.assertRaises(FileExistsError):
                write_pilot_review_package(records, out_dir)

    def test_annotation_guide_attach_correction(self) -> None:
        """Generated annotation guide must carry the Table C6 Attach rule."""
        records = [PilotFileRecord("src/Ctx.cs", has_context_reference=True)]
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "review"
            write_pilot_review_package(records, out_dir)
            guide = (out_dir / "pilot-annotation-guide.md").read_text(encoding="utf-8")
            self.assertIn("Attach", guide)
            self.assertIn("no write", guide.lower())
            self.assertIn("Category A requires qualifying explicit write evidence".lower(), guide.lower())
            self.assertIn("feasible later save", guide.lower())
            # Attach must never be listed among explicit-write signatures.
            self.assertNotIn("`Attach`, `AttachRange`", guide)
            self.assertNotIn("`AttachRange`,", guide)


if __name__ == "__main__":
    unittest.main()
