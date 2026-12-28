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

Resume after interruption by re-running the same command; already-completed files are
skipped. You may also complete the forms manually and then validate:

- Edit `pilot-review-form.csv` (one row per operation; `explicit_negative_file=true` for
  files with no operations).
- The timer writes `pilot-timing-form.csv`; you may also edit it directly.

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
    -Timing "artifacts\pilot\MyMeetings\20261228_122615\manual-review\pilot-timing-form.csv" `
    -Budget 900 -Cells <k>
```

Hypothetical sensitivity for `k = 1..4` (clearly labelled, not actual results):

```powershell
foreach ($k in 1,2,3,4) {
    powershell -ExecutionPolicy Bypass -File scripts\calculate-pilot-workload.ps1 `
        -Timing "artifacts\pilot\MyMeetings\20261228_122615\manual-review\pilot-timing-form.csv" `
        -Budget 900 -Cells $k
}
```

## 6. Record the disclosure

Copy `docs/stage5-review-disclosure-template.md` to
`artifacts\pilot\MyMeetings\20261228_122615\manual-review\pilot-review-disclosure.md`
and complete it. Do not invent a date, signature, approval or supervisor response.

## 7. Reconciliation (only after the review is validated and preserved)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\reconcile-pilot-review.ps1 `
    -RunId "20261228_122615" `
    -ExtractionDir "artifacts\pilot\MyMeetings\20261228_122615\extraction"
```

This archives the completed review (with SHA-256 fingerprints), compares it with the
automated extraction, and writes `reconciliation-report.json` / `reconciliation-report.md`
under `artifacts\pilot\MyMeetings\20261228_122615\reconciliation`. Derived metrics are
withheld unless you approve the matching rules:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\reconcile-pilot-review.ps1 `
    -RunId "20261228_122615" `
    -ExtractionDir "artifacts\pilot\MyMeetings\20261228_122615\extraction" `
    -ApproveMatchingRules
```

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

Then complete `protocol/protocol-freeze-checklist.md` and set the protocol status to
`FROZEN` explicitly. No tool freezes the protocol automatically.

## Expected output files

| Output | Location |
|---|---|
| Manual review package | `artifacts\pilot\MyMeetings\20261228_122615\manual-review\` |
| Backups of human data | `...\manual-review\.backups\<timestamp>\` |
| Reconciliation reports | `...\20261228_122615\reconciliation\` |
| Readiness report (JSON) | `...\20261228_122615\stage5-output\stage5-readiness.json` |
| Readiness report (MD) | `...\20261228_122615\stage5-output\stage5-readiness.md` |

All `artifacts\` output is git-ignored and never committed.
