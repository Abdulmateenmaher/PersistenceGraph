<#
.SYNOPSIS
  Performs reproducible Release build verification of the pinned MyMeetings API project.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$PilotRepoDir,
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [string]$ExpectedCommit = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8",
    [string]$ProjectRelativePath = "src/API/CompanyName.MyMeetings.API/CompanyName.MyMeetings.API.csproj",
    [switch]$DisableNuGetAudit
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $PilotRepoDir)) { throw "Pilot repo not found: $PilotRepoDir" }
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

Push-Location $PilotRepoDir
try {
    $head = (git rev-parse HEAD).Trim()
    if ($head -ne $ExpectedCommit) {
        throw "Commit mismatch: found $head, expected $ExpectedCommit"
    }
    $projectPath = Join-Path $PilotRepoDir $ProjectRelativePath
    if (-not (Test-Path $projectPath)) {
        throw "Pilot project file not found: $projectPath"
    }

    dotnet --info | Set-Content -Path (Join-Path $OutputDir "dotnet-info.txt") -Encoding UTF8

    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    Write-Host "=== dotnet restore ===" -ForegroundColor Cyan
    if ($DisableNuGetAudit) {
        Write-Warning "NuGetAudit disabled for isolated static-analysis restore only (not for runtime/deployment)."
        dotnet restore $projectPath -p:NuGetAudit=false 2>&1 | Tee-Object -FilePath (Join-Path $OutputDir "restore.log")
    } else {
        dotnet restore $projectPath 2>&1 | Tee-Object -FilePath (Join-Path $OutputDir "restore.log")
    }
    if ($LASTEXITCODE -ne 0) { throw "Pilot restore failed with exit code $LASTEXITCODE" }

    Write-Host "=== dotnet build (Release #1) ===" -ForegroundColor Cyan
    dotnet build $projectPath -c Release --no-restore 2>&1 | Tee-Object -FilePath (Join-Path $OutputDir "build-1.log")
    if ($LASTEXITCODE -ne 0) { throw "Pilot build #1 failed with exit code $LASTEXITCODE" }

    Write-Host "=== dotnet build (Release #2 replay) ===" -ForegroundColor Cyan
    dotnet build $projectPath -c Release --no-restore 2>&1 | Tee-Object -FilePath (Join-Path $OutputDir "build-2.log")
    if ($LASTEXITCODE -ne 0) { throw "Pilot build #2 failed with exit code $LASTEXITCODE" }
    $sw.Stop()

    $summary = [ordered]@{
        commit = $head
        project = $ProjectRelativePath
        configuration = "Release"
        nuget_audit_disabled = [bool]$DisableNuGetAudit
        duration_seconds = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        completed_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        status = "SUCCEEDED"
    }
    $summary | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $OutputDir "build-summary.json") -Encoding UTF8
    Write-Host "Pilot build succeeded in $($summary.duration_seconds)s." -ForegroundColor Green
} finally {
    Pop-Location
}
