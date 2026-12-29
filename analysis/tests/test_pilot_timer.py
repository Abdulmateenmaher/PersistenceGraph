"""Unit tests for the Table C9 pilot manual-review timer state machine."""

from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_timer import (
    STATUS_FINISHED,
    STATUS_IDLE,
    STATUS_PAUSED,
    STATUS_RUNNING,
    TimerError,
    finish_timer,
    get_status,
    load_state,
    pause_timer,
    resume_timer,
    reset_timer,
    start_timer,
    update_timing_row,
)


class TestTimerStateMachine(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.state = Path(self._tmp.name) / "timer.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_start_pause_resume_finish_pause_subtraction(self) -> None:
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        pause_timer(self.state, now="2026-12-28 10:05:00")
        resume_timer(self.state, now="2026-12-28 10:07:00")
        timing = finish_timer(self.state, now="2026-12-28 10:14:00")
        # 14 min total, 2 min paused -> 12 min active.
        self.assertEqual(timing["paused_minutes"], 2.0)
        self.assertEqual(timing["active_review_minutes"], 12.0)
        self.assertEqual(timing["start_time"], "2026-12-28 10:00:00")
        self.assertEqual(timing["finish_time"], "2026-12-28 10:14:00")

    def test_pause_then_finish_subtracts_in_progress_pause(self) -> None:
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        pause_timer(self.state, now="2026-12-28 10:04:00")
        # Finish directly from paused: the in-progress pause (10:04 -> 10:10 = 6 min)
        # must be subtracted exactly once.
        timing = finish_timer(self.state, now="2026-12-28 10:10:00")
        self.assertEqual(timing["paused_minutes"], 6.0)
        self.assertEqual(timing["active_review_minutes"], 4.0)

    def test_double_start_refused(self) -> None:
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        with self.assertRaises(TimerError):
            start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                        now="2026-12-28 10:01:00")

    def test_finish_before_start_refused(self) -> None:
        with self.assertRaises(TimerError):
            finish_timer(self.state, now="2026-12-28 10:00:00")

    def test_invalid_resume_when_not_paused(self) -> None:
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        with self.assertRaises(TimerError):
            resume_timer(self.state, now="2026-12-28 10:01:00")

    def test_invalid_pause_when_not_running(self) -> None:
        with self.assertRaises(TimerError):
            pause_timer(self.state, now="2026-12-28 10:00:00")

    def test_state_persists_across_invocations(self) -> None:
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        # Simulate a new process: reload from disk.
        state = load_state(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1")
        self.assertEqual(state["status"], STATUS_RUNNING)
        pause_timer(self.state, now="2026-12-28 10:02:00")
        state = load_state(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1")
        self.assertEqual(state["status"], STATUS_PAUSED)

    def test_finished_timing_not_silently_replaced(self) -> None:
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        finish_timer(self.state, now="2026-12-28 10:05:00")
        with self.assertRaises(TimerError):
            start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                        now="2026-12-28 10:10:00")

    def test_finished_state_for_different_file_archives_and_starts(self) -> None:
        """Guided multi-file flow: after finishing file F, starting file G must
        succeed (archiving F's finished state) instead of refusing."""
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        finish_timer(self.state, now="2026-12-28 10:05:00")
        state = start_timer(self.state, run_id="R", file_id="G", relative_path="src/B.cs", group="2",
                            now="2026-12-28 10:06:00")
        self.assertEqual(state["status"], STATUS_RUNNING)
        self.assertEqual(state["file_id"], "G")
        self.assertEqual(state["relative_path"], "src/B.cs")
        self.assertEqual(state["start_time"], "2026-12-28 10:06:00")
        self.assertEqual(state["accumulated_paused_minutes"], 0.0)
        archived = list(self.state.parent.glob(self.state.name + ".bak-*"))
        self.assertEqual(len(archived), 1, "the previous file's finished state must be archived")
        self.assertEqual(json.loads(archived[0].read_text(encoding="utf-8"))["file_id"], "F")

    def test_running_state_for_different_file_refused(self) -> None:
        """An active timer for one file must be resolved (finish/reset) before
        another file starts - never silently abandoned."""
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        with self.assertRaisesRegex(TimerError, "different file"):
            start_timer(self.state, run_id="R", file_id="G", relative_path="src/B.cs", group="2",
                        now="2026-12-28 10:01:00")
        state = load_state(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1")
        self.assertEqual(state["status"], STATUS_RUNNING)
        self.assertEqual(state["file_id"], "F")


    def test_reset_archives_and_returns_to_idle(self) -> None:
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        result = reset_timer(self.state, now="2026-12-28 10:01:00")
        self.assertTrue(result["reset"])
        self.assertIsNotNone(result["archived_to"])
        status = get_status(self.state)
        self.assertEqual(status["status"], STATUS_IDLE)
        # A fresh start is now possible.
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:02:00")
        self.assertEqual(get_status(self.state)["status"], STATUS_RUNNING)

    def test_no_double_pause_subtraction(self) -> None:
        # Pause, resume, pause, resume, finish: each pause interval counted once.
        start_timer(self.state, run_id="R", file_id="F", relative_path="src/A.cs", group="1",
                    now="2026-12-28 10:00:00")
        pause_timer(self.state, now="2026-12-28 10:02:00")
        resume_timer(self.state, now="2026-12-28 10:04:00")
        pause_timer(self.state, now="2026-12-28 10:06:00")
        resume_timer(self.state, now="2026-12-28 10:08:00")
        timing = finish_timer(self.state, now="2026-12-28 10:20:00")
        # Two 2-minute pauses = 4 paused; 20 total -> 16 active.
        self.assertEqual(timing["paused_minutes"], 4.0)
        self.assertEqual(timing["active_review_minutes"], 16.0)


class TestUpdateTimingRow(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.timing = Path(self._tmp.name) / "pilot-timing-form.csv"
        self.timing.write_text(
            "file_id,relative_path,group,start_time,finish_time,paused_minutes,"
            "active_review_minutes,identified_operations,negative_file_indicator,reviewer_notes\n"
            "PILOT-1,src/A.cs,1,,,,,,,,\n"
            "PILOT-2,src/B.cs,2,,,,,,,,\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_updates_only_matching_row_and_preserves_others(self) -> None:
        update_timing_row(self.timing, "PILOT-1", {"start_time": "2026-12-28 10:00:00",
                                                  "finish_time": "2026-12-28 10:05:00",
                                                  "paused_minutes": "0", "active_review_minutes": "5"})
        with self.timing.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["active_review_minutes"], "5")
        self.assertEqual(rows[1]["active_review_minutes"], "")  # untouched
        self.assertEqual(rows[1]["file_id"], "PILOT-2")

    def test_finished_timing_not_replaced_without_force(self) -> None:
        update_timing_row(self.timing, "PILOT-1", {"finish_time": "2026-12-28 10:05:00",
                                                  "active_review_minutes": "5"})
        with self.assertRaises(TimerError):
            update_timing_row(self.timing, "PILOT-1", {"finish_time": "2026-12-28 11:00:00",
                                                      "active_review_minutes": "60"})

    def test_force_allows_replacement(self) -> None:
        update_timing_row(self.timing, "PILOT-1", {"finish_time": "2026-12-28 10:05:00",
                                                  "active_review_minutes": "5"})
        update_timing_row(self.timing, "PILOT-1", {"finish_time": "2026-12-28 11:00:00",
                                                  "active_review_minutes": "60"}, force=True)
        with self.timing.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["active_review_minutes"], "60")

    def test_header_and_encoding_preserved(self) -> None:
        original = self.timing.read_text(encoding="utf-8")
        update_timing_row(self.timing, "PILOT-2", {"active_review_minutes": "3"})
        header_line = self.timing.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(header_line, original.splitlines()[0])


if __name__ == "__main__":
    unittest.main()
