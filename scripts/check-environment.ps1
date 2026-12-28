<#
.SYNOPSIS
  Checks local environment prerequisites for PersistenceGraph (Stages 1-5).
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot

Write-Host "=== PersistenceGraph Environment Check ===" -ForegroundColor Cyan
Write-Host "OS: $([System.Environment]::OSVersion.VersionString)"
Write-Host "Repo: $repoRoot"

if (Get-Command dotnet -ErrorAction SilentlyContinue) {
    Write-Host "`n--- dotnet --list-sdks ---" -ForegroundColor Green
    dotnet --list-sdks
} else {
    Write-Warning "dotnet SDK not found on PATH."
}

if (Get-Command git -ErrorAction SilentlyContinue) {
    Write-Host "`n--- git --version ---" -ForegroundColor Green
    git --version
} else {
    Write-Warning "git not found on PATH."
}

$python = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe"
if (Test-Path $python) {
    Write-Host "`n--- analysis\.venv Python ---" -ForegroundColor Green
    & $python --version
    & $python (Join-Path $repoRoot "analysis\check_environment.py")
} else {
    Write-Warning "analysis\.venv\Scripts\python.exe not found."
}
