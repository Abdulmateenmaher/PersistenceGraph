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

if (-not (Test-Path -LiteralPath $InventoryJson -PathType Leaf)) {
    throw "InventoryJson does not exist: $InventoryJson. Generate it first with scripts\build-pilot-inventory.ps1 (python -m analysis.build_pilot_inventory)."
}
if (Test-Path -LiteralPath $OutputDir -PathType Container) {
    $existing = Get-ChildItem -LiteralPath $OutputDir -Force
    if ($existing) {
        throw "OutputDir is not empty: $OutputDir. Refusing to overwrite existing files; previously generated review forms and human annotations are never overwritten."
    }
}
if (-not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
    throw "Python executable not found: $PythonExecutable. Create the analysis venv (python -m venv analysis\.venv; analysis\.venv\Scripts\python.exe -m pip install -r analysis\requirements.lock.txt) or pass -PythonExecutable."
}

& $PythonExecutable -m analysis.prepare_pilot_review `
    --inventory $InventoryJson `
    --output $OutputDir `
    --source-commit $SourceCommit
if ($LASTEXITCODE -ne 0) { throw "prepare_pilot_review failed with exit code $LASTEXITCODE" }
