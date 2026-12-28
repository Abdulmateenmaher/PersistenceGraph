<#
.SYNOPSIS
  Validates Table C9 manual review and timing CSV forms and (when completed)
  computes the Table C9 workload. Does not modify any form.

.DESCRIPTION
  Delegates form validation to analysis.validate_pilot_review (StructureOnly or
  Completed mode). In Completed mode it additionally runs the workload calculator
  on the timing form. The forms and all human annotations are never modified.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\verify-manual-review.ps1 `
      -ManualReviewDir "artifacts\pilot\MyMeetings\20261228_122615\manual-review"

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\verify-manual-review.ps1 `
      -ManualReviewDir "artifacts\pilot\MyMeetings\20261228_122615\manual-review" `
      -Mode StructureOnly
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ManualReviewDir,
    [ValidateSet("StructureOnly", "Completed")][string]$Mode = "Completed",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

$reviewCsv = Join-Path $ManualReviewDir "pilot-review-form.csv"
$timingCsv = Join-Path $ManualReviewDir "pilot-timing-form.csv"
if (-not (Test-Path $reviewCsv)) { throw "Missing pilot-review-form.csv: $reviewCsv" }
if (-not (Test-Path $timingCsv)) { throw "Missing pilot-timing-form.csv: $timingCsv" }

& (Join-Path $PSScriptRoot "Validate-PilotReviewCsvs.ps1") `
    -ManualReviewDir $ManualReviewDir `
    -Mode $Mode `
    -PythonExecutable $PythonExecutable
if ($LASTEXITCODE -ne 0) { throw "Manual review validation failed with exit code $LASTEXITCODE" }

if ($Mode -eq "Completed") {
    Write-Host "`n=== Table C9 workload calculation ===" -ForegroundColor Cyan
    & $PythonExecutable -m analysis.calculate_pilot_workload --timing $timingCsv
    if ($LASTEXITCODE -ne 0) { throw "Timing/workload validation failed with exit code $LASTEXITCODE" }
}

Write-Host "Manual review forms are valid (mode: $Mode)." -ForegroundColor Green
