<#
.SYNOPSIS
  Validates Table C9 pilot manual review and timing CSV forms (read-only).

.DESCRIPTION
  Validates pilot-review-form.csv and pilot-timing-form.csv against
  pilot-selected-files.csv without modifying any file or human annotation.

  Two modes:
    StructureOnly - validates package integrity; blank human fields are allowed.
    Completed     - requires genuine annotations, evidence and measured timings.

  The script never edits, moves or rewrites the forms. Exit code is nonzero only
  when the forms contain validation errors.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Validate-PilotReviewCsvs.ps1 `
      -ManualReviewDir "artifacts\pilot\MyMeetings\20261228_122615\manual-review" `
      -Mode Completed
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ManualReviewDir,
    [ValidateSet("StructureOnly", "Completed")][string]$Mode = "Completed",
    [string]$OutputJson = "",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

if (-not (Test-Path -LiteralPath $ManualReviewDir -PathType Container)) {
    throw "ManualReviewDir does not exist: $ManualReviewDir"
}
if (-not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
    throw "Python executable not found: $PythonExecutable. Create the analysis venv or pass -PythonExecutable."
}

# Normalize the mode to the exact casing required by the Python CLI: argparse
# choices ("StructureOnly"/"Completed") are case-sensitive while the PowerShell
# ValidateSet accepts any casing and preserves the caller's spelling.
if ($Mode -ieq "completed") { $Mode = "Completed" } else { $Mode = "StructureOnly" }

$argsList = @(
    "-m", "analysis.validate_pilot_review",
    "--manual-review-dir", $ManualReviewDir,
    "--mode", $Mode
)
if ($OutputJson) { $argsList += @("--output", $OutputJson) }

& $PythonExecutable @argsList
$code = $LASTEXITCODE
if ($code -eq 0) {
    Write-Host "Manual review CSV validation passed (mode: $Mode)." -ForegroundColor Green
} elseif ($code -eq 1) {
    Write-Host "Manual review CSV validation FAILED (mode: $Mode). See the report above." -ForegroundColor Red
} else {
    throw "validate_pilot_review failed with exit code $code"
}
exit $code
