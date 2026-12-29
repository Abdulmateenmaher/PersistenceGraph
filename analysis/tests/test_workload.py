"""Unit tests for the Table C9 pilot workload calculator."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.workload import (
    calculate_workload,
    load_timing_csv,
)


class TestWorkloadCalculator(unittest.TestCase):
    def test_standard_cap_calculation(self) -> None:
        # Median of [10, 20, 30] = 20; B = 900; k = 4 => floor(900 / 80) = 11
        res = calculate_workload([10, 20, 30], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.status, "COMPUTED")
        self.assertEqual(res.median_minutes, 20.0)
        self.assertEqual(res.raw_cap, 11)
        self.assertEqual(res.cap_per_cell, 11)
        self.assertEqual(res.max_planned_sample, 44)
        self.assertFalse(res.requires_workload_review)

    def test_cap_clamped_to_15(self) -> None:
        res = calculate_workload([5, 5], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.cap_per_cell, 15)
        self.assertEqual(res.max_planned_sample, 60)

    def test_zero_durations_ignored_for_median(self) -> None:
        res = calculate_workload([0, 10, 0, 30], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.median_minutes, 20.0)
        self.assertEqual(res.ignored_zero_durations, 2)
        self.assertEqual(res.completed_nonzero_durations, 2)

    def test_missing_durations_pending(self) -> None:
        res = calculate_workload([None, None], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.status, "PENDING_TIMING_DATA")
        self.assertIsNone(res.median_minutes)
        self.assertIsNone(res.cap_per_cell)

    def test_pending_cell_count(self) -> None:
        res = calculate_workload([12, 18], budget_minutes=900, nonempty_cells=None)
        self.assertEqual(res.status, "PENDING_CELL_COUNT")
        self.assertEqual(res.median_minutes, 15.0)
        self.assertIsNone(res.cap_per_cell)

    def test_zero_nonempty_cells(self) -> None:
        res = calculate_workload([10, 20], budget_minutes=900, nonempty_cells=0)
        self.assertEqual(res.status, "NO_NONEMPTY_CELLS")
        self.assertEqual(res.cap_per_cell, 0)
        self.assertTrue(res.requires_workload_review)

    def test_insufficient_budget_flags_review(self) -> None:
        res = calculate_workload([300], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.status, "REQUIRES_WORKLOAD_REVIEW")
        self.assertEqual(res.cap_per_cell, 0)
        self.assertTrue(res.requires_workload_review)

    def test_negative_duration_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_workload([10, -5], budget_minutes=900, nonempty_cells=4)

    def test_load_timing_csv_and_duplicate_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "timing.csv"
            csv_path.write_text(
                "file_id,active_review_minutes\n"
                "PILOT-1,12.5\n"
                "PILOT-2,\n",
                encoding="utf-8",
            )
            self.assertEqual(load_timing_csv(csv_path), [12.5, None])

            dup_path = Path(tmp) / "dup.csv"
            dup_path.write_text(
                "file_id,active_review_minutes\n"
                "PILOT-1,10\n"
                "PILOT-1,20\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_timing_csv(dup_path)

    def test_incomplete_reviews_keep_missing_pending(self) -> None:
        # One completed and one missing -> median from the single nonzero value.
        res = calculate_workload([15, None, None], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.status, "PENDING_TIMING_DATA")
        self.assertIsNone(res.cap_per_cell)
        self.assertEqual(res.median_minutes, 15.0)
        self.assertEqual(res.missing_durations, 2)

    def test_k_not_equal_to_four(self) -> None:
        # m = 10, B = 900, k = 7 -> floor(900 / 70) = 12; total capped at 60.
        res = calculate_workload([10], budget_minutes=900, nonempty_cells=7)
        self.assertEqual(res.cap_per_cell, 12)
        self.assertEqual(res.max_planned_sample, 60)

    def test_cap_boundary_exactly_one(self) -> None:
        # m = 200, B = 900, k = 4 -> floor(900 / 800) = 1 (not below one)
        res = calculate_workload([200], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.cap_per_cell, 1)
        self.assertFalse(res.requires_workload_review)

    def test_cap_below_one_flags_review(self) -> None:
        # m = 250, B = 900, k = 4 -> floor(900 / 1000) = 0
        res = calculate_workload([250], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.cap_per_cell, 0)
        self.assertTrue(res.requires_workload_review)
        self.assertEqual(res.status, "REQUIRES_WORKLOAD_REVIEW")

    def test_negative_budget_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_workload([10], budget_minutes=-1, nonempty_cells=4)

    def test_negative_cells_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_workload([10], budget_minutes=900, nonempty_cells=-2)

    def test_non_finite_duration_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_workload([float("inf")], budget_minutes=900, nonempty_cells=4)
        with self.assertRaises(ValueError):
            calculate_workload([float("nan")], budget_minutes=900, nonempty_cells=4)

    def test_paused_time_not_used_for_median(self) -> None:
        # The calculator must use active_review_minutes only; paused minutes are ignored.
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "timing.csv"
            csv_path.write_text(
                "file_id,paused_minutes,active_review_minutes\n"
                "PILOT-1,5,10\n"
                "PILOT-2,3,20\n",
                encoding="utf-8",
            )
            durations = load_timing_csv(csv_path)
            self.assertEqual(durations, [10.0, 20.0])
            res = calculate_workload(durations, budget_minutes=900, nonempty_cells=4)
            self.assertEqual(res.median_minutes, 15.0)

    def test_single_zero_duration_is_pending(self) -> None:
        res = calculate_workload([0], budget_minutes=900, nonempty_cells=4)
        self.assertEqual(res.status, "PENDING_TIMING_DATA")
        self.assertEqual(res.ignored_zero_durations, 1)


if __name__ == "__main__":
    unittest.main()
