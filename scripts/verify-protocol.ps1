<#
.SYNOPSIS
  Validates protocol/*.json against implemented constants and prints the SHA-256 fingerprint.
#>
[CmdletBinding()]
param(
    [string]$ProtocolDir = "protocol",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

& $PythonExecutable -m analysis.verify_protocol --protocol-dir $ProtocolDir
if ($LASTEXITCODE -ne 0) { throw "Protocol validation failed with exit code $LASTEXITCODE" }
