<#
.SYNOPSIS
  Single entry point for Stage 6 engineering infrastructure checks.

.DESCRIPTION
  Modes:
    Preflight     - Validate the (DRAFT) protocol, case configurations and the
                    formal-execution gate. Never executes formal experiments.
    Plan          - Write the 140-attempt dry-run experiment plan (Table C11
                    identities, blank results). No extraction or partitioning.
    SyntheticTest - Run the labelled synthetic end-to-end demonstration
                    (hand-built 4-class fixture; not research results).
    Validate      - Validate architectural reference labels
                    (requires -ClassesPath and -LabelsPath).
    Readiness     - Write the Stage 6 engineering readiness report.

  All modes delegate to python -m analysis.stage6 and verify their outputs
  before reporting success. Formal experiment execution stays blocked while
  the protocol is DRAFT; this script contains no bypass.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Preflight

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Plan -OutputDir "artifacts\stage6"

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode SyntheticTest -OutputDir "artifacts\stage6"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Preflight", "Plan", "SyntheticTest", "Validate", "Readiness")]
    [string]$Mode,

    [string]$PythonExecutable = "",

    [string]$OutputDir = "",

    [string]$ClassesPath = "",

    [string]$LabelsPath = "",

    [string]$CasesPath = "",

    [switch]$Overwrite
)

$ErrorActionPreference = "Stop"

$script:RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $script:RepoRoot "analysis\.venv\Scripts\python.exe" }
if (-not $OutputDir) { $OutputDir = Join-Path $script:RepoRoot "artifacts\stage6" }

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "=== $Message ===" -ForegroundColor Cyan
}

function Invoke-Stage6Python {
    param([string[]]$ArgumentList)
    Write-Host "Running: $PythonExecutable $($ArgumentList -join ' ')"
    $previousPath = $env:PYTHONPATH
    try {
        $env:PYTHONPATH = $script:RepoRoot
        & $PythonExecutable @ArgumentList
    } finally {
        $env:PYTHONPATH = $previousPath
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Stage 6 command failed with exit code $LASTEXITCODE (mode: $Mode)"
    }
}

function Assert-OutputsExist {
    param([string[]]$Paths)
    foreach ($Path in $Paths) {
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf) -or (Get-Item -LiteralPath $Path).Length -eq 0) {
            throw "Expected Stage 6 output was not produced: $Path"
        }
    }
}

if ($Overwrite) { throw "Stage 6 requires a new output destination." }
if ($CasesPath -and $Mode -ne "Preflight") { throw "-CasesPath is for Preflight only." }
switch ($Mode) {
    "Preflight" {
        Write-Step "Stage 6 preflight (protocol, cases, formal-execution gate)"
        $pyArgs = @("-m", "analysis.stage6", "preflight")
        if ($CasesPath) { $pyArgs += @("--cases", $CasesPath) }
        Invoke-Stage6Python -ArgumentList $pyArgs
        Write-Host "Preflight complete. Formal execution remains blocked while the protocol is DRAFT."
    }
    "Plan" {
        Write-Step "Stage 6 dry-run experiment plan (140 attempts, no execution)"
        $planDir = Join-Path $OutputDir "plan"
        $pyArgs = @("-m", "analysis.stage6", "plan", "--output", $planDir)
        Invoke-Stage6Python -ArgumentList $pyArgs
        Assert-OutputsExist -Paths @(
            (Join-Path $planDir "experiment-plan.csv"),
            (Join-Path $planDir "experiment-plan.json"))
        Write-Host "Dry-run plan written to $planDir (no experiments executed)."
    }
    "SyntheticTest" {
        Write-Step "Stage 6 synthetic end-to-end demonstration"
        $synthDir = Join-Path $OutputDir "synthetic"
        $pyArgs = @("-m", "analysis.stage6", "synthetic-test", "--output", $synthDir)
        Invoke-Stage6Python -ArgumentList $pyArgs
        Assert-OutputsExist -Paths @(
            (Join-Path $synthDir "report.json"),
            (Join-Path $synthDir "manifest.json"),
            (Join-Path $synthDir "summary.md"),
            (Join-Path $synthDir "observations.csv"))
        Write-Host "Synthetic demonstration written to $synthDir (labelled synthetic, not research results)."
    }
    "Validate" {
        Write-Step "Stage 6 architectural reference-label validation"
        if (-not $ClassesPath -or -not $LabelsPath) {
            throw "Validate mode requires -ClassesPath and -LabelsPath."
        }
        $validationPath = Join-Path $OutputDir "label-validation.json"
        Invoke-Stage6Python -ArgumentList @(
            "-m", "analysis.stage6", "validate-labels",
            "--classes", $ClassesPath,
            "--labels", $LabelsPath,
            "--output", $validationPath)
        Assert-OutputsExist -Paths @($validationPath)
        Write-Host "Label validation written to $validationPath."
    }
    "Readiness" {
        Write-Step "Stage 6 readiness report"
        $readyDir = Join-Path $OutputDir "readiness"
        $pyArgs = @("-m", "analysis.stage6", "readiness", "--output", $readyDir)
        Invoke-Stage6Python -ArgumentList $pyArgs
        Assert-OutputsExist -Paths @(
            (Join-Path $readyDir "stage6-readiness.json"),
            (Join-Path $readyDir "stage6-readiness.md"))
        Write-Host "Readiness report written to $readyDir. Formal execution remains blocked (protocol DRAFT)."
    }
    default {
        throw "Unhandled Stage 6 mode: $Mode"
    }
}
