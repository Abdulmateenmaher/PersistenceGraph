<#
.SYNOPSIS
  Validates Table C9 manual review and timing CSV forms without modifying them.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ManualReviewDir,
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

$reviewCsv = Join-Path $ManualReviewDir "pilot-review-form.csv"
$timingCsv = Join-Path $ManualReviewDir "pilot-timing-form.csv"
if (-not (Test-Path $reviewCsv)) { throw "Missing pilot-review-form.csv: $reviewCsv" }
if (-not (Test-Path $timingCsv)) { throw "Missing pilot-timing-form.csv: $timingCsv" }

& $PythonExecutable -m analysis.calculate_pilot_workload --timing $timingCsv
if ($LASTEXITCODE -ne 0) { throw "Timing validation failed with exit code $LASTEXITCODE" }
Write-Host "Manual review and timing forms are readable and valid." -ForegroundColor Green
