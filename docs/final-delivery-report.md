# Final delivery report — PersistenceGraph Stage 8 engineering

Date: 31 December 2026 · Branch: `arena/3228ddf1-persistencegraph` (from
`8277c4b`) · **Engineering synthetic verification only; no formal experiments
executed.**

## 1. Current framework status

- Stages 1–7 intact and verified (C# Roslyn/EF Core extraction, S/P/Q layers,
  G0–G4, Leiden seeds 1–10, pilot tooling, Stage 6/7 metrics and evidence
  packages).
- Stage 8 engineering complete on synthetic fixtures: sealed input snapshots,
  extraction/graph/Leiden stage adapters, 140-attempt synthetic ledger, safe
  interruption and resumption, artifact verification, descriptive aggregation,
  fresh-process replay, 14 thesis-ready table families, 3 vector SVG charts,
  read-only evidence archiving, readiness reporting and consolidated
  PowerShell workflow.
- Protocol: `DRAFT — RESEARCHER REVIEW REQUIRED`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
  unchanged. Formal execution: **BLOCKED_BY_PROTOCOL** with no bypass.

## 2. Remaining defects discovered

No confirmed defect in existing Stages 1–7 scientific implementation. Two
sandbox runtime limitations (not code defects): `dotnet` and `pwsh` are absent,
so C# Release build/tests and live Windows PowerShell execution could not be
run here; CI covers those on Windows. Integration issues found while creating
the new Stage 8 code were fixed during implementation (G0 rule key, Rule E
formula map, `entity_groups` duplication, attempt metrics overwrite, missing
ledger keys, CSV stat flattening, delayed `json` import). Final engineering
review found and fixed one genuine chart defect: negative size-control
differences were labelled but clipped to zero-height bars in
`grouped_bar_svg`; signed bars with a true zero baseline plus a regression
test (`TestStage8ExportCharts`) now cover it. Documentation was also corrected
to separate the historical original pilot checkpoint from a disposable Windows
review copy (section 7).

## 3. Implemented corrections

- Fixed control characters in the README Stage 7 command example.
- Corrected the Stage 7/8 CI PowerShell job name and extended CI to run Stage 8
  safe modes under Windows PowerShell 5.1 and 7.
- All Stage 8 modules were written to reuse existing approved definitions
  (`layers.build_layers`, `leiden.partition_edges`, `rescoring.Partition`,
  `stage7_evaluation.extraction`, `robustness`, `paired_statistics`,
  `review_lock`, `stage6_cases`) rather than duplicating mathematics.

## 4. Newly completed components

`analysis/persistence_graph/stage8_{cases,pipeline,ledger,orchestration,statistics,export,archive,readiness}.py`,
`analysis/stage8.py`, `scripts/Complete-Stage8.ps1`, 29 new regression tests,
and documentation listed in section 12.

## 5. Actual automated test results (this sandbox, CPython 3.11.2 + igraph 0.11.9)

| Check | Result |
|---|---|
| `python -m analysis.verify_protocol` | `valid: true`, fingerprint unchanged |
| `python -m unittest discover -s analysis/tests` | **Ran 522 tests, OK (skipped=13)** (493 baseline + 29 new; 12 baseline platform skips + 1 PowerShell runtime skip) |
| `python -m analysis.stage7 synthetic-test / validate / replay / formal` | 70/70 attempts, 30 controls, 19 files · VALID · IDENTICAL · exit 1 |
| `git diff --check`, hygiene, PowerShell ASCII/BOM | clean |
| `dotnet build/test -c Release`, live PowerShell 5.1/7 | **not executed here** (runtimes unavailable) |

## 6. Synthetic end-to-end verification

| Stage 8 command | Result |
|---|---|
| `preflight` | protocol valid, 8 gate reasons, `formal_execution_allowed: false` |
| `readiness` | `engineering_ready: true`, `formal_execution_authorized: false`, 5 PASS / 2 BLOCKED / 9 PENDING_RESEARCHER / 1 DEFERRED |
| `plan` | 140 formal dry-run + 140 synthetic rehearsal rows; no execution |
| `synthetic-test` | 140 attempts, 148 hashed files, `SYNTHETIC`; the manifest binds the framework commit (`git rev-parse HEAD`), so the sandbox pre-commit value (`185aafbd…` at base `8277c4b`) differs from a rerun at committed HEAD — compare only runs from the same checkout/commit |
| `validate` | `VALID`; tampering rejected with exit 1 |
| `replay` | `IDENTICAL` (fresh process, `PYTHONHASHSEED=random`) |
| `synthetic-test --max-attempts 40` | `INTERRUPTED` (40 completed, 100 remaining) |
| `resume` | 100 new attempts in fresh directory; **byte-identical** full-run manifest; partial original unchanged |
| `report` | 14 CSV families + `thesis-results.json` + `thesis-results.md` + 3 SVG charts, all banner-labelled |
| `report --archive` | 148 files copied and verified; source hash tree unchanged |
| `formal` | exit 1 with 8 blocking reasons |

## 7. Research evidence integrity

- `protocol/` untouched; fingerprint and mathematical identities (`G2 - G1 =
  0.25(Q - P)` ≤ 1e-12; G1/G2 support equality) preserved.
- Protected Stage 5 checkpoint untouched — **unverified in this environment**:
  the protected `C:`/`D:` Windows evidence is inaccessible from the Linux
  sandbox. `STAGE7_HANDOVER.md` historically reports pilot `20261228_122615`,
  MyMeetings `91c8ef24…`, files 1–2 complete, File 3 paused at 7m10s, files
  4–9 unstarted. `PROGRESS.md` (2026-12-29) separately reports a **disposable
  review copy** with nine selected IDs, 0 decisions and 9 missing durations
  during Windows workflow testing; those counts are not evidence about the
  original protected review and must not be merged with the handover state.
  No timer resumption, prefill, generated observations or durations, automatic
  classification or approval occurred.
- All Stage 8 outputs are banner-labelled synthetic demonstrations; no
  empirical Todo/Jellyfin/pilot findings exist anywhere in the repository.

## 8. Exact execution commands

Windows (researcher machine, from repository root):

```powershell
$dest = Join-Path $env:TEMP ("pg8-" + [guid]::NewGuid().ToString("N"))
$py = (Resolve-Path "analysis\.venv\Scripts\python.exe").Path
$entry = "scripts\Complete-Stage8.ps1"
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
& $py -m unittest discover -s analysis/tests -v
& $py -m analysis.verify_protocol
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Preflight -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Readiness -OutputDir "$dest\readiness" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Plan -OutputDir "$dest\plan" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode SyntheticTest -OutputDir "$dest\first" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Validate -InputDir "$dest\first" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Replay -InputDir "$dest\first" -OutputDir "$dest\replay" -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Report -InputDir "$dest\first" -OutputDir "$dest\thesis" -ArchiveDir "$dest\archive" -PythonExecutable $py
# Optional interruption/resumption rehearsal
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode SyntheticTest -OutputDir "$dest\partial" -MaxAttempts 40 -PythonExecutable $py
powershell -NoProfile -ExecutionPolicy Bypass -File $entry -Mode Resume -InputDir "$dest\partial" -OutputDir "$dest\resumed" -PythonExecutable $py
```

Linux Python CLI: `python -m analysis.stage8 <preflight|readiness|plan|synthetic-test|resume|validate|replay|report|formal>` (see [local execution guide](local-execution-guide.md)).

## 9. Outstanding human validation tasks

See [human-validation-resume-procedure.md](human-validation-resume-procedure.md):
read-only baseline hash, explicit written confirmation to resume, active
annotation of remaining files with real durations (preserve File 3's 7m10s if
confirmed by read-only inspection),
disclosure, `StructureOnly` and `Completed` form validation, workload median,
D7 reconciliation with exact-line primary comparison, and Stage 5 readiness.

## 10. Research decisions requiring approval

All presented together in [final-researcher-decision-checklist.md](final-researcher-decision-checklist.md):
D1 metadata-only references, D2 Attach/AttachRange, D3 Group 2 sample,
D4 workload/Jellyfin `k`, D6 version consistency, D7 matching policy,
percentile interpolation, reviewer presentation seed, D5 protocol freeze,
and separate Stage 8 formal authorization. Each has evidence, recommendation,
alternative, implications and required approval; none was auto-approved.

## 11. Remaining formal experiment prerequisites

Complete Stage 5 human validation → resolve all decisions above → freeze the
protocol and recompute its fingerprint (D5) → issue separate written Stage 8
authorization → commission and review a trusted evidence/scoring adapter →
acquire and verify pinned clean Todo/Jellyfin checkouts, build replay evidence,
eligibility frames, blinded packages, human annotations and independent
architectural labels. See [experiment execution checklist](experiment-execution-checklist.md).

## 12. Git changes and integration instructions

Modified: `.github/workflows/ci.yml`, `AGENTS.md`, `PROGRESS.md`, `README.md`.
Added: `STAGE8_HANDOVER.md`, 9 Stage 8 Python modules, `analysis/stage8.py`,
4 Stage 8 test modules, `scripts/Complete-Stage8.ps1`, 9 documentation files
(`framework-architecture.md`, `local-execution-guide.md`,
`stage8-engineering-report.md`, `experiment-execution-checklist.md`,
`thesis-results-export-guide.md`, `research-readiness-report.md`,
`final-researcher-decision-checklist.md`, `human-validation-resume-procedure.md`,
`final-delivery-report.md`).

Integration: these engineering changes are committed on
`arena/3228ddf1-persistencegraph` and submitted as a pull request against
`main` for researcher review; merging is **not** automatic. On the Windows
machine, run the verification commands in section 8 before any
decision/freeze work. Keep the protected pilot trees and `protocol/`
unchanged until the researcher explicitly acts.
