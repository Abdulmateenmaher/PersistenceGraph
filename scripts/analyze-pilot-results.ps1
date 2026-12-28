<#
.SYNOPSIS
  Runs Stage 5B scientific diagnostics on an existing Stage 5 pilot run without modifying original outputs.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RunId,
    [string]$ArtifactsRoot = "",
    [string]$OutputDir = "",
    [string]$ExampleFile = "MeetingMemberCommentLikeRepository.cs",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $ArtifactsRoot) { $ArtifactsRoot = Join-Path $repoRoot "artifacts\pilot\MyMeetings" }
$runDir = Join-Path $ArtifactsRoot $RunId
$extractionDir = Join-Path $runDir "extraction"
if (-not (Test-Path $extractionDir)) { throw "Extraction directory not found: $extractionDir" }
if (-not $OutputDir) { $OutputDir = Join-Path $runDir "diagnostics-stage5b" }
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

& $PythonExecutable -m analysis.analyze_pilot_results `
    --extraction $extractionDir `
    --output $OutputDir `
    --run-id $RunId `
    --example-file $ExampleFile
if ($LASTEXITCODE -ne 0) { throw "analyze_pilot_results failed with exit code $LASTEXITCODE" }
Write-Host "Diagnostics written to: $OutputDir" -ForegroundColor Green
