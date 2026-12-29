<#
.SYNOPSIS
  Table C9 pilot manual-review timer (start / pause / resume / finish / status / reset).

.DESCRIPTION
  Drives the Python timer state machine in analysis/persistence_graph/pilot_timer.py.
  State is persisted in pilot-timer-state.json so a timer survives separate
  PowerShell invocations. All business rules (double-start protection, pause
  subtraction, finished-timing protection, in-place timing-row updates) live in the
  tested Python module; this script is a thin, safe wrapper.

  The timer never reads or classifies source files and never touches the review form.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Start-PilotReviewTimer.ps1 `
      -Action Start -ManualReviewDir "artifacts\pilot\MyMeetings\20261228_122615\manual-review" `
      -RunId 20261228_122615 -FileId "PILOT-abc" -RelativePath "src/A.cs" -Group 1

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\Start-PilotReviewTimer.ps1 `
      -Action Finish -ManualReviewDir "artifacts\pilot\MyMeetings\20261228_122615\manual-review" `
      -FileId "PILOT-abc" -IdentifiedOperations 2 -NegativeFileIndicator false
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateSet("Start", "Pause", "Resume", "Finish", "Status", "Reset")][string]$Action,
    [string]$ManualReviewDir = "",
    [string]$StateFile = "",
    [string]$TimingCsv = "",
    [string]$RunId = "",
    [string]$FileId = "",
    [string]$RelativePath = "",
    [string]$Group = "",
    [string]$IdentifiedOperations = "",
    [string]$NegativeFileIndicator = "",
    [string]$ReviewerNotes = "",
    [string]$PythonExecutable = ""
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
if (-not $PythonExecutable) { $PythonExecutable = Join-Path $repoRoot "analysis\.venv\Scripts\python.exe" }

# Normalize the action before it reaches Python: argparse subcommands are
# case-sensitive ("start"), while PowerShell ValidateSet/switch comparisons
# are case-insensitive and preserve the caller's casing ("Start", "START").
# Without this normalization the Python CLI rejects the capitalized action
# with "invalid choice" (exit 2). Lowercasing here keeps every documented
# PowerShell spelling working.
$Action = $Action.ToLowerInvariant()

if (-not $StateFile) {
    if (-not $ManualReviewDir) { throw "Provide -StateFile or -ManualReviewDir." }
    $StateFile = Join-Path $ManualReviewDir "pilot-timer-state.json"
}
if (-not $TimingCsv -and $ManualReviewDir) { $TimingCsv = Join-Path $ManualReviewDir "pilot-timing-form.csv" }
if (-not (Test-Path -LiteralPath $PythonExecutable -PathType Leaf)) {
    throw "Python executable not found: $PythonExecutable. Create the analysis venv or pass -PythonExecutable."
}

$argsList = @("-m", "analysis.pilot_review_timer", $Action, "--state", $StateFile)
switch ($Action) {
    "start" {
        if (-not $RunId -or -not $FileId -or -not $RelativePath -or -not $Group) {
            throw "Action Start requires -RunId, -FileId, -RelativePath and -Group."
        }
        $argsList += @("--run-id", $RunId, "--file-id", $FileId, "--relative-path", $RelativePath, "--group", $Group)
    }
    "finish" {
        if ($TimingCsv) {
            if (-not $FileId) { throw "Action Finish with -TimingCsv requires -FileId." }
            $argsList += @("--timing-csv", $TimingCsv, "--file-id", $FileId)
            if ($IdentifiedOperations) { $argsList += @("--identified-operations", $IdentifiedOperations) }
            if ($NegativeFileIndicator) { $argsList += @("--negative-file-indicator", $NegativeFileIndicator.ToLowerInvariant()) }
            if ($ReviewerNotes) {
                # Windows PowerShell builds one native command line and consumes unescaped quotes.
                if (-not $PSNativeCommandArgumentPassing -or $PSNativeCommandArgumentPassing -eq "Legacy") {
                    $ReviewerNotes = $ReviewerNotes -replace '(\\*)"', '$1$1\"'
                }
                $argsList += "--reviewer-notes=$ReviewerNotes"
            }
        }
    }
}

& $PythonExecutable @argsList
if ($LASTEXITCODE -ne 0) { throw "Timer action '$Action' failed with exit code $LASTEXITCODE" }
