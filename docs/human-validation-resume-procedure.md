# Protected human-validation checkpoint and safe resume procedure

**Status: DEFERRED. Do not resume on an agent's initiative.** This document
describes how the researcher resumes the paused Stage 5 human validation on
their Windows machine. No agent session has modified the checkpoint, resumed
the timer, classified research files, generated human observations or
invented durations.

## 1. Identify the protected checkpoint

**Windows verification, 31 December 2026.** The working review is in the
Stage 5 clone under the researcher's Documents folder. Its review files match
both checkpoint archives. The main checkout holds the original blank forms.
Both copies have the same selection and source commit. Using the main
checkout's default artifact path would start from the wrong record.
The timer shows 430 seconds for the partial third file. The disclosure flags
conversation during timing and some confirmations outside the timer.
Retain those limitations when deciding how to use the recorded durations.

### Earlier sandbox observations

Two distinct statements appear in the repository and refer to **different
artifact copies**. They must not be combined into a single claim about the
original protected review:

1. **Original protected Windows pilot `20261228_122615`** (pinned MyMeetings
   commit `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`; reported in
   `STAGE7_HANDOVER.md`): files 1–2 complete, File 3 paused at **7m10s**
   active review time, files 4–9 unstarted. This is a **historically reported
   handover state**; the actual `C:`/`D:` Windows evidence is inaccessible in
   this Linux environment and therefore **remains unverified**.
2. **Disposable Windows review copy** used to exercise the Stage 5 PowerShell
   workflow (`PROGRESS.md`, "29 December 2026 | Windows Stage 5 checkpoint"):
   nine selected IDs, zero recorded decisions, nine missing durations, first
   Guided prompt reached with timing off. Preflight on that machine also passed
   on the original run `20261228_122615`, but the zero-decisions/nine-missing-
   durations counts describe the **review copy**, not the original protected
   review.

**Sandbox integrity statement.** The Linux engineering sandbox used to prepare
Stage 8 cannot access the researcher's `C:`/`D:` protected trees. It performed
only read-only repository checks (`python -m analysis.verify_protocol`,
`python -m unittest discover`) and did **not** read, write, copy, reset or
resume any pilot annotations, timing forms, timer state or review package. No
agent session modified the paused timer or reconstructed human evidence.
Before resuming, run the read-only inspection commands below to establish the
actual current state of the original protected directory.

## 2. Read-only inspection first (researcher machine, Windows PowerShell)

Run these commands **before** any resumption to record the current protected
state. They do not edit files.

```powershell
# Run from the root of your local PersistenceGraph checkout.

# Point the current scripts at the protected working review, even from main.
$clone = Join-Path $env:USERPROFILE 'Documents\PersistenceGraph-Stage5-20261229'
$artifacts = Join-Path $clone 'artifacts\pilot\MyMeetings'
$run = Join-Path $artifacts '20261228_122615'
$review = Join-Path $run 'manual-review'
if (-not (Test-Path -LiteralPath "$review\pilot-timer-state.json" -PathType Leaf)) {
    throw "Missing protected timer. Check the working review location."
}

# 1. Protocol integrity (read-only)
.\analysis\.venv\Scripts\python.exe -m analysis.verify_protocol

# 2. Non-destructive Stage 5 preflight (read-only)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Preflight -RunId "20261228_122615" -ArtifactsRoot $artifacts -ManualReviewDir $review `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"

# 3. Timer status (if the timer tool supports status on your build)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Start-PilotReviewTimer.ps1 `
    -Action Status -ManualReviewDir $review

# 4. Record a SHA-256 baseline of the protected review directory
$baseline = Join-Path $env:TEMP ("pg5-baseline-" + [guid]::NewGuid().ToString("N") + ".json")
Get-ChildItem -LiteralPath $review -Recurse -File |
    Sort-Object FullName |
    ForEach-Object {
        [pscustomobject]@{
            Path = $_.FullName.Substring((Resolve-Path $review).Path.Length + 1)
            Sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    } | ConvertTo-Json | Out-File -LiteralPath $baseline -NoClobber -Encoding UTF8
```

Compare the observed state with the historical handover record (files 1–2
complete, File 3 paused at 7m10s, files 4–9 unstarted). If the baseline differs
from expectations or any annotation/duration is ambiguous, stop and
investigate before resuming.

## 3. Safe interactive resume (explicit researcher confirmation required)

Keep the path variables from section 2 in the same PowerShell session.
Follow the [deferred recovery steps](stage5-local-completion-guide.md#deferred-checkpoint-recovery)
for the verified backup and status record. Confirm applicable departmental
guidance (proposal §4.12) and document the timing limitations first.
The researcher performs each step manually; no agent may perform them
automatically.

1. Confirm **in writing** that you want to resume the paused review and that
   the paused record belongs to File 3. Check for unmeasured downtime and
   resolve any uncertainty before accepting the duration for workload use.
2. Run the guided workflow, which archives a timestamped backup before each
   write and prompts for readiness before starting each file:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Guided -RunId "20261228_122615" -ArtifactsRoot $artifacts -ManualReviewDir $review `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
```

3. For File 3, use `resume` only when active work restarts; use `pause` for
   breaks. **Never estimate or backfill a missing duration.** If a recovered
   running timer includes unmeasured downtime, resolve the gap explicitly
   before accepting the duration.
4. Record your own annotations in the blank forms. Never prefill forms, never
   delegate classification to an automated tool, and never generate synthetic
   human observations.
5. Complete the AI-assistance / repeat-review disclosure using
   `docs/stage5-review-disclosure-template.md`.

## 4. Validation, workload and reconciliation (only after review completion)

Use the same path variables as section 2. Reconciliation requires separate
approval of the matching policy. The example below assumes D7 exact matching.

```powershell
# Form structure check, then completed-mode validation
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Validate -RunId "20261228_122615" -ArtifactsRoot $artifacts -ManualReviewDir $review -ValidateMode StructureOnly
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Validate -RunId "20261228_122615" -ArtifactsRoot $artifacts -ManualReviewDir $review -ValidateMode Completed

# Workload statistics (feeds D4 and the Table C9 cap)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Workload -RunId "20261228_122615" -ArtifactsRoot $artifacts -ManualReviewDir $review -BudgetMinutes 900

# Reconciliation: only after D7 approval; exact-line primary comparison
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\reconcile-pilot-review.ps1 `
    -RunId "20261228_122615" -ArtifactsRoot $artifacts -ManualReviewDir $review `
    -ExtractionDir "$run\extraction" `
    -LineTolerance 0 -ApproveMatchingRules

# Final readiness report
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Readiness -RunId "20261228_122615" -ArtifactsRoot $artifacts -ManualReviewDir $review
```

The three-line window is for **manual investigation** of multiline statements
only; it is not an automatic matching rule. Reconciliation derives metrics only
with `-ApproveMatchingRules`, which is a researcher decision (D7).

## 5. Remaining human-validation requirements

| Requirement | State | Owner |
|---|---|---|
| Complete annotations for files 3–9 | Outstanding | Researcher |
| Valid active durations for all 9 files (preserve 7m10s if confirmed by read-only inspection) | Outstanding | Researcher |
| Disclosure of AI assistance / repeat review | Outstanding | Researcher |
| Form validation (`StructureOnly` then `Completed`) | Outstanding | Researcher |
| Workload median and budget decision (D4 input) | Outstanding | Researcher |
| D7 matching-rule approval and reconciliation | Outstanding | Researcher |
| Stage 5 readiness report | Outstanding | Researcher |
| D1–D7 decisions and protocol freeze (D5) | Outstanding | Researcher |
| Separate Stage 8 formal authorization | Outstanding | Researcher |

Until these are complete, Stage 8 stays `BLOCKED_BY_PROTOCOL` and no Todo or
Jellyfin experiment may be executed.
