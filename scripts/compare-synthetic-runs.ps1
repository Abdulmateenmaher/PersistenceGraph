<#
.SYNOPSIS
  Compares two synthetic PersistenceGraph run directories (e.g., to inspect the 79 vs 82 call site difference).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$FirstRunDir,
    [Parameter(Mandatory = $true)][string]$SecondRunDir
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $FirstRunDir)) { throw "FirstRunDir does not exist: $FirstRunDir" }
if (-not (Test-Path $SecondRunDir)) { throw "SecondRunDir does not exist: $SecondRunDir" }

function Get-SiteSet {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return @() }
    Get-Content $Path | Where-Object { $_.Trim().Length -gt 0 } | ForEach-Object {
        ($_ | ConvertFrom-Json).siteid
    }
}

$callsA = Join-Path $FirstRunDir "efcore\calls.jsonl"
$callsB = Join-Path $SecondRunDir "efcore\calls.jsonl"
$setA = [System.Collections.Generic.HashSet[string]]::new([string[]](Get-SiteSet $callsA))
$setB = [System.Collections.Generic.HashSet[string]]::new([string[]](Get-SiteSet $callsB))

Write-Host "First  calls.jsonl sites: $($setA.Count)"
Write-Host "Second calls.jsonl sites: $($setB.Count)"

$added = @($setB | Where-Object { -not $setA.Contains($_) } | Sort-Object)
$removed = @($setA | Where-Object { -not $setB.Contains($_) } | Sort-Object)

Write-Host "Added in second   : $($added.Count)"
$added | ForEach-Object { Write-Host "  + $_" }
Write-Host "Removed in second : $($removed.Count)"
$removed | ForEach-Object { Write-Host "  - $_" }
