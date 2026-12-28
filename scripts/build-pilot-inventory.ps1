<#
.SYNOPSIS
  Generates the deterministic Table C9 pilot inventory (pilot-inventory.json)
  from a pinned MyMeetings checkout and existing Stage 1+2 extraction
  artifacts. Does not rerun extraction, graph construction, or partitioning.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$SourceRoot,
    [Parameter(Mandatory = $true)][string]$ExtractionDir,
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [string]$ExpectedCommit = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

if (-not (Test-Path -LiteralPath $SourceRoot -PathType Container)) {
    throw "SourceRoot does not exist or is not a directory: $SourceRoot. Point -SourceRoot at the pinned MyMeetings checkout (e.g. D:\Research\Pilot\modular-monolith-with-ddd)."
}
if (-not (Test-Path -LiteralPath $ExtractionDir -PathType Container)) {
    throw "ExtractionDir does not exist or is not a directory: $ExtractionDir. Run the Stage 1+2 extraction first (scripts\run-pilot.ps1) and point -ExtractionDir at its output directory."
}
if (-not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
    throw "Python executable not found: $PythonExecutable. Create the analysis venv (python -m venv analysis\.venv; analysis\.venv\Scripts\python.exe -m pip install -r analysis\requirements.lock.txt) or pass -PythonExecutable."
}
if (Test-Path -LiteralPath $OutputDir -PathType Container) {
    $existing = Get-ChildItem -LiteralPath $OutputDir -Force
    if ($existing) {
        throw "OutputDir is not empty: $OutputDir. Refusing to overwrite existing files. Choose an empty or nonexistent output directory; previously generated research artifacts and human annotations are never overwritten."
    }
}

& $PythonExecutable -m analysis.build_pilot_inventory `
    --source-root $SourceRoot `
    --extraction-dir $ExtractionDir `
    --output-dir $OutputDir `
    --expected-commit $ExpectedCommit
if ($LASTEXITCODE -ne 0) { throw "build_pilot_inventory failed with exit code $LASTEXITCODE" }

Write-Host "Pilot inventory written to $OutputDir" -ForegroundColor Green
Write-Host "Next: scripts\prepare-pilot-review.ps1 -InventoryJson (Join-Path $OutputDir 'pilot-inventory.json') -OutputDir <manual-review dir>"
