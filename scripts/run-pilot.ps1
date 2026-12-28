<#
.SYNOPSIS
  Orchestrates the Stage 5 MyMeetings technical pilot pipeline.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
    [string]$OutputRoot = "",
    [string]$RunId = "",
    [string]$PythonExecutable = "",
    [string]$SourceRepository = "https://github.com/kgrzybek/modular-monolith-with-ddd",
    [string]$ExpectedCommit = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8",
    [string]$Configuration = "Release",
    [switch]$PrepareOnly,
    [switch]$VerifyOnly,
    [switch]$SkipAcquisition,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $RunId) { $RunId = Get-Date -Format "yyyyMMdd_HHmmss" }
if (-not $OutputRoot) { $OutputRoot = Join-Path $repoRoot "artifacts\pilot\MyMeetings\$RunId" }
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

$pilotRepoDir = Join-Path $WorkspaceRoot "modular-monolith-with-ddd"
$pilotProject = Join-Path $pilotRepoDir "src\API\CompanyName.MyMeetings.API\CompanyName.MyMeetings.API.csproj"

Write-Host "=== PersistenceGraph Stage 5 Pilot ===" -ForegroundColor Cyan
Write-Host "Workspace : $WorkspaceRoot"
Write-Host "Output    : $OutputRoot"
Write-Host "RunId     : $RunId"

if ($VerifyOnly) {
    & (Join-Path $PSScriptRoot "verify-pilot.ps1") -RunDir $OutputRoot
    return
}

if (-not $SkipAcquisition) {
    & (Join-Path $PSScriptRoot "setup-pilot.ps1") `
        -WorkspaceRoot $WorkspaceRoot `
        -SourceRepository $SourceRepository `
        -ExpectedCommit $ExpectedCommit `
        -OutputRoot (Join-Path $OutputRoot "acquisition")
}

if ($PrepareOnly) {
    Write-Host "PrepareOnly specified; stopping after acquisition." -ForegroundColor Yellow
    return
}

if (-not $SkipBuild) {
    & (Join-Path $PSScriptRoot "build-pilot.ps1") `
        -PilotRepoDir $pilotRepoDir `
        -OutputDir (Join-Path $OutputRoot "build") `
        -ExpectedCommit $ExpectedCommit
}

$extractionDir = Join-Path $OutputRoot "extraction"
Write-Host "=== Running Stage 1+2 extraction on MyMeetings ===" -ForegroundColor Cyan
dotnet run --project (Join-Path $repoRoot "src\PersistenceGraph.Cli") -c $Configuration --no-build -- `
    extract --project $pilotProject --case mymeetings-pilot --out $extractionDir
if ($LASTEXITCODE -ne 0) { throw "Pilot extraction failed with exit code $LASTEXITCODE" }

$graphsDir = Join-Path $OutputRoot "graphs"
Write-Host "=== Building Stage 3 weighted graphs ===" -ForegroundColor Cyan
& $PythonExecutable -m analysis.build_graphs --input $extractionDir --output $graphsDir --case mymeetings-pilot
if ($LASTEXITCODE -ne 0) { throw "Pilot graph construction failed with exit code $LASTEXITCODE" }

$partitionsDir = Join-Path $OutputRoot "partitions"
Write-Host "=== Running Stage 4 Leiden partitioning (seeds 1-10) ===" -ForegroundColor Cyan
& $PythonExecutable -m analysis.partition_graphs --input $graphsDir --output $partitionsDir --case mymeetings-pilot --seeds 1-10
if ($LASTEXITCODE -ne 0) { throw "Pilot Leiden partitioning failed with exit code $LASTEXITCODE" }

Write-Host "=== Running fresh-process reproducibility replay ===" -ForegroundColor Cyan
$replayDir = Join-Path $OutputRoot "reproducibility"
& $PythonExecutable -m analysis.partition_graphs --input $graphsDir --output $replayDir --case mymeetings-pilot --seeds 1-10
if ($LASTEXITCODE -ne 0) { throw "Pilot reproducibility replay failed with exit code $LASTEXITCODE" }

$inventoryDir = Join-Path $OutputRoot "inventory"
Write-Host "=== Building Table C9 pilot inventory ===" -ForegroundColor Cyan
& (Join-Path $PSScriptRoot "build-pilot-inventory.ps1") `
    -SourceRoot $pilotRepoDir `
    -ExtractionDir $extractionDir `
    -OutputDir $inventoryDir `
    -ExpectedCommit $ExpectedCommit `
    -PythonExecutable $PythonExecutable

Write-Host "Pilot run completed: $OutputRoot" -ForegroundColor Green
Write-Host "Next: scripts\prepare-pilot-review.ps1 -InventoryJson (Join-Path $inventoryDir 'pilot-inventory.json') -OutputDir (Join-Path $OutputRoot 'manual-review')" -ForegroundColor Yellow
