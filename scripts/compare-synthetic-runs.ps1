<#
.SYNOPSIS
  Compares two synthetic PersistenceGraph run directories using STABLE source
  evidence (not sequential site identifiers).

.DESCRIPTION
  Compares the ``calls.jsonl`` extraction of two runs (e.g. the 79 vs 82 call
  site discrepancy). For every call site the stable evidence recorded is:
    relative source file, source span, caller, target, method, operation kind
    (call kind), dispatch, and the pinned repository revision (manifest Commit).

  Sequential ``site-NNNN`` identifiers are only reported for reference; the
  comparison itself is driven by the stable evidence so that a renumbered run
  does not masquerade as a real change. Runs may also be compared with the
  ``-BySiteId`` switch to reproduce the original site-id-only diff.

  Usage:
    powershell -ExecutionPolicy Bypass -File scripts\compare-synthetic-runs.ps1 `
        -FirstRunDir "artifacts\manual\20261228_082541" `
        -SecondRunDir "artifacts\manual\20261228_094613"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$FirstRunDir,
    [Parameter(Mandatory = $true)][string]$SecondRunDir,
    [switch]$BySiteId
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $FirstRunDir)) { throw "FirstRunDir does not exist: $FirstRunDir" }
if (-not (Test-Path $SecondRunDir)) { throw "SecondRunDir does not exist: $SecondRunDir" }

function Get-CallSites {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return @() }
    Get-Content $Path | Where-Object { $_.Trim().Length -gt 0 } | ForEach-Object {
        $_ | ConvertFrom-Json
    }
}

function Get-Commit {
    param([string]$RunDir)
    $manifest = Join-Path $RunDir "efcore\manifest.json"
    if (-not (Test-Path $manifest)) { $manifest = Join-Path $RunDir "manifest.json" }
    if (-not (Test-Path $manifest)) { return "UNKNOWN" }
    try {
        (Get-Content $manifest -Raw | ConvertFrom-Json).Commit
    } catch {
        "UNKNOWN"
    }
}

function Get-StableKey {
    param($Site)
    # Stable evidence: file, span, caller, target, method, kind, dispatch.
    # Site id is deliberately excluded so renumbering does not count as a change.
    "$($Site.File)|$($Site.Span)|$($Site.Caller)|$($Site.Target)|$($Site.Method)|$($Site.CallKind)|$($Site.Dispatch)"
}

$callsA = Get-CallSites (Join-Path $FirstRunDir "efcore\calls.jsonl")
$callsB = Get-CallSites (Join-Path $SecondRunDir "efcore\calls.jsonl")

$commitA = Get-Commit $FirstRunDir
$commitB = Get-Commit $SecondRunDir
Write-Host "Repository revision (manifest Commit):"
Write-Host "  First  : $commitA"
Write-Host "  Second : $commitB"
if ($commitA -ne $commitB) {
    Write-Host "  WARNING: repository revisions differ; the comparison may not be meaningful." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "First  calls.jsonl sites: $($callsA.Count)"
Write-Host "Second calls.jsonl sites: $($callsB.Count)"

if ($BySiteId) {
    $setA = [System.Collections.Generic.HashSet[string]]::new([string[]]($callsA | ForEach-Object { $_.siteid }))
    $setB = [System.Collections.Generic.HashSet[string]]::new([string[]]($callsB | ForEach-Object { $_.siteid }))
    $added = @($setB | Where-Object { -not $setA.Contains($_) } | Sort-Object)
    $removed = @($setA | Where-Object { -not $setB.Contains($_) } | Sort-Object)
    Write-Host "Added in second   : $($added.Count)"
    $added | ForEach-Object { Write-Host "  + $_" }
    Write-Host "Removed in second : $($removed.Count)"
    $removed | ForEach-Object { Write-Host "  - $_" }
    return
}

# Stable-evidence comparison.
$mapA = @{}
foreach ($s in $callsA) { $mapA[$s.siteid] = $s }
$mapB = @{}
foreach ($s in $callsB) { $mapB[$s.siteid] = $s }

$keySetA = [System.Collections.Generic.HashSet[string]]::new()
foreach ($s in $callsA) { [void]$keySetA.Add((Get-StableKey $s)) }
$keySetB = [System.Collections.Generic.HashSet[string]]::new()
foreach ($s in $callsB) { [void]$keySetB.Add((Get-StableKey $s)) }

$addedKeys = @($keySetB | Where-Object { -not $keySetA.Contains($_) } | Sort-Object)
$removedKeys = @($keySetA | Where-Object { -not $keySetB.Contains($_) } | Sort-Object)

Write-Host ""
Write-Host "Stable-evidence comparison (site ids excluded):"
Write-Host "Added in second   : $($addedKeys.Count)"
foreach ($k in $addedKeys) { Write-Host "  + $k" }
Write-Host "Removed in second : $($removedKeys.Count)"
foreach ($k in $removedKeys) { Write-Host "  - $k" }

# Also report site-id-only deltas for reference, clearly labelled.
$setA = [System.Collections.Generic.HashSet[string]]::new([string[]]($callsA | ForEach-Object { $_.siteid }))
$setB = [System.Collections.Generic.HashSet[string]]::new([string[]]($callsB | ForEach-Object { $_.siteid }))
$addedIds = @($setB | Where-Object { -not $setA.Contains($_) } | Sort-Object)
$removedIds = @($setA | Where-Object { -not $setB.Contains($_) } | Sort-Object)
Write-Host ""
Write-Host "Site-id-only delta (reference only, not the comparison basis):"
Write-Host "Added site ids   : $($addedIds.Count)"
$addedIds | ForEach-Object { Write-Host "  + $_" }
Write-Host "Removed site ids : $($removedIds.Count)"
$removedIds | ForEach-Object { Write-Host "  - $_" }

# Full stable evidence for any site id present in one run but not the other.
Write-Host ""
Write-Host "Full stable evidence for site-id-only differences:"
foreach ($id in $addedIds) {
    $s = $mapB[$id]
    if ($s) {
        Write-Host "  + $id  File=$($s.File) Span=$($s.Span) Caller=$($s.Caller) Target=$($s.Target) Method=$($s.Method) Kind=$($s.CallKind) Dispatch=$($s.Dispatch) Line=$($s.Line)"
    }
}
foreach ($id in $removedIds) {
    $s = $mapA[$id]
    if ($s) {
        Write-Host "  - $id  File=$($s.File) Span=$($s.Span) Caller=$($s.Caller) Target=$($s.Target) Method=$($s.Method) Kind=$($s.CallKind) Dispatch=$($s.Dispatch) Line=$($s.Line)"
    }
}
