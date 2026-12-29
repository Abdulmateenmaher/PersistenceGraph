<#
.SYNOPSIS
  Reconciles completed pilot human annotations against automated extraction (Stage 5, Phase H).

.DESCRIPTION
  Requires the manual review to validate in Completed mode. The completed review is
  archived (with SHA-256 fingerprints) before comparison and is never modified.
  Comparison is blocked unless -ApproveMatchingRules is supplied, reflecting
  that the matching criteria require an explicit researcher decision.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\reconcile-pilot-review.ps1 `
      -RunId "20261228_122615" `
      -ExtractionDir "artifacts\pilot\MyMeetings\20261228_122615\extraction" -ApproveMatchingRules
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RunId,
    [Parameter(Mandatory = $true)][string]$ExtractionDir,
    [string]$ManualReviewDir = "",
    [string]$OutputDir = "",
    [string]$ArtifactsRoot = "",
    [int]$LineTolerance = 3,
    [switch]$ApproveMatchingRules,
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }
if (-not $ArtifactsRoot) { $ArtifactsRoot = Join-Path $repoRoot "artifacts\pilot\MyMeetings" }
if (-not $ManualReviewDir) { $ManualReviewDir = Join-Path (Join-Path $ArtifactsRoot $RunId) "manual-review" }
if (-not $OutputDir) { $OutputDir = Join-Path (Join-Path $ArtifactsRoot $RunId) "reconciliation" }

$argsList = @(
    "-m", "analysis.reconcile_pilot_review",
    "--manual-review-dir", $ManualReviewDir,
    "--extraction-dir", $ExtractionDir,
    "--output-dir", $OutputDir,
    "--line-tolerance", $LineTolerance
)
if ($ApproveMatchingRules) { $argsList += @("--approve-matching-rules") }

& $PythonExecutable @argsList
if ($LASTEXITCODE -ne 0) { throw "reconcile_pilot_review failed with exit code $LASTEXITCODE" }
