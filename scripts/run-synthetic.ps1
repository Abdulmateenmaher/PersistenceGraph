<#
.SYNOPSIS
  Runs the complete synthetic PersistenceGraph pipeline (Stages 1-4) on Windows.

.DESCRIPTION
  From the repository root this script:
    1. restores, builds (-c Release) and tests the C# solution,
    2. runs the Python test suites with analysis\.venv,
    3. extracts the synthetic EF Core fixture,
    4. builds the weighted graphs (G0-G4 + Rule E replay),
    5. partitions all seven configurations with Leiden (seeds 1-10),
    6. replays the partitioning in a fresh Python process and verifies that the
       deterministic result files are byte-identical.

  All artifacts land in artifacts\manual\<yyyyMMdd_HHmmss>\. Existing output
  directories are never deleted or overwritten (the tools themselves refuse
  non-empty output directories; the timestamp makes collisions unlikely).

  Prerequisites (see docs\windows-powershell-guide.md):
    - .NET 10 SDK on PATH
    - analysis\.venv created with Python 3.12 and igraph==0.11.9 installed

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\run-synthetic.ps1
#>
[CmdletBinding()]
param(
    [string]$Seeds = "1-10"
)

$ErrorActionPreference = "Stop"

# Resolve the repository root as the parent of this script's folder, so the
# script is usable from any working directory.
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][scriptblock]$Action
    )
    Write-Host ""
    Write-Host "=== $Title ===" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "Step failed with exit code $LASTEXITCODE : $Title"
    }
}

# --- prerequisites -----------------------------------------------------------
if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    throw "dotnet was not found on PATH. Install the .NET 10 SDK first (dotnet --list-sdks)."
}
$python = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "analysis\.venv\Scripts\python.exe was not found. Create the venv first:`n  py -3.12 -m venv analysis\.venv`n  analysis\.venv\Scripts\python.exe -m pip install -r analysis\requirements.lock.txt"
}

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$runDir = Join-Path $repoRoot "artifacts\manual\$stamp"
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
Write-Host "PersistenceGraph synthetic pipeline"
Write-Host "Repository : $repoRoot"
Write-Host "Output dir : $runDir"
Write-Host "Seeds      : $Seeds"

# --- C# restore / build / test ------------------------------------------------
Invoke-Step "dotnet restore" {
    dotnet restore "PersistenceGraph.sln"
}
Invoke-Step "dotnet build (Release)" {
    dotnet build "PersistenceGraph.sln" -c Release --no-restore
}
Invoke-Step "dotnet test (Release)" {
    dotnet test "PersistenceGraph.sln" -c Release --no-build
}

# --- Python tests --------------------------------------------------------------
Invoke-Step "python -m unittest discover (analysis/tests)" {
    & $python -m unittest discover -s analysis/tests -v
}

# --- extraction (Stage 1+2) -----------------------------------------------------
Invoke-Step "extract synthetic EF Core fixture" {
    dotnet run --project "src\PersistenceGraph.Cli" -c Release --no-build -- `
        extract --project "tests\Fixtures\EfCore\EfCore.App\EfCore.App.csproj" `
        --case efcore --out (Join-Path $runDir "efcore")
}

# --- graphs (Stage 3) ------------------------------------------------------------
Invoke-Step "build weighted graphs (Stage 3)" {
    & $python -m analysis.build_graphs `
        --input (Join-Path $runDir "efcore") `
        --output (Join-Path $runDir "graphs") --case efcore
}

# --- partitions (Stage 4) + fresh-process replay --------------------------------
Invoke-Step "Leiden partitioning (Stage 4)" {
    & $python -m analysis.partition_graphs `
        --input (Join-Path $runDir "graphs") `
        --output (Join-Path $runDir "partitions") --case efcore --seeds $Seeds
}
Invoke-Step "Leiden replay in a fresh Python process" {
    & $python -m analysis.partition_graphs `
        --input (Join-Path $runDir "graphs") `
        --output (Join-Path $runDir "partitions-replay") --case efcore --seeds $Seeds
}
Invoke-Step "verify deterministic files are byte-identical across processes" {
    $deterministic = @(
        "memberships.csv", "communities.csv", "partition-summary.csv",
        "reproducibility-checks.json", "partition-manifest.json"
    )
    foreach ($file in $deterministic) {
        $first = (Get-FileHash (Join-Path $runDir "partitions\$file")).Hash
        $second = (Get-FileHash (Join-Path $runDir "partitions-replay\$file")).Hash
        if ($first -ne $second) {
            throw "Replay mismatch for ${file}: partitions differ between fresh processes."
        }
        Write-Host "  identical: $file"
    }
    Write-Host "  (run-ledger.csv and partition-diagnostics.jsonl may differ only in durations)"
}

Write-Host ""
Write-Host "Synthetic pipeline completed successfully." -ForegroundColor Green
Write-Host "Results: $runDir\partitions\partition-summary.csv"
Write-Host "Ledger : $runDir\partitions\run-ledger.csv"
