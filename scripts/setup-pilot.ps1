<#
.SYNOPSIS
  Safely acquires the pinned MyMeetings pilot repository outside PersistenceGraph.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
    [string]$SourceRepository = "https://github.com/kgrzybek/modular-monolith-with-ddd",
    [string]$ExpectedCommit = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8",
    [string]$OutputRoot = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$targetDir = Join-Path $WorkspaceRoot "modular-monolith-with-ddd"

# Refuse to clone inside the tracked PersistenceGraph repository.
$resolvedRepo = [System.IO.Path]::GetFullPath($repoRoot)
$resolvedTarget = [System.IO.Path]::GetFullPath($targetDir)
if ($resolvedTarget.StartsWith($resolvedRepo, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Pilot workspace must be outside the PersistenceGraph repository: $targetDir"
}

if (-not (Test-Path $WorkspaceRoot)) {
    New-Item -ItemType Directory -Force -Path $WorkspaceRoot | Out-Null
}

if (Test-Path $targetDir) {
    Write-Host "Existing checkout found at $targetDir. Checking status..." -ForegroundColor Yellow
    Push-Location $targetDir
    try {
        $dirty = git status --porcelain
        if ($LASTEXITCODE -ne 0) { throw "git status failed in $targetDir" }
        if ($dirty) {
            throw "Existing checkout has local modifications. Preserving it without changes: $targetDir"
        }
        $head = (git rev-parse HEAD).Trim()
        if ($head -ne $ExpectedCommit) {
            throw "Existing checkout commit ($head) does not match expected commit ($ExpectedCommit). Preserving it."
        }
        Write-Host "Verified existing checkout at commit $head" -ForegroundColor Green
    } finally {
        Pop-Location
    }
} else {
    Write-Host "Cloning $SourceRepository into $targetDir..." -ForegroundColor Cyan
    git clone $SourceRepository $targetDir
    if ($LASTEXITCODE -ne 0) { throw "git clone failed." }
    Push-Location $targetDir
    try {
        git checkout $ExpectedCommit
        if ($LASTEXITCODE -ne 0) { throw "git checkout $ExpectedCommit failed." }
        $head = (git rev-parse HEAD).Trim()
        if ($head -ne $ExpectedCommit) {
            throw "Checked-out commit ($head) does not match expected commit ($ExpectedCommit)."
        }
        Write-Host "Checked out exact pilot commit: $head" -ForegroundColor Green
    } finally {
        Pop-Location
    }
}

if ($OutputRoot) {
    New-Item -ItemType Directory -Force -Path $OutputRoot | Out-Null
    $meta = [ordered]@{
        repository = $SourceRepository
        expected_commit = $ExpectedCommit
        verified_commit = $ExpectedCommit
        build_project = "src/API/CompanyName.MyMeetings.API/CompanyName.MyMeetings.API.csproj"
        acquired_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        status = "VERIFIED"
    }
    $meta | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $OutputRoot "acquisition-metadata.json") -Encoding UTF8
}
