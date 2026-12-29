<#
.SYNOPSIS
  Single guided entry point for completing the remaining Stage 5 work.

.DESCRIPTION
  One coordinated PowerShell workflow for the remaining Stage 5 tasks. It reuses the
  existing scripts and Python modules and never duplicates business rules.

  Modes:
    Preflight  - Non-destructive prerequisite check (tools, run dir, source commit,
                 artifacts, review package structure, remaining review count).
    Review     - Validate the review package structure and list remaining files to review.
    Validate   - Validate the manual review / timing CSV forms (StructureOnly or Completed).
    Workload   - Compute the Table C9 workload from the timing form.
    Readiness  - Generate the Stage 5 readiness report (JSON + Markdown).
    Guided     - Interactive step-by-step human review workflow (one file at a time,
                 with a real timer, VS Code launch, pause/resume, safe writes, then
                 validation, workload and readiness).

  The Guided mode never reads or classifies the selected source files for the
  researcher, never offers AI-generated operation classifications, never uses
  automated extractor predictions to populate annotations, and never starts a timer
  before the researcher confirms readiness. All human annotations remain the
  researcher's own work.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
      -Mode Preflight -RunId "20261228_122615" -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
      -Mode Guided -RunId "20261228_122615" -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
      -Mode Readiness -RunId "20261228_122615"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Preflight", "Review", "Validate", "Workload", "Readiness", "Guided")]
    [string]$Mode,

    [Parameter(Mandatory = $true)][string]$RunId,

    [string]$SourceRoot = "",

    [string]$ManualReviewDir = "",

    [string]$PythonExecutable = "",

    [string]$ArtifactsRoot = "",

    [double]$BudgetMinutes = 900,

    [Nullable[int]]$Cells = $null,

    [ValidateSet("StructureOnly", "Completed")]
    [string]$ValidateMode = "Completed",

    [switch]$DisableNuGetAudit,

    [string]$OutputDir = ""
)

$ErrorActionPreference = "Stop"

$script:RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $script:RepoRoot "analysis\.venv\Scripts\python.exe" }
if (-not $ArtifactsRoot) { $ArtifactsRoot = Join-Path $script:RepoRoot "artifacts\pilot\MyMeetings" }
if (-not $ManualReviewDir) { $ManualReviewDir = Join-Path (Join-Path $ArtifactsRoot $RunId) "manual-review" }
if (-not $OutputDir) { $OutputDir = Join-Path (Join-Path $ArtifactsRoot $RunId) "stage5-output" }
$script:ExpectedCommit = "91c8ef24b4cb6ef558c95d8267fa07d68c7059f8"
$script:RunDir = Join-Path $ArtifactsRoot $RunId

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "=== $Message ===" -ForegroundColor Cyan
}

function Fail([string]$Message) {
    Write-Host "ERROR: $Message" -ForegroundColor Red
    throw $Message
}

function Invoke-Python([string[]]$Arguments) {
    & $PythonExecutable @Arguments
    if ($LASTEXITCODE -ne 0) { Fail "Python command failed (exit $LASTEXITCODE): $($Arguments -join ' ')" }
}

function Verify-ReadinessOutput([string]$OutputDir) {
    $jsonPath = Join-Path $OutputDir "stage5-readiness.json"
    $mdPath = Join-Path $OutputDir "stage5-readiness.md"
    $missing = @()
    if (-not (Test-Path -LiteralPath $jsonPath -PathType Leaf)) { $missing += $jsonPath }
    if (-not (Test-Path -LiteralPath $mdPath -PathType Leaf)) { $missing += $mdPath }
    if ($missing.Count -gt 0) {
        Fail "Stage 5 readiness report files were not generated: $($missing -join ', ')"
    }
    Write-Host "  readiness report verified: $jsonPath, $mdPath" -ForegroundColor Green
}

function Test-Tools {
    Write-Step "Checking required tools"
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Fail "git was not found on PATH." }
    Write-Host "  git      : $((git --version) -join ' ')" -ForegroundColor Green
    if (Get-Command dotnet -ErrorAction SilentlyContinue) {
        Write-Host "  dotnet   : $((dotnet --version) -join ' ')" -ForegroundColor Green
    } else {
        Write-Warning "  dotnet   : not found on PATH (only needed to re-run extraction, not for review)."
    }
    if (-not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
        Fail "Python executable not found: $PythonExecutable. Create the analysis venv or pass -PythonExecutable."
    }
    & $PythonExecutable --version | ForEach-Object { Write-Host "  python   : $_" -ForegroundColor Green }
}

function Resolve-SourceRoot {
    param([string]$Prompted)
    if ($Prompted) { return $Prompted }
    $default = Join-Path $script:RepoRoot "..\modular-monolith-with-ddd"
    Write-Host "No -SourceRoot supplied." -ForegroundColor Yellow
    $answer = Read-Host "Enter the pinned MyMeetings source root (or press Enter to accept default: $default)"
    if ($answer) { return $answer }
    return $default
}

function Test-SourceCommit([string]$SourceRoot) {
    Write-Step "Verifying pinned source commit and cleanliness"
    if (-not (Test-Path -LiteralPath $SourceRoot -PathType Container)) {
        Fail "Source root does not exist: $SourceRoot"
    }
    Push-Location $SourceRoot
    try {
        $head = git rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $head -ne $script:ExpectedCommit) {
            Fail "Cannot verify source commit: found $head, expected $script:ExpectedCommit"
        }
        $dirty = @(git --no-optional-locks status --porcelain)
        if ($LASTEXITCODE -ne 0 -or $dirty.Count -gt 0) {
            Fail "Cannot confirm a clean source checkout. Preserve changes and use the pinned clean checkout."
        }
        Write-Host "  commit   : $head" -ForegroundColor Green
        Write-Host "  clean    : $($dirty.Count -eq 0)" -ForegroundColor Green
    } finally {
        Pop-Location
    }
}

function Test-RunArtifacts {
    Write-Step "Verifying required pilot artifacts"
    if (-not (Test-Path -LiteralPath $script:RunDir -PathType Container)) {
        Fail "Pilot run directory not found: $script:RunDir. Run scripts\run-pilot.ps1 first."
    }
    & (Join-Path $PSScriptRoot "verify-pilot.ps1") -RunDir $script:RunDir
}

function Test-ReviewPackage {
    Write-Step "Validating manual review package structure"
    if (-not (Test-Path -LiteralPath $ManualReviewDir -PathType Container)) {
        Fail "Manual review package not found: $ManualReviewDir. Run scripts\prepare-pilot-review.ps1 first."
    }
    Invoke-Python @("-m", "analysis.validate_pilot_review", "--manual-review-dir", $ManualReviewDir, "--mode", "StructureOnly") | Out-Null
    Write-Host "  StructureOnly validation passed." -ForegroundColor Green
}

function Get-SelectedFiles {
    $selectedCsv = Join-Path $ManualReviewDir "pilot-selected-files.csv"
    if (-not (Test-Path $selectedCsv)) { Fail "Missing pilot-selected-files.csv: $selectedCsv" }
    return @(Import-Csv -Encoding UTF8 -LiteralPath $selectedCsv)
}

function Get-TimingRow([string]$FileId) {
    $timingCsv = Join-Path $ManualReviewDir "pilot-timing-form.csv"
    if (-not (Test-Path $timingCsv)) { return $null }
    $row = @(Import-Csv -Encoding UTF8 -LiteralPath $timingCsv | Where-Object { $_.file_id -eq $FileId })
    if ($row.Count -eq 0) { return $null }
    return $row[0]
}

function Test-FileCompleted([string]$FileId) {
    $row = Get-TimingRow -FileId $FileId
    if (-not $row) { return $false }
    $finish = ($row.finish_time -as [string])
    $active = ($row.active_review_minutes -as [string])
    return (-not [string]::IsNullOrWhiteSpace($finish)) -and (-not [string]::IsNullOrWhiteSpace($active))
}

function Get-RemainingFiles {
    $remaining = @()
    foreach ($file in Get-SelectedFiles) {
        if (-not (Test-FileCompleted -FileId $file.file_id)) { $remaining += $file }
    }
    return $remaining
}

function Backup-ManualReview {
    Write-Step "Creating timestamped backup before changes"
    $backupDir = Join-Path $ManualReviewDir ".backups"
    New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd_HHmmss_fffffff"
    $target = Join-Path $backupDir $stamp
    New-Item -ItemType Directory -Path $target | Out-Null
    Get-ChildItem -LiteralPath $ManualReviewDir -File -Force |
        ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $target }
    Write-Host "  backup   : $target" -ForegroundColor Green
}

function Open-InVsCode([string]$AbsolutePath) {
    if (Get-Command code -ErrorAction SilentlyContinue) {
        Write-Host "  opening  : $AbsolutePath in VS Code" -ForegroundColor Green
        try {
            Start-Process code -ArgumentList @("`"$AbsolutePath`"") -PassThru | Out-Null
        } catch {
            Fail "Could not launch VS Code. Timer will pause. Check the editor and resume Guided."
        }
    } else {
        Fail "VS Code ('code') not found on PATH. Timer will pause. Check the editor and resume Guided."
    }
}

function Get-SuggestedOperationCount([string]$FileId) {
    $reviewCsv = Join-Path $ManualReviewDir "pilot-review-form.csv"
    if (-not (Test-Path $reviewCsv)) { return 0 }
    $count = @(Import-Csv -Encoding UTF8 -LiteralPath $reviewCsv |
        Where-Object { $_.file_id -eq $FileId -and -not [string]::IsNullOrWhiteSpace($_.operation_family) }).Count
    return $count
}

function Get-NegativeIndicator([string]$FileId) {
    $reviewCsv = Join-Path $ManualReviewDir "pilot-review-form.csv"
    if (-not (Test-Path $reviewCsv)) { Fail "Missing review CSV." }
    $neg = @(Import-Csv -Encoding UTF8 -LiteralPath $reviewCsv |
        Where-Object { $_.file_id -eq $FileId -and ($_.explicit_negative_file.Trim() -in @("true","1","yes","y","t")) }).Count
    if ($neg -gt 0) { return "true" }
    return "false"
}

# ============================================================================
# Mode: Preflight
# ============================================================================
if ($Mode -eq "Preflight") {
    Write-Host "=== PersistenceGraph Stage 5 -- Preflight ===" -ForegroundColor Cyan
    Test-Tools

    Write-Step "Verifying selected pilot run directory"
    if (-not (Test-Path -LiteralPath $script:RunDir -PathType Container)) {
        Fail "Pilot run directory not found: $script:RunDir (expected after scripts\run-pilot.ps1)."
    } else {
        Write-Host "  run dir  : $script:RunDir" -ForegroundColor Green
    }

    $resolvedSource = Resolve-SourceRoot -Prompted $SourceRoot
    Test-SourceCommit -SourceRoot $resolvedSource

    if (Test-Path -LiteralPath $script:RunDir -PathType Container) {
        Test-RunArtifacts
    }

    if (Test-Path -LiteralPath $ManualReviewDir -PathType Container) {
        Test-ReviewPackage
        $remaining = @(Get-RemainingFiles)
        Write-Step "Remaining review count"
        Write-Host "  remaining files to review: $($remaining.Count)" -ForegroundColor Green
    } else {
        Fail "Manual review package not found: $ManualReviewDir"
    }

    Write-Host ""
    Write-Host "Preflight complete. No files were modified." -ForegroundColor Green
    Write-Host "Next: run with -Mode Guided to complete the review, or -Mode Readiness to check status." -ForegroundColor Yellow
    exit 0
}

# ============================================================================
# Mode: Review
# ============================================================================
if ($Mode -eq "Review") {
    Test-Tools
    Test-ReviewPackage
    $remaining = @(Get-RemainingFiles)
    Write-Step "Files remaining for manual review"
    if ($remaining.Count -eq 0) {
        Write-Host "  All selected files already have a recorded timing." -ForegroundColor Green
    } else {
        $i = 1
        foreach ($file in $remaining) {
            Write-Host ("  {0,2}. [Group {1}] {2}  ({3})" -f $i, $file.group, $file.relative_path, $file.file_id) -ForegroundColor Green
            $i++
        }
        Write-Host ""
        Write-Host "Open each file under the MyMeetings source root and annotate it in pilot-review-form.csv." -ForegroundColor Yellow
        Write-Host "Use -Mode Guided for a timer-guided, step-by-step review." -ForegroundColor Yellow
    }
    exit 0
}

# ============================================================================
# Mode: Validate
# ============================================================================
if ($Mode -eq "Validate") {
    Test-Tools
    & (Join-Path $PSScriptRoot "Validate-PilotReviewCsvs.ps1") `
        -ManualReviewDir $ManualReviewDir -Mode $ValidateMode -PythonExecutable $PythonExecutable
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    exit 0
}

# ============================================================================
# Mode: Workload
# ============================================================================
if ($Mode -eq "Workload") {
    Test-Tools
    $timingCsv = Join-Path $ManualReviewDir "pilot-timing-form.csv"
    if (-not (Test-Path $timingCsv)) { Fail "Missing pilot-timing-form.csv: $timingCsv" }
    $wlArgs = @("-m", "analysis.calculate_pilot_workload", "--timing", $timingCsv, "--budget", $BudgetMinutes)
    if ($null -ne $Cells) { $wlArgs += @("--cells", $Cells) }
    Invoke-Python $wlArgs
    exit 0
}

# ============================================================================
# Mode: Readiness
# ============================================================================
if ($Mode -eq "Readiness") {
    Test-Tools
    $readinessArgs = @(
        "-m", "analysis.check_stage5_readiness",
        "--run-id", $RunId,
        "--run-dir", $script:RunDir,
        "--manual-review-dir", $ManualReviewDir,
        "--protocol-dir", (Join-Path $script:RepoRoot "protocol"),
        "--output-json", (Join-Path $OutputDir "stage5-readiness.json"),
        "--output-md", (Join-Path $OutputDir "stage5-readiness.md")
    )
    $disclosure = Join-Path $ManualReviewDir "pilot-review-disclosure.md"
    if (Test-Path $disclosure) {
        $readinessArgs += @("--disclosure", $disclosure)
    }
    $reconDir = Join-Path $script:RunDir "reconciliation"
    if (-not (Test-Path -LiteralPath $reconDir)) { $reconDir = Join-Path $ManualReviewDir "reconciliation" }
    if (Test-Path $reconDir) {
        $readinessArgs += @("--reconciliation-dir", $reconDir)
    }
    Invoke-Python $readinessArgs
    Verify-ReadinessOutput $OutputDir
    Write-Host "Readiness report generated and verified: $OutputDir" -ForegroundColor Green
    Write-Host "NOTE: report generation succeeded; Stage 5 overall status may still be PENDING or INCOMPLETE." -ForegroundColor Yellow
    exit 0
}

# ============================================================================
# Mode: Guided
# ============================================================================
if ($Mode -eq "Guided") {
    Write-Host "=== PersistenceGraph Stage 5 -- Guided Review ===" -ForegroundColor Cyan
    Write-Host "Run ID        : $RunId"
    Write-Host "Manual review : $ManualReviewDir"
    Write-Host "NOTE: You are the sole annotator. This workflow never reads or classifies the" -ForegroundColor Yellow
    Write-Host "      source files for you and never uses automated predictions as labels." -ForegroundColor Yellow

    Test-Tools

    Write-Step "Verifying selected pilot run directory"
    if (-not (Test-Path -LiteralPath $script:RunDir -PathType Container)) {
        Fail "Pilot run directory not found: $script:RunDir. Run scripts\run-pilot.ps1 first."
    }
    Test-RunArtifacts

    $resolvedSource = Resolve-SourceRoot -Prompted $SourceRoot
    Test-SourceCommit -SourceRoot $resolvedSource

    Test-ReviewPackage

    # Detect already completed reviews and preserve human annotations.
    Backup-ManualReview

    $remaining = @(Get-RemainingFiles)
    Write-Step "Remaining review count"
    Write-Host "  files remaining: $($remaining.Count)" -ForegroundColor Green
    if ($remaining.Count -eq 0) {
        Write-Host "  All selected files already have a recorded timing." -ForegroundColor Green
    }

    $timer = Join-Path $PSScriptRoot "Start-PilotReviewTimer.ps1"
    $timerArgs = @{ ManualReviewDir = $ManualReviewDir; PythonExecutable = $PythonExecutable }
    $state = (& $timer @timerArgs -Action Status | Out-String | ConvertFrom-Json).state
    if ($state.status -ne "idle" -and $state.run_id -ne $RunId) { Fail "Timer belongs to another run." }
    $timerActive = $state.status -in @("running", "paused")
    if ($timerActive) {
        $current = @($remaining | Where-Object { $_.file_id -eq $state.file_id })
        if ($current.Count -ne 1 -or $current[0].relative_path -ne $state.relative_path -or $current[0].group -ne $state.group) {
            Fail "Timer state is active for a different file or path. Check timer status."
        }
        if ($state.status -eq "running") {
            & $timer @timerArgs -Action Pause | Out-Null
            Write-Warning "Interrupted running timer paused. Check for unmeasured downtime before resuming."
            $state.status = "paused"
        }
        $remaining = $current + @($remaining | Where-Object { $_.file_id -ne $state.file_id })
    }

    $totalRemaining = $remaining.Count
    $completed = 0
    $skippedIds = @()
    $position = 0
    foreach ($file in $remaining) {
        $position++
        Write-Step ("Review file {0} of {1}: {2}" -f $position, $totalRemaining, $file.relative_path)
        Write-Host "  file_id : $($file.file_id)"
        Write-Host "  group   : $($file.group)"

        $absolute = Join-Path $resolvedSource ($file.relative_path -replace '/', '\')
        Write-Host "  path    : $absolute"

        if (-not (Test-Path -LiteralPath $absolute -PathType Leaf)) { Fail "Source file missing: $absolute" }
        $answer = Read-Host "Ready to start or resume reviewing this file? (y/n)"
        if ($answer -notin @("y", "yes")) {
            $skippedIds += $file.file_id
            if ($state.status -eq "paused") { Write-Host "Review remains paused."; break }
            Write-Host "  Skipping this file for now. NOT marked completed." -ForegroundColor Yellow
            continue
        }

        if ($state.status -eq "finished") {
            if (-not (Test-FileCompleted $state.file_id)) { Fail "Previous timing not saved. Check timer status." }
            & $timer @timerArgs -Action Reset | Out-Null
            $state.status = "idle"
        }
        if ($state.status -eq "paused") {
            & $timer @timerArgs -Action Resume | Out-Null
        } else {
            & $timer @timerArgs -Action Start -RunId $RunId -FileId $file.file_id -RelativePath $file.relative_path -Group $file.group | Out-Null
        }
        $paused = $false
        try {
            Open-InVsCode -AbsolutePath $absolute
            while ($true) {
                $action = Read-Host "Enter pause, resume, stop (save for later), or done after annotation"
                if ($action -eq "done") { break }
                if ($action -eq "stop" -or $null -eq $action) { return }
                if ($action -eq "pause" -and -not $paused) {
                    & $timer @timerArgs -Action Pause | Out-Null
                    $paused = $true
                    Write-Host "  Timer paused."
                } elseif ($action -eq "resume" -and $paused) {
                    & $timer @timerArgs -Action Resume | Out-Null
                    $paused = $false
                    Write-Host "  Timer resumed."
                } else { Write-Warning "Invalid command for the current timer state." }
            }
        } finally {
            if (-not $paused) { & $timer @timerArgs -Action Pause | Out-Null }
        }

        $annot = Read-Host "Have you saved your annotations for this file in pilot-review-form.csv? (y/n)"
        if ($annot -notin @("y", "yes")) {
            Write-Host "  Timer paused. Re-run Guided to resume."
            $skippedIds += $file.file_id
            break
        }
        Invoke-Python @("-m", "analysis.validate_pilot_review", "--manual-review-dir", $ManualReviewDir,
                        "--mode", "StructureOnly", "--annotation-file-id", $file.file_id)
        $suggested = Get-SuggestedOperationCount -FileId $file.file_id
        $neg = Get-NegativeIndicator -FileId $file.file_id
        $opsAnswer = Read-Host "Number of operations identified for this file (suggested: $suggested)"
        if ([string]::IsNullOrWhiteSpace($opsAnswer)) { $opsAnswer = $suggested }

        if ("$opsAnswer" -ne "$suggested" -or ($suggested -eq 0 -and $neg -ne "true")) {
            Fail "Operation count or explicit negative decision missing or inconsistent. Timer paused."
        }
        & (Join-Path $PSScriptRoot "Start-PilotReviewTimer.ps1") `
            -Action Finish -ManualReviewDir $ManualReviewDir `
            -FileId $file.file_id -IdentifiedOperations $opsAnswer -NegativeFileIndicator $neg `
            -PythonExecutable $PythonExecutable
        Write-Host "  Timing recorded for $($file.file_id)." -ForegroundColor Green

        # Verify the saved record.
        Invoke-Python @("-m", "analysis.validate_pilot_review", "--manual-review-dir", $ManualReviewDir, "--mode", "StructureOnly") | Out-Null
        Write-Host "  Saved records verified (structure)." -ForegroundColor Green
        $state = (& $timer @timerArgs -Action Status | Out-String | ConvertFrom-Json).state
        $completed++
    }

    Write-Step "Review session summary"
    Write-Host ("  files offered this session : {0}" -f $position) -ForegroundColor Green
    Write-Host ("  completed                  : {0}" -f $completed) -ForegroundColor Green
    $skippedNote = ""
    if ($skippedIds.Count -gt 0) { $skippedNote = " - " + ($skippedIds -join ", ") }
    Write-Host ("  skipped (not completed)    : {0}{1}" -f $skippedIds.Count, $skippedNote) -ForegroundColor Yellow
    if (@(Get-RemainingFiles).Count -gt 0) {
        Write-Host "Review pending. Re-run Guided to continue skipped files."
        return
    }
    Write-Step "Running completed-mode validation"
    Invoke-Python @("-m", "analysis.validate_pilot_review", "--manual-review-dir", $ManualReviewDir, "--mode", "Completed")

    Write-Step "Calculating permitted workload statistics"
    $timingCsv = Join-Path $ManualReviewDir "pilot-timing-form.csv"
    Invoke-Python @("-m", "analysis.calculate_pilot_workload", "--timing", $timingCsv, "--budget", $BudgetMinutes)

    Write-Step "Generating Stage 5 readiness summary"
    & $PSCommandPath -Mode Readiness -RunId $RunId -ArtifactsRoot $ArtifactsRoot -ManualReviewDir $ManualReviewDir -PythonExecutable $PythonExecutable -OutputDir $OutputDir
    if ($LASTEXITCODE -ne 0) { Fail "Readiness generation failed." }
    Verify-ReadinessOutput $OutputDir

    Write-Host ""
    Write-Host "Guided review workflow complete. Review package: $ManualReviewDir" -ForegroundColor Green
    Write-Host "Readiness report: $OutputDir" -ForegroundColor Green
    Write-Host "Remaining researcher responsibilities: protocol approval, G0/Attach/Group 2 decisions," -ForegroundColor Yellow
    Write-Host "Jellyfin k determination, and explicit protocol freeze." -ForegroundColor Yellow
    exit 0
}

# Defensive: every mode above exits explicitly. Reaching this point means a
# mode block was skipped (e.g. a parse problem); never report false success.
Fail "No recognized mode executed (mode: $Mode). This is unexpected; check the script for parse errors."
