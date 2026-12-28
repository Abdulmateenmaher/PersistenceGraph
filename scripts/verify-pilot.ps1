<#
.SYNOPSIS
  Verifies expected output files from a Stage 5 MyMeetings pilot run.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RunDir
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $RunDir)) { throw "Run directory does not exist: $RunDir" }

$required = @(
    "extraction\classes.jsonl",
    "extraction\calls.jsonl",
    "extraction\unresolved.jsonl",
    "extraction\manifest.json",
    "extraction\contexts.jsonl",
    "extraction\entities.jsonl",
    "extraction\operations.jsonl",
    "extraction\writers-E.csv",
    "extraction\writers-T.csv",
    "graphs\graph-manifest.json",
    "partitions\memberships.csv",
    "partitions\partition-manifest.json"
)

$missing = @()
foreach ($rel in $required) {
    $full = Join-Path $RunDir $rel
    if (-not (Test-Path $full)) {
        $missing += $rel
    } else {
        Write-Host "  OK: $rel" -ForegroundColor Green
    }
}

if ($missing.Count -gt 0) {
    throw "Missing required pilot output files:`n  - $($missing -join "`n  - ")"
}

$replay = Join-Path $RunDir "reproducibility\memberships.csv"
$primary = Join-Path $RunDir "partitions\memberships.csv"
if (Test-Path $replay) {
    $h1 = (Get-FileHash $primary).Hash
    $h2 = (Get-FileHash $replay).Hash
    if ($h1 -ne $h2) {
        throw "Reproducibility mismatch: partitions\memberships.csv differs from reproducibility\memberships.csv"
    }
    Write-Host "  OK: fresh-process memberships.csv hash identical" -ForegroundColor Green
}

Write-Host "Pilot verification passed." -ForegroundColor Green
