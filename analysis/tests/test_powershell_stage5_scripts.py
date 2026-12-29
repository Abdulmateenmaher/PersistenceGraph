"""Regression tests for the Stage 5 Windows PowerShell compatibility corrections.

Covers two reported defects in ``scripts/Complete-Stage5.ps1``:

* **Defect 1 (Preflight failure):** the script was UTF-8 *without BOM* and
  contained em dashes (U+2014). Windows PowerShell 5.1 reads no-BOM files as
  ANSI (cp1252); the em dash's trailing byte ``0x94`` decodes to a right double
  quotation mark (``”``), which PowerShell treats as a string terminator. This
  broke the string literal on the Preflight banner line and cascaded into a
  ``CommandNotFoundException`` for the word ``expected``. The fix is to keep
  all PowerShell executable scripts pure ASCII.

* **Defect 2 (missing readiness report):** the Readiness mode invoked the
  Python readiness CLI, printed a success message and exited 0 without verifying
  that ``stage5-readiness.json`` and ``stage5-readiness.md`` were actually
  written. The fix adds an explicit ``Verify-ReadinessOutput`` check (used by
  both Readiness and Guided modes) and turns the final fall-through into a
  hard failure so a skipped mode can never report false success.

Real PowerShell execution is not available in the analysis sandbox (no ``pwsh``
or ``dotnet``, and the PowerShell release download redirects to a host outside
the sandbox network allow-list). These tests therefore enforce the root-cause
properties at the byte/parse level and run the underlying Python CLI with
synthetic fixtures. See ``docs/windows-powershell-guide.md`` for the exact
Windows verification commands to run under PowerShell 5.1 and 7.
"""

from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from analysis.persistence_graph.pilot_review import (
    PilotFileRecord,
    write_pilot_review_package,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
COMPLETE_SCRIPT = SCRIPTS_DIR / "Complete-Stage5.ps1"
PROTOCOL_DIR = REPO_ROOT / "protocol"

# Bytes that, when a UTF-8-no-BOM file is misread as cp1252 by Windows
# PowerShell 5.1, decode to characters PowerShell treats as string/expression
# delimiters. Any of these inside an executable script is a parse hazard.
CP1252_DELIMITER_BYTES = {
    0x93,  # “ left double quotation mark
    0x94,  # ” right double quotation mark
    0x91,  # ‘ left single quotation mark
    0x92,  # ’ right single quotation mark
}


def _all_ps1_scripts() -> list[Path]:
    return sorted(SCRIPTS_DIR.glob("*.ps1"))


class TestPowerShellAsciiCompatibility(unittest.TestCase):
    """Defect 1 regression: executable scripts must be pure ASCII."""

    def test_all_ps1_scripts_are_pure_ascii(self) -> None:
        for script in _all_ps1_scripts():
            data = script.read_bytes()
            non_ascii = [b for b in data if b > 0x7F]
            self.assertEqual(
                non_ascii, [],
                f"{script.name} contains non-ASCII bytes that break Windows "
                f"PowerShell 5.1 (cp1252) parsing: {non_ascii}",
            )

    def test_complete_script_has_no_cp1252_delimiter_bytes(self) -> None:
        # Even if the file were ever re-saved with non-ASCII, none of the
        # bytes that decode to quote/apostrophe delimiters may appear.
        data = COMPLETE_SCRIPT.read_bytes()
        hazards = [b for b in data if b in CP1252_DELIMITER_BYTES]
        self.assertEqual(hazards, [], f"delimiter-hazard bytes in script: {hazards}")

    def test_complete_script_has_no_em_or_en_dash(self) -> None:
        text = COMPLETE_SCRIPT.read_text(encoding="ascii")
        self.assertNotIn("\u2014", text, "em dash must not appear in the script")
        self.assertNotIn("\u2013", text, "en dash must not appear in the script")
        self.assertNotIn("\u201c", text)
        self.assertNotIn("\u201d", text)
        self.assertNotIn("\u2018", text)
        self.assertNotIn("\u2019", text)

    def test_complete_script_is_utf8_without_bom(self) -> None:
        # A BOM is not required once the file is pure ASCII, but the file must
        # not start with a BOM that could confuse older tooling.
        data = COMPLETE_SCRIPT.read_bytes()
        self.assertFalse(data.startswith(b"\xef\xbb\xbf"), "no UTF-8 BOM expected")


class TestReadinessOutputVerification(unittest.TestCase):
    """Defect 2 regression: readiness success must be gated on file existence."""

    def test_readiness_mode_verifies_both_output_files(self) -> None:
        text = COMPLETE_SCRIPT.read_text(encoding="ascii")
        # The Readiness mode block must call the verification helper before
        # reporting success.
        readiness_block = text.split('if ($Mode -eq "Readiness")', 1)[1]
        readiness_block = readiness_block.split('if ($Mode -eq "Guided")', 1)[0]
        self.assertIn("Verify-ReadinessOutput $OutputDir", readiness_block)
        self.assertIn("stage5-readiness.json", readiness_block)
        self.assertIn("stage5-readiness.md", readiness_block)
        # The success message must come after verification.
        verify_pos = readiness_block.index("Verify-ReadinessOutput $OutputDir")
        success_pos = readiness_block.index("Readiness report generated and verified")
        self.assertLess(verify_pos, success_pos)

    def test_guided_mode_verifies_readiness_output(self) -> None:
        text = COMPLETE_SCRIPT.read_text(encoding="ascii")
        guided_block = text.split('if ($Mode -eq "Guided")', 1)[1]
        self.assertIn("Verify-ReadinessOutput $OutputDir", guided_block)

    def test_verify_helper_checks_both_files_and_fails(self) -> None:
        text = COMPLETE_SCRIPT.read_text(encoding="ascii")
        helper = text.split("function Verify-ReadinessOutput", 1)[1]
        helper = helper.split("function Test-Tools", 1)[0]
        self.assertIn("stage5-readiness.json", helper)
        self.assertIn("stage5-readiness.md", helper)
        self.assertIn("Fail", helper, "helper must fail when files are missing")

    def test_fallthrough_is_a_failure_not_false_success(self) -> None:
        text = COMPLETE_SCRIPT.read_text(encoding="ascii")
        # The final unconditional statement must be a Fail, never a success.
        tail = text.rstrip()
        self.assertIn("Fail", tail)
        self.assertNotIn('Write-Host "Completed."', tail,
                         "fall-through must not report false success")


class TestReadinessCliRuntime(unittest.TestCase):
    """Runtime smoke tests of the Python CLI the script invokes (synthetic)."""

    def _build_synthetic_run(self, root: Path) -> tuple[Path, Path]:
        run_dir = root / "run"
        review = root / "manual-review"
        for sub in ("acquisition", "extraction", "graphs", "partitions",
                    "reproducibility", "diagnostics-stage5b", "inventory"):
            (run_dir / sub).mkdir(parents=True, exist_ok=True)
        (run_dir / "acquisition" / "acquisition-metadata.json").write_text(
            '{"status":"VERIFIED","verified_commit":"91c8ef24b4cb6ef558c95d8267fa07d68c7059f8"}',
            encoding="utf-8")
        (run_dir / "extraction" / "manifest.json").write_text(
            '{"compileErrors":0,"Notes":"","productionClasses":1}', encoding="utf-8")
        (run_dir / "graphs" / "graph-summary.json").write_text(
            '{"invariants":{"passed":true}}', encoding="utf-8")
        (run_dir / "partitions" / "partition-manifest.json").write_text(
            '{"run_count":10}', encoding="utf-8")
        (run_dir / "partitions" / "memberships.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (run_dir / "reproducibility" / "memberships.csv").write_text("a,b\n1,2\n", encoding="utf-8")
        (run_dir / "diagnostics-stage5b" / "pilot-diagnostics-summary.json").write_text(
            "{}", encoding="utf-8")
        (run_dir / "inventory" / "pilot-inventory.json").write_text(
            '{"total_eligible_source_files":826}', encoding="utf-8")
        review.mkdir(parents=True, exist_ok=True)
        return run_dir, review

    def test_readiness_cli_writes_both_report_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_dir, review = self._build_synthetic_run(root)
            out = root / "stage5-output"
            cmd = [
                sys.executable, "-m", "analysis.check_stage5_readiness",
                "--run-id", "20261228_122615",
                "--run-dir", str(run_dir),
                "--manual-review-dir", str(review),
                "--protocol-dir", str(PROTOCOL_DIR),
                "--output-json", str(out / "stage5-readiness.json"),
                "--output-md", str(out / "stage5-readiness.md"),
            ]
            result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out / "stage5-readiness.json").is_file())
            self.assertTrue((out / "stage5-readiness.md").is_file())
            # The report is generated even though Stage 5 is not complete.
            self.assertIn("PENDING", result.stdout)

    def test_readiness_cli_missing_run_dir_is_pending_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "stage5-output"
            cmd = [
                sys.executable, "-m", "analysis.check_stage5_readiness",
                "--run-id", "20261228_122615",
                "--run-dir", str(root / "does-not-exist"),
                "--protocol-dir", str(PROTOCOL_DIR),
                "--output-json", str(out / "stage5-readiness.json"),
                "--output-md", str(out / "stage5-readiness.md"),
            ]
            result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
            # Missing artifacts become PENDING checks; the report still generates.
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out / "stage5-readiness.json").is_file())
            self.assertTrue((out / "stage5-readiness.md").is_file())

    def test_readiness_cli_error_propagates_nonzero_exit(self) -> None:
        # An unwritable output path is an OSError -> the CLI exits 2, which the
        # PowerShell Invoke-Python wrapper turns into a hard failure.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            blocked = root / "blocked"
            blocked.write_text("not a directory", encoding="utf-8")
            cmd = [
                sys.executable, "-m", "analysis.check_stage5_readiness",
                "--run-id", "20261228_122615",
                "--protocol-dir", str(PROTOCOL_DIR),
                "--output-json", str(blocked / "stage5-readiness.json"),
                "--output-md", str(blocked / "stage5-readiness.md"),
            ]
            result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("Error", result.stderr)


TIMER_SCRIPT = SCRIPTS_DIR / "Start-PilotReviewTimer.ps1"
VALIDATE_WRAPPER = SCRIPTS_DIR / "Validate-PilotReviewCsvs.ps1"


class TestTimerActionCaseNormalization(unittest.TestCase):
    """Regression: the wrapper must normalize the action before Python.

    Windows execution report: entering "y" in Guided mode produced
    ``pilot_review_timer.py: error: argument action: invalid choice: 'Start'``
    because PowerShell's ``ValidateSet``/``switch`` comparisons are
    case-insensitive (they accept any spelling and preserve the caller's
    casing) while the Python argparse subcommand choices are case-sensitive.
    """

    def test_timer_wrapper_lowercases_action_before_argslist(self) -> None:
        text = TIMER_SCRIPT.read_text(encoding="ascii")
        normalize_pos = text.index("$Action = $Action.ToLowerInvariant()")
        args_pos = text.index("$argsList = @(")
        self.assertLess(
            normalize_pos, args_pos,
            "the action must be normalized before the Python arguments are built",
        )

    def test_timer_wrapper_keeps_capitalized_validateset_for_compatibility(self) -> None:
        text = TIMER_SCRIPT.read_text(encoding="ascii")
        self.assertIn('[ValidateSet("Start", "Pause", "Resume", "Finish", "Status", "Reset")]', text)

    def test_timer_wrapper_switch_labels_match_normalized_values(self) -> None:
        text = TIMER_SCRIPT.read_text(encoding="ascii")
        switch_block = text.split("switch ($Action)", 1)[1].split("& $PythonExecutable", 1)[0]
        self.assertIn('"start" {', switch_block)
        self.assertIn('"finish" {', switch_block)
        self.assertNotIn('"Start" {', switch_block)
        self.assertNotIn('"Finish" {', switch_block)

    def test_validate_wrapper_maps_mode_to_canonical_casing(self) -> None:
        text = VALIDATE_WRAPPER.read_text(encoding="ascii")
        normalize_pos = text.index('$Mode -ieq "completed"')
        args_pos = text.index("$argsList = @(")
        self.assertLess(normalize_pos, args_pos)
        self.assertIn('$Mode = "Completed"', text)
        self.assertIn('$Mode = "StructureOnly"', text)


class TestGuidedSkipSemantics(unittest.TestCase):
    """Regression: skipping must not complete a file and progress must count
    skipped and completed files distinctly."""

    def _guided_block(self) -> str:
        text = COMPLETE_SCRIPT.read_text(encoding="ascii")
        return text.split('if ($Mode -eq "Guided")', 1)[1]

    def test_no_stale_processed_counter(self) -> None:
        self.assertNotIn("$processed", COMPLETE_SCRIPT.read_text(encoding="ascii"))

    def test_progress_numbering_uses_position_over_all_remaining(self) -> None:
        guided = self._guided_block()
        self.assertIn("$position++", guided)
        self.assertIn('{0} of {1}: {2}" -f $position, $totalRemaining', guided)

    def test_skip_branch_records_skipped_and_states_not_completed(self) -> None:
        guided = self._guided_block()
        self.assertIn('$skippedIds += $file.file_id', guided)
        self.assertIn("NOT marked completed", guided)
        # Both the pre-start skip and the unconfirmed-annotations skip count.
        self.assertGreaterEqual(guided.count("$skippedIds += $file.file_id"), 2)

    def test_session_summary_distinguishes_completed_and_skipped(self) -> None:
        guided = self._guided_block()
        self.assertIn('"Review session summary"', guided)
        self.assertIn('"  completed                  : {0}"', guided)
        self.assertIn('"  skipped (not completed)    : {0}{1}"', guided)
        summary_pos = guided.index('"Review session summary"')
        final_validation_pos = guided.index('"Running completed-mode validation"')
        self.assertLess(summary_pos, final_validation_pos)

    def test_timer_state_probed_before_start(self) -> None:
        guided = self._guided_block()
        status_pos = guided.index("-Action Status")
        start_pos = guided.index("-Action Start")
        self.assertLess(status_pos, start_pos, "Guided must probe the timer state before starting")
        self.assertIn("$timerActive", guided)
        # An active state for a DIFFERENT file must fail loudly, never restart.
        self.assertIn("Timer state is active for a different file", guided)


def _find_powershell() -> str | None:
    for name in ("pwsh", "powershell"):
        found = shutil.which(name)
        if found:
            return found
    return None


POWERSHELL_EXE = _find_powershell()


@unittest.skipIf(POWERSHELL_EXE is None,
                 "no PowerShell runtime on PATH (sandbox); these tests run on Windows")
class TestPowerShellRuntimeWhereAvailable(unittest.TestCase):
    """Real PowerShell runtime tests of the wrapper-to-Python invocation layer.

    These exercise the exact defect reported from Windows: a capitalized
    -Action value must reach Python as a lowercase subcommand. Python-only
    tests cannot verify this integration; these can, wherever a PowerShell
    runtime exists (Windows PowerShell 5.1 via ``powershell``, PowerShell 7
    via ``pwsh``).
    """

    def _run_wrapper(self, *wrapper_args: str) -> subprocess.CompletedProcess:
        cmd = [
            POWERSHELL_EXE, "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
            "Bypass", "-File", str(TIMER_SCRIPT), *wrapper_args,
        ]
        return subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, timeout=300)

    def _make_package(self, root: Path) -> tuple[Path, str]:
        review = root / "manual-review"
        records = [PilotFileRecord("src/ContextA.cs", has_context_reference=True)]
        write_pilot_review_package(records, review, source_commit="test")
        with (review / "pilot-selected-files.csv").open(encoding="utf-8", newline="") as handle:
            file_id = next(iter(csv.DictReader(handle)))["file_id"]
        return review, file_id

    def test_capitalized_start_action_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review, file_id = self._make_package(Path(tmp))
            result = self._run_wrapper(
                "-Action", "Start", "-ManualReviewDir", str(review),
                "-RunId", "20261228_122615", "-FileId", file_id,
                "-RelativePath", "src/ContextA.cs", "-Group", "1",
                "-PythonExecutable", sys.executable,
            )
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            state = json.loads((review / "pilot-timer-state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "running")

    def test_uppercase_status_and_mixed_case_finish_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review, file_id = self._make_package(Path(tmp))
            started = self._run_wrapper(
                "-Action", "START", "-ManualReviewDir", str(review),
                "-RunId", "20261228_122615", "-FileId", file_id,
                "-RelativePath", "src/ContextA.cs", "-Group", "1",
                "-PythonExecutable", sys.executable,
            )
            self.assertEqual(started.returncode, 0, started.stderr or started.stdout)
            status = self._run_wrapper(
                "-Action", "STATUS", "-ManualReviewDir", str(review),
                "-PythonExecutable", sys.executable,
            )
            self.assertEqual(status.returncode, 0, status.stderr or status.stdout)
            self.assertIn('"status": "running"', status.stdout)
            # A negative file cannot also report two operations.
            invalid = self._run_wrapper(
                "-Action", "Finish", "-ManualReviewDir", str(review),
                "-FileId", file_id, "-IdentifiedOperations", "2",
                "-NegativeFileIndicator", "true", "-PythonExecutable", sys.executable)
            self.assertNotEqual(invalid.returncode, 0)
            finished = self._run_wrapper(
                "-Action", "Finish", "-ManualReviewDir", str(review),
                "-FileId", file_id, "-IdentifiedOperations", "2",
                "-NegativeFileIndicator", "false",
                "-PythonExecutable", sys.executable,
            )
            self.assertEqual(finished.returncode, 0, finished.stderr or finished.stdout)
            with (review / "pilot-timing-form.csv").open(encoding="utf-8-sig", newline="") as handle:
                row = next(iter(csv.DictReader(handle)))
            self.assertTrue(row["finish_time"])
            self.assertEqual(row["identified_operations"], "2")
            reset = self._run_wrapper(
                "-Action", "Reset", "-ManualReviewDir", str(review),
                "-PythonExecutable", sys.executable,
            )
            self.assertEqual(reset.returncode, 0, reset.stderr or reset.stdout)

    def test_all_six_actions_accepted_in_their_documented_casing(self) -> None:
        # Backward compatibility: every documented PowerShell spelling
        # (Start/Pause/Resume/Finish/Status/Reset) must keep working.
        with tempfile.TemporaryDirectory() as tmp:
            review, file_id = self._make_package(Path(tmp))
            common = ("-ManualReviewDir", str(review), "-PythonExecutable", sys.executable)
            self.assertEqual(self._run_wrapper("-Action", "Start", *common, "-RunId", "r1",
                                               "-FileId", file_id, "-RelativePath", "src/ContextA.cs",
                                               "-Group", "1").returncode, 0)
            self.assertEqual(self._run_wrapper("-Action", "Pause", *common).returncode, 0)
            self.assertEqual(self._run_wrapper("-Action", "Resume", *common).returncode, 0)
            self.assertEqual(self._run_wrapper("-Action", "Finish", *common, "-FileId", file_id).returncode, 0)
            self.assertEqual(self._run_wrapper("-Action", "Status", *common).returncode, 0)
            self.assertEqual(self._run_wrapper("-Action", "Reset", *common).returncode, 0)


class TestTimerCliActionsEndToEnd(unittest.TestCase):
    """Runtime tests of the Python timer CLI the wrapper drives (synthetic)."""

    def _make_package(self, root: Path) -> tuple[Path, str]:
        review = root / "manual-review"
        records = [PilotFileRecord("src/ContextA.cs", has_context_reference=True)]
        write_pilot_review_package(records, review, source_commit="test")
        with (review / "pilot-selected-files.csv").open(encoding="utf-8", newline="") as handle:
            file_id = next(iter(csv.DictReader(handle)))["file_id"]
        return review, file_id

    def _timer(self, *args: str) -> subprocess.CompletedProcess:
        cmd = [sys.executable, "-m", "analysis.pilot_review_timer", *args]
        return subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)

    def test_full_lowercase_lifecycle_and_row_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review, file_id = self._make_package(Path(tmp))
            state = str(review / "pilot-timer-state.json")
            timing = str(review / "pilot-timing-form.csv")
            self.assertEqual(self._timer("start", "--state", state, "--run-id", "r1",
                                         "--file-id", file_id, "--relative-path", "src/ContextA.cs",
                                         "--group", "1").returncode, 0)
            self.assertEqual(self._timer("pause", "--state", state).returncode, 0)
            self.assertEqual(self._timer("resume", "--state", state).returncode, 0)
            finished = self._timer("finish", "--state", state, "--timing-csv", timing,
                                   "--file-id", file_id, "--identified-operations", "3",
                                   "--negative-file-indicator", "false")
            self.assertEqual(finished.returncode, 0, finished.stderr)
            self.assertIn('"active_review_minutes"', finished.stdout)
            self.assertEqual(self._timer("status", "--state", state).returncode, 0)
            reset = self._timer("reset", "--state", state)
            self.assertEqual(reset.returncode, 0, reset.stderr)
            self.assertIn("archived_to", reset.stdout)
            backups = list(review.glob("pilot-timing-form.csv.bak-*"))
            self.assertEqual(len(backups), 1, "finish must back up the timing CSV before writing")
            with (review / "pilot-timing-form.csv").open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["identified_operations"], "3")
            self.assertTrue(rows[0]["finish_time"])

    def test_capitalized_action_is_rejected_by_python_by_design(self) -> None:
        # Python argparse is intentionally strict; the PowerShell wrapper owns
        # the normalization. This pins the contract that made the Windows
        # failure possible and guards against accidentally loosening it.
        with tempfile.TemporaryDirectory() as tmp:
            review, file_id = self._make_package(Path(tmp))
            result = self._timer("Start", "--state", str(review / "pilot-timer-state.json"),
                                 "--run-id", "r1", "--file-id", file_id,
                                 "--relative-path", "src/ContextA.cs", "--group", "1")
            self.assertEqual(result.returncode, 2)
            self.assertIn("invalid choice: 'Start'", result.stderr)

    def test_validate_cli_accepts_canonical_mode_and_rejects_other_casing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review, _ = self._make_package(Path(tmp))
            ok = subprocess.run(
                [sys.executable, "-m", "analysis.validate_pilot_review",
                 "--manual-review-dir", str(review), "--mode", "StructureOnly"],
                cwd=REPO_ROOT, capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            bad = subprocess.run(
                [sys.executable, "-m", "analysis.validate_pilot_review",
                 "--manual-review-dir", str(review), "--mode", "structureonly"],
                cwd=REPO_ROOT, capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertIn("invalid choice", bad.stderr)


if __name__ == "__main__":
    unittest.main()
