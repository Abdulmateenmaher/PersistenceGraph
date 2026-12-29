"""PowerShell Stage 6 script tests (static; runtime needs Windows pwsh).

Mirrors the Stage 5 script regression style: ASCII-only text (Windows
PowerShell 5.1 reads BOM-less files as ANSI), the five safe modes present,
delegation to ``analysis.stage6``, output verification before success, and
no formal-execution bypass.
"""

import shutil
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "Complete-Stage6.ps1"


def script_text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


class TestCompleteStage6Script(unittest.TestCase):
    def test_script_exists_and_is_parseable_text(self):
        self.assertTrue(SCRIPT.is_file())
        text = script_text()
        self.assertIn("[CmdletBinding()]", text)
        self.assertIn('[ValidateSet("Preflight", "Plan", "SyntheticTest", "Validate", "Readiness")]', text)

    def test_script_is_ascii_only_without_bom(self):
        raw = SCRIPT.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "script must not carry a BOM")
        self.assertTrue(all(byte < 128 for byte in raw), "script must be pure ASCII (PS 5.1 safety)")

    def test_delegates_to_stage6_cli_with_correct_casing(self):
        text = script_text()
        self.assertIn('"analysis.stage6"', text)
        self.assertIn('"synthetic-test"', text)
        self.assertIn('"validate-labels"', text)
        self.assertIn('"preflight"', text)
        self.assertIn('"plan"', text)
        self.assertIn('"readiness"', text)

    def test_verifies_outputs_and_exit_codes(self):
        text = script_text()
        self.assertIn("$LASTEXITCODE", text)
        self.assertIn("Assert-OutputsExist", text)
        self.assertIn("experiment-plan.csv", text)
        self.assertIn("stage6-readiness.json", text)
        self.assertIn("report.json", text)

    def test_no_formal_execution_bypass(self):
        text = script_text().lower()
        self.assertNotIn("force", text)
        self.assertIn("no experiments executed", text)
        self.assertIn("blocked while the protocol is draft", text)

    def test_paths_with_spaces_quoted_via_argument_array(self):
        text = script_text()
        self.assertIn("@ArgumentList", text)  # array splatting keeps paths intact
        self.assertIn("Test-Path -LiteralPath", text)

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell"),
                         "PowerShell not available in this environment (Windows verification pending)")
    def test_powershell_parses_script(self):
        import subprocess
        exe = shutil.which("pwsh") or shutil.which("powershell")
        proc = subprocess.run(
            [exe, "-NoProfile", "-Command",
             f"$null = [System.Management.Automation.Language.Parser]::ParseFile('{SCRIPT}', [ref]$null, [ref]$null); 'parsed'"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("parsed", proc.stdout)


if __name__ == "__main__":
    unittest.main()
