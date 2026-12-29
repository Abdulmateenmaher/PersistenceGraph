# Stage 5 Local Completion Guide (Windows)

This guide lets the researcher complete all remaining local Stage 5 tasks with one
workflow, without writing code or manually constructing CSV rows. Every command below
matches the implemented PowerShell parameter definitions.

**Prerequisites:** .NET 10 SDK, git, and the analysis venv
(`analysis\.venv\Scripts\python.exe` with `igraph==0.11.9`). The pinned MyMeetings
checkout must exist at `D:\Research\Pilot\modular-monolith-with-ddd` at commit
`91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`.

**Run ID of record:** `20261228_122615`.

---

## 1. Build and test the framework (first, or after any code change)

```powershell
cd D:\xps\Documents\Thesis\PersistenceGraph
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v
analysis\.venv\Scripts\python.exe -m analysis.verify_protocol
```

Expected: C# 63/63 passed (researcher-verified baseline); Python 268/268 OK; protocol
`valid: true`, fingerprint `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`.

## 2. Preflight (non-destructive)

Verifies tools, the run directory, the pinned source commit, required artifacts, the
review-package structure and the remaining review count. Makes no changes.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Preflight `
    -RunId "20261228_122615" `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
```

## 3. Guided human review (the main remaining task)

One file at a time. The workflow verifies the repository and tools, verifies the run
directory, locates the source root, verifies the pinned commit, verifies artifacts,
validates the package structure, detects already-completed reviews, creates a timestamped
backup, then for each remaining file: asks when you are ready, starts the timer, opens
the file in VS Code, supports pause/resume, lets you save your own annotations, finishes
the timer, writes the timing row, verifies the saved record, and continues. It finishes
with completed-mode validation, the workload calculation and the readiness summary.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Guided `
    -RunId "20261228_122615" `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
```

Use `pause` for breaks, assistance and troubleshooting. Use `resume` when active work starts again. Use `stop` to leave the current file paused and rerun Guided to pick it up. A recovered running timer may include unmeasured downtime. Resolve that gap before accepting any duration. Do not estimate lost time.

Record each operation on its own row in `pilot-review-form.csv`, with a positive source line and category-specific evidence. Use an explicit negative row only when the researcher confirms that decision. Save the form and enter `done` to pause active timing before confirmation. Guided validates this file, checks the operation count and writes the timing row. It archives the finished state before starting another file. Skips stay pending. The package backup contains top-level files and excludes old backup directories.

Run from the repository root. When using a separate checkout, pass the full path to the existing environment via `-PythonExecutable`. Keep one working copy of the forms throughout the review.

## 4. Validate the forms

```powershell
# StructureOnly: package integrity, blank fields allowed.
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Validate -RunId "20261228_122615" -ValidateMode StructureOnly

# Completed: requires genuine annotations, evidence and measured timings.
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Validate -RunId "20261228_122615" -ValidateMode Completed
```

Equivalent direct call:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Validate-PilotReviewCsvs.ps1 `
    -ManualReviewDir "artifacts\pilot\MyMeetings\20261228_122615\manual-review" `
    -Mode Completed
```

## 5. Workload calculation

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Workload -RunId "20261228_122615" -BudgetMinutes 900
```

This computes the k-independent statistics (median nonzero `m`, count, total minutes).
The final cap remains pending the Jellyfin cell count `k`. Once `k` is known (Stage 6):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\calculate-pilot-workload.ps1 `
    -TimingCsv "artifacts\pilot\MyMeetings\20261228_122615\manual-review\pilot-timing-form.csv" `
    -BudgetMinutes 900 -Cells <k>
```

Hypothetical sensitivity for `k = 1..4` (clearly labelled, not actual results):

```powershell
foreach ($k in 1,2,3,4) {
    powershell -ExecutionPolicy Bypass -File scripts\calculate-pilot-workload.ps1 `
        -TimingCsv "artifacts\pilot\MyMeetings\20261228_122615\manual-review\pilot-timing-form.csv" `
        -BudgetMinutes 900 -Cells $k
}
```

## 6. Record the disclosure

Copy `docs/stage5-review-disclosure-template.md` to
`artifacts\pilot\MyMeetings\20261228_122615\manual-review\pilot-review-disclosure.md`
and complete it. Do not invent a date, signature, approval or supervisor response.

## 7. Reconciliation after D7 approval

Complete and preserve the review first. Verify the completed CSVs, record the disclosure and make a timestamped archive with SHA-256 fingerprints before any comparison. The CLI also preserves a sibling `reconciliation-review-archive` and refuses nonempty destinations. Use the following command only if the researcher explicitly approves exact-line matching. The historical default tolerance is three lines.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\reconcile-pilot-review.ps1 -RunId "20261228_122615" -ExtractionDir "artifacts\pilot\MyMeetings\20261228_122615\extraction" -LineTolerance 0 -ApproveMatchingRules
```

Review unmatched records from both sides. Examine nearby lines against the source for multiline statements, preserving the original rows. A second comparison needs its own directory and explicit approval of any changed rule.

## 8. Final readiness

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 `
    -Mode Readiness `
    -RunId "20261228_122615"
```

Writes `stage5-readiness.json` and `stage5-readiness.md` to
`artifacts\pilot\MyMeetings\20261228_122615\stage5-output`. Stage 5 is **not** reported
as fully complete while researcher approvals or evidence are missing.

## 9. Protocol freeze (researcher-only)

After D1–D7 in `docs/stage5-researcher-decisions.md` are resolved:

```powershell
analysis\.venv\Scripts\python.exe -m analysis.verify_protocol
```

Complete the checklist, resolve any supervisor requirements and obtain explicit approval of the proposed frozen status and fingerprint before editing protocol metadata. No tool freezes the protocol automatically.

## Expected output files

| Output | Location |
|---|---|
| Manual review package | `artifacts\pilot\MyMeetings\20261228_122615\manual-review\` |
| Backups of human data | `...\manual-review\.backups\<timestamp>\` |
| Reconciliation reports | `...\20261228_122615\reconciliation\` |
| Readiness report (JSON) | `...\20261228_122615\stage5-output\stage5-readiness.json` |
| Readiness report (MD) | `...\20261228_122615\stage5-output\stage5-readiness.md` |

All `artifacts\` output is git-ignored and never committed.

## Deferred checkpoint recovery

Human review is DEFERRED. These instructions apply only when the researcher explicitly resumes. The writable C: clone holds the current forms. The earlier D: forms are a baseline. Never combine the two or regenerate the sample.

1. Verify the run, source revision, clean checkout, private `stage5-output/review-checkpoint.json` and `manual-review/pilot-timer-state.json`. Compare the saved hashes against the checkpoint before changing anything. A mismatch needs investigation. Retain both copies.
2. Use `Preflight` and the timer's `Status` action. Confirm two finished timings and one paused timer on the third original selection. The Guided prompt counts the seven remaining files from one. Match by file ID. Leave the existing pause in place until the researcher is ready.
3. Archive the deferred status record before lifting the deferral. Change only its `human_validation` field to `IN_PROGRESS` when authorized. Leave the seven decisions pending unless the researcher explicitly changes them. Use Guided or the timer's `Resume` action on that same file. Avoid `Start` and `Reset`. The paused interval is excluded on resume.
4. Preserve the existing annotation and undecided observation. Complete the remaining review with researcher evidence, verify and lock the original forms, finalize the disclosure and confirm the use of repeat timings. Obtain D7 approval before reconciliation. A freeze requires separate approval.

From the writable clone root, these checks leave the timer paused.

```powershell
$python = 'D:\xps\Documents\Thesis\PersistenceGraph\analysis\.venv\Scripts\python.exe'
$review = 'artifacts\pilot\MyMeetings\20261228_122615\manual-review'
.\scripts\Start-PilotReviewTimer.ps1 -Action Status -ManualReviewDir $review -PythonExecutable $python
.\scripts\Complete-Stage5.ps1 -Mode Preflight -RunId 20261228_122615 -SourceRoot 'D:\Research\Pilot\modular-monolith-with-ddd' -PythonExecutable $python
```
