<#
.SYNOPSIS
  Verify the isolated synthetic Stage 8 pipeline. No formal execution mode.
.DESCRIPTION
  Safe engineering modes equivalent to Preflight, Readiness, Plan,
  SyntheticTest, Validate, Replay and Report, plus Resume for safe
  interruption/resumption rehearsal on the fictional fixture.
  All outputs are written to fresh directories; existing evidence is never
  overwritten. Formal Todo/Jellyfin execution requires researcher actions
  and a separately reviewed adapter, and is refused by the Python gate.
.EXAMPLE
  .\scripts\Complete-Stage8.ps1 -Mode Preflight
.EXAMPLE
  .\scripts\Complete-Stage8.ps1 -Mode SyntheticTest -OutputDir "$env:TEMP\pg8-first"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Preflight", "Readiness", "Plan", "SyntheticTest", "Validate",
                 "Replay", "Report", "Resume")]
    [string]$Mode,
    [string]$InputDir = "",
    [string]$OutputDir = "",
    [string]$ArchiveDir = "",
    [int]$MaxAttempts = -1,
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repo "analysis\.venv\Scripts\python.exe" }
if (-not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
    throw "Python executable not found: $PythonExecutable"
}
$command = $Mode.ToLowerInvariant()
if ($command -eq "synthetictest") { $command = "synthetic-test" }
$arguments = @("-m", "analysis.stage8", $command)
if ($InputDir) {
    $InputDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InputDir)
    $arguments += @("--input", $InputDir)
}
if ($OutputDir) {
    $OutputDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir)
    $arguments += @("--output", $OutputDir)
}
if ($ArchiveDir) {
    $ArchiveDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ArchiveDir)
    $arguments += @("--archive", $ArchiveDir)
}
if ($MaxAttempts -ge 0) {
    if ($command -notin @("synthetic-test", "resume")) {
        throw "-MaxAttempts is supported only for SyntheticTest and Resume modes"
    }
    $arguments += @("--max-attempts", [string]$MaxAttempts)
}
$oldPath = $env:PYTHONPATH
$oldUtf = $env:PYTHONUTF8
try {
    $env:PYTHONPATH = $repo
    $env:PYTHONUTF8 = "1"
    Write-Host "Stage 8 $Mode (synthetic engineering only; formal execution blocked)"
    & $PythonExecutable @arguments
    if ($LASTEXITCODE -ne 0) { throw "Stage 8 $Mode failed with exit code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:PYTHONUTF8 = $oldUtf
}
$expected = @()
switch ($command) {
    "readiness"      { $expected = @("stage8-readiness.json", "stage8-readiness.md") }
    "plan"           { $expected = @("synthetic-rehearsal-plan.json", "formal-dry-run\experiment-plan.csv") }
    "synthetic-test" { $expected = @("evaluation-manifest.json", "stage8-summary.json", "stage8-summary.md", "ledger.csv", "inputs\lock.json") }
    "resume"         { $expected = @("evaluation-manifest.json", "stage8-summary.json", "stage8-summary.md", "ledger.csv", "inputs\lock.json") }
    "replay"         { $expected = @("evaluation-manifest.json", "stage8-summary.json", "stage8-summary.md", "ledger.csv") }
    "report"         { $expected = @("thesis-export-manifest.json", "thesis-results.json", "thesis-results.md", "reproducibility-evidence.csv", "charts\config-median-rates.svg") }
}
foreach ($file in $expected) {
    if (-not $OutputDir) { throw "Internal error: expected output verification requires -OutputDir" }
    $target = Join-Path $OutputDir $file
    if (-not (Test-Path -LiteralPath $target -PathType Leaf) -or (Get-Item -LiteralPath $target).Length -eq 0) {
        throw "Expected nonempty output missing at $target"
    }
}
if ($ArchiveDir) {
    $archiveManifest = Join-Path $ArchiveDir "archive-manifest.json"
    if (-not (Test-Path -LiteralPath $archiveManifest -PathType Leaf) -or (Get-Item -LiteralPath $archiveManifest).Length -eq 0) {
        throw "Expected nonempty archive manifest missing at $archiveManifest"
    }
}
Write-Host "Stage 8 $Mode succeeded."
