<#
.SYNOPSIS
  Verify the isolated synthetic Stage 7 pipeline. No formal scoring mode.
.EXAMPLE
  .\scripts\Complete-Stage7.ps1 -Mode Preflight
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Preflight", "Plan", "SyntheticTest", "Validate", "Replay", "Readiness")]
    [string]$Mode,
    [string]$InputDir = "",
    [string]$OutputDir = "",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repo "analysis\.venv\Scripts\python.exe" }
$command = $Mode.ToLowerInvariant()
if ($command -eq "synthetictest") { $command = "synthetic-test" }
$arguments = @("-m", "analysis.stage7", $command)
if ($InputDir) {
    $InputDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InputDir)
    $arguments += @("--input", $InputDir)
}
if ($OutputDir) {
    $OutputDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDir)
    $arguments += @("--output", $OutputDir)
}
$oldPath = $env:PYTHONPATH
$oldUtf = $env:PYTHONUTF8
try {
    $env:PYTHONPATH = $repo
    $env:PYTHONUTF8 = "1"
    Write-Host "Stage 7 $Mode (engineering only)"
    & $PythonExecutable @arguments
    if ($LASTEXITCODE -ne 0) { throw "Stage 7 $Mode failed with exit code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH = $oldPath
    $env:PYTHONUTF8 = $oldUtf
}
if ($OutputDir) {
    $files = @("$command.json")
    if ($command -in @("synthetic-test", "replay")) {
        $files = @("evaluation-manifest.json", "stage7-summary.json", "stage7-summary.md", "inputs\lock.json")
    }
    foreach ($file in $files) {
        $target = Join-Path $OutputDir $file
        if (-not (Test-Path -LiteralPath $target -PathType Leaf) -or (Get-Item -LiteralPath $target).Length -eq 0) {
            throw "Expected nonempty output missing at $target"
        }
    }
}
