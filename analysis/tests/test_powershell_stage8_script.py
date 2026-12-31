"""Stage 8 PowerShell wrapper regression tests (static; runtime needs Windows pwsh).

Checks ASCII/BOM safety for Windows PowerShell 5.1, safe mode set, delegation
to ``analysis.stage8``, output verification, exit-code handling and the
absence of any formal-execution bypass.
"""

import shutil
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "Complete-Stage8.ps1"


class TestCompleteStage8Script(unittest.TestCase):
    def test_script_exists_and_safe_mode_set(self):
        self.assertTrue(SCRIPT.is_file())
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("[CmdletBinding()]", text)
        for mode in ("Preflight", "Readiness", "Plan", "SyntheticTest",
                     "Validate", "Replay", "Report", "Resume"):
            self.assertIn(mode, text)
        self.assertNotIn('"Formal"', text)

    def test_script_is_ascii_only_without_bom(self):
        raw = SCRIPT.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(all(byte < 128 for byte in raw))

    def test_delegates_to_stage8_cli_with_correct_casing(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('"analysis.stage8"', text)
        self.assertIn('"synthetic-test"', text)
        self.assertIn("$Mode.ToLowerInvariant()", text)
        self.assertIn("@arguments", text)

    def test_verifies_outputs_and_exit_codes(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("$LASTEXITCODE", text)
        self.assertIn("Test-Path -LiteralPath", text)
        self.assertIn("evaluation-manifest.json", text)
        self.assertIn("stage8-summary.json", text)
        self.assertIn("thesis-results.md", text)
        self.assertIn("archive-manifest.json", text)
        self.assertIn("-MaxAttempts", text)

    def test_no_formal_execution_bypass(self):
        text = SCRIPT.read_text(encoding="utf-8").lower()
        for forbidden in ("-force", "-bypass", "-approve", "-authorize", "-formal"):
            self.assertNotIn(forbidden, text)
        self.assertIn("no formal execution mode", text)

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell"),
                         "PowerShell not available in this environment (Windows verification pending)")
    def test_powershell_parses_script(self):
        exe = shutil.which("pwsh") or shutil.which("powershell")
        proc = subprocess.run(
            [exe, "-NoProfile", "-Command",
             f"$null = [System.Management.Automation.Language.Parser]::ParseFile('{SCRIPT}', [ref]$null, [ref]$null); 'parsed'"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("parsed", proc.stdout)


if __name__ == "__main__":
    unittest.main()
