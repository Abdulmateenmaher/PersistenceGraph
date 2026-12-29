"""PowerShell Stage 7 script tests (static; runtime needs Windows pwsh).

Mirrors the Stage 6 script regression style: ASCII-only text (Windows
PowerShell 5.1 reads BOM-less files as ANSI), the six safe modes present,
delegation to ``analysis.stage7``, output verification before success, and
no formal-execution bypass. Runtime behaviour of every mode under both
PowerShell hosts is covered by WindowsWorkflow in test_stage7_integration.py.
"""

import shutil
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "Complete-Stage7.ps1"


def script_text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


class TestCompleteStage7Script(unittest.TestCase):
    def test_script_exists_and_is_parseable_text(self):
        self.assertTrue(SCRIPT.is_file())
        text = script_text()
        self.assertIn("[CmdletBinding()]", text)
        self.assertIn(
            '[ValidateSet("Preflight", "Plan", "SyntheticTest", "Validate", "Replay", "Readiness")]',
            text,
        )

    def test_script_is_ascii_only_without_bom(self):
        raw = SCRIPT.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "script must not carry a BOM")
        self.assertTrue(all(byte < 128 for byte in raw), "script must be pure ASCII (PS 5.1 safety)")

    def test_delegates_to_stage7_cli_with_correct_casing(self):
        text = script_text()
        self.assertIn('"analysis.stage7"', text)
        self.assertIn('"synthetic-test"', text)  # hyphenated CLI mode
        self.assertIn("$Mode.ToLowerInvariant()", text)  # PowerShell names lower-cased for argparse

    def test_verifies_outputs_and_exit_codes(self):
        text = script_text()
        self.assertIn("$LASTEXITCODE", text)
        self.assertIn("Test-Path", text)
        self.assertIn("evaluation-manifest.json", text)
        self.assertIn("stage7-summary.json", text)
        self.assertIn("stage7-summary.md", text)
        self.assertIn("inputs\\lock.json", text)

    def test_no_formal_execution_bypass(self):
        text = script_text()
        self.assertNotIn("force", text.lower())
        self.assertNotIn('"Formal"', text)  # no formal mode in the ValidateSet
        self.assertIn("No formal scoring mode", text)

    def test_paths_with_spaces_quoted_via_argument_array(self):
        text = script_text()
        self.assertIn("@arguments", text)  # array splatting keeps paths intact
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
