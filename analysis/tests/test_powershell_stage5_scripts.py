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

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
