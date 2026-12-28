<#
.SYNOPSIS
  Calculates the Table C9 independent sample cap from a completed pilot-timing-form.csv.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$TimingCsv,
    [double]$BudgetMinutes = 900,
    [Nullable[int]]$Cells = $null,
    [string]$OutputJson = "",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

$argsList = @("-m", "analysis.calculate_pilot_workload", "--timing", $TimingCsv, "--budget", $BudgetMinutes)
if ($null -ne $Cells) { $argsList += @("--cells", $Cells) }
if ($OutputJson) { $argsList += @("--output", $OutputJson) }

& $PythonExecutable @argsList
if ($LASTEXITCODE -ne 0) { throw "calculate_pilot_workload failed with exit code $LASTEXITCODE" }
