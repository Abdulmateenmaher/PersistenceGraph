<#
.SYNOPSIS
  Generates blank Table C9 manual review and timing forms from a pilot inventory JSON.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InventoryJson,
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [string]$SourceCommit = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

& $PythonExecutable -m analysis.prepare_pilot_review `
    --inventory $InventoryJson `
    --output $OutputDir `
    --source-commit $SourceCommit
if ($LASTEXITCODE -ne 0) { throw "prepare_pilot_review failed with exit code $LASTEXITCODE" }
