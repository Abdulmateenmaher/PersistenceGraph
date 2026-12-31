# PersistenceGraph
A persistence-aware weighted graph framework for identifying microservice boundaries in monolithic .NET applications using Roslyn, EF Core, and Leiden community detection (MSCS research).

## What is implemented
- **Stage 1 (C#)**: eligible production classes + direct call sites (`classes.jsonl`, `calls.jsonl`, `unresolved.jsonl`, `manifest.json`), multi-project aware, deterministic.
- **Stage 2 (C#)**: EF Core contexts/entities discovery, semantic reads, Category A/B writes, unresolved/unsupported classification, Rule E/T inventories, full evidence exports (14 files). See `docs/ef-core-extraction.md`.
- **Stage 3 (Python)**: raw layers, normalization, configurations G0–G4 (Rule T primary, Rule E replay), edge differences with the `G2−G1 = 0.25(Q−P)` identity check, 10 invariants, G0 connectivity groups A–D, hashed exports. See `docs/graph-construction.md` and `docs/mathematical-model.md`.
- **Stage 4 (Python)**: reproducible Leiden partitioning of all seven configurations (G0 shared; T-G1…T-G4; E-G1/E-G2) with the approved settings (modularity, resolution 1.0, beta 0.01, to stability, singleton start, seeds 1–10), canonical memberships, per-attempt ledger with failures/unavailable preserved, in-process + fresh-process reproducibility checks. See `docs/leiden-clustering.md` and `docs/reproducibility.md`.
- **Stage 5 / 5B / 5C / 5-final (Python + PowerShell)**: MyMeetings pilot tooling — Table C9 manual-review
  sampling and blank form generation (`pilot_review.py`), workload calculation (`workload.py`),
  machine-readable protocol validation/fingerprinting (`protocol.py`, `protocol/*.json`), and
  scientific diagnostics (`pilot_diagnostics.py`) that read the Stage 2 exports with a
  header-based CSV reader, independently reconstruct the writer inventory from
  `operations.jsonl`, verify the shared-write (Q) layer, and emit entity/writer inventories and
  protocol-readiness reports. The Stage 5-final phase adds manual review/timing **form
  validation** (`pilot_review_validation.py`, `StructureOnly`/`Completed` modes), a **review
  timer** (`pilot_timer.py` + `Start-PilotReviewTimer.ps1`), a **guided one-command review
  workflow** (`scripts/Complete-Stage5.ps1`), **reconciliation** of completed human annotations
  against automated extraction (`reconciliation.py`), and a **Stage 5 readiness checker**
  (`stage5_readiness.py`). See `docs/pilot-study.md`, `docs/stage5-final-report.md` and
  `docs/stage5-local-completion-guide.md`.
- **Stage 6 engineering (Roslyn, Python and PowerShell)**: formal-case infrastructure
  (Table C4-pinned Todo/Jellyfin configs, commit verification, eligibility, compilation
  manifests, optional compiled-document export, DRAFT execution gate), Jellyfin four-cell independent sampling
  (`random.Random(13013)` Fisher–Yates, Table C9 cap) and Todo census, blinded reviewer
  package with verified opaque paths, separate analyst records, evidence locks and independent architectural reference labels
  (separation/mixing), graph-comparison reporting, connectivity/writer diagnostics,
  community diagnostics (crossing call sites, split rates), size-preserving
  randomization, descriptive paired statistics, the 140-attempt **dry-run** plan
  (no formal execution while the protocol is DRAFT), and reporting/readiness tooling
  (`python -m analysis.stage6`, `scripts/Complete-Stage6.ps1`). See
  `docs/stage6-engineering-report.md`, `docs/stage6-readiness.md`,
  `docs/stage6-local-verification.md`. **Not yet**: formal 140-attempt runs and real
  Todo/Jellyfin analysis. Protocol is `DRAFT — RESEARCHER REVIEW REQUIRED` and is not frozen.

- **Stage 7 engineering** covers extraction and writer accuracy, weighted site totals, fixed partitions, robustness, independent label checks, size controls and matched summaries. Read the [metrics guide](docs/stage7-metrics.md).

- **Stage 8 engineering (Python + PowerShell)**: synthetic-only formal-case readiness layer, sealed input snapshots, extraction/graph/Leiden stage adapters, 140-attempt synthetic rehearsal ledger with safe interruption and resumption, artifact verification, descriptive aggregation, fresh-process replay, 14 thesis-ready CSV/JSON/Markdown table families, 3 vector SVG charts, read-only evidence archiving and the consolidated `scripts\Complete-Stage8.ps1` workflow (`Preflight`, `Readiness`, `Plan`, `SyntheticTest`, `Validate`, `Replay`, `Report`, `Resume`). Formal execution is blocked with 8 explicit reasons and no bypass. See the [Stage 8 handover](STAGE8_HANDOVER.md), [architecture](docs/framework-architecture.md), [local execution guide](docs/local-execution-guide.md), [engineering report](docs/stage8-engineering-report.md), [thesis export guide](docs/thesis-results-export-guide.md) and [final decision checklist](docs/final-researcher-decision-checklist.md). **Not yet**: human validation, protocol freeze, authorization, real Todo/Jellyfin analysis.

## Current engineering checkpoint

Stage 8 passed 522 Python tests (13 platform-gated skips) on Linux. Stage 7 passed 538 tests on Windows. All synthetic modes and fresh-process replay use built-in fictional fixtures. Human review is **DEFERRED** and formal execution is **BLOCKED_BY_PROTOCOL**. C# Release and live Windows PowerShell verification remain for the researcher machine. See [Stage 8 handover](STAGE8_HANDOVER.md) and [research readiness report](docs/research-readiness-report.md).

```powershell
$dest = Join-Path $env:TEMP ("pg8-" + [guid]::NewGuid().ToString("N"))
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage8.ps1 -Mode Preflight
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage8.ps1 -Mode SyntheticTest -OutputDir "$dest\first"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage8.ps1 -Mode Validate -InputDir "$dest\first"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage8.ps1 -Mode Replay -InputDir "$dest\first" -OutputDir "$dest\replay"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage8.ps1 -Mode Report -InputDir "$dest\first" -OutputDir "$dest\thesis" -ArchiveDir "$dest\archive"
```

### Earlier Stage 6 checkpoint

The integrated Windows branch passed 64 C# and 429 Python tests. Stage 5 validation remains **DEFERRED**, D1–D7 remain pending and formal execution is **BLOCKED_BY_PROTOCOL**. See [handover](STAGE6_HANDOVER.md), [requirements and interfaces](docs/stage6-engineering-report.md) and [replay commands](docs/stage6-local-verification.md). Preserve both pilot evidence trees.

```powershell
$dest = Join-Path $env:TEMP ("pg6-" + [guid]::NewGuid().ToString("N"))
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Preflight
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Plan -OutputDir $dest
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode SyntheticTest -OutputDir $dest
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Readiness -OutputDir $dest
```

## Setup
- .NET 10 SDK (`dotnet --list-sdks`); pinned packages in `src/PersistenceGraph.Extractor/PersistenceGraph.Extractor.csproj`.
- Python 3.12 venv: `analysis/.venv` with `igraph==0.11.9` (`analysis/requirements.txt`, lock `analysis/requirements.lock.txt`) — igraph is needed only from Stage 4; Stages 1–3 code runs on the standard library (Stage 4 tests skip cleanly without it).
- Check: `analysis\\.venv\\Scripts\\python.exe analysis/check_environment.py` (Windows) or `python3 analysis/check_environment.py`.

## Build, test and replay
```powershell
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln
dotnet test PersistenceGraph.sln
dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/EfCore/EfCore.App/EfCore.App.csproj --case efcore --out artifacts/dev/efcore
python -m analysis.build_graphs --input artifacts/dev/efcore --output artifacts/dev/graphs --case efcore
python -m analysis.partition_graphs --input artifacts/dev/graphs --output artifacts/dev/partitions --case efcore --seeds 1-10
python -m unittest discover -s analysis/tests -v
```
One-click synthetic pipeline (fresh timestamped directory, stop-on-error, fresh-process replay check): `powershell -ExecutionPolicy Bypass -File scripts\\run-synthetic.ps1` — see `docs/windows-powershell-guide.md` for the step-by-step commands.
Outputs land under `artifacts/` (git-ignored). PROGRESS.md records actual commands, versions, failures and next steps, distinguishing researcher-reported local results (Stage 2/3 gate executed on Windows 2026-12-28) from sandbox-verified results.

## Current research checkpoint

Human validation is **DEFERRED**. D1 through D7 are pending. The protocol remains draft. Preserve the paused review until the researcher explicitly resumes. See the [recovery guide](docs/stage5-local-completion-guide.md#deferred-checkpoint-recovery) and [Stage 6 engineering plan](docs/stage6-engineering-plan.md).

## Stage 5 recovery after explicit resumption only
```powershell
# Non-destructive preflight
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 -Mode Preflight -RunId "20261228_122615" -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
# Guided human review (timer + VS Code + safe writes)
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 -Mode Guided -RunId "20261228_122615" -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
# Final readiness report
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 -Mode Readiness -RunId "20261228_122615"
```
See `docs/stage5-local-completion-guide.md` for the full workflow and `docs/stage5-final-report.md` for status.

## Documentation
`docs/architecture.md` · `docs/extraction-rules.md` · `docs/ef-core-extraction.md` · `docs/graph-construction.md` · `docs/mathematical-model.md` · `docs/leiden-clustering.md` · `docs/reproducibility.md` · `docs/windows-powershell-guide.md` · `docs/data-dictionary.md` · `docs/known-limitations.md` · `docs/testing.md` · `docs/pilot-study.md` · `docs/manual-validation.md` · `docs/manual-review-guide.md` · `docs/how-to-complete-pilot-review.md` · `docs/tracked-write-limitations.md` · `docs/synthetic-extraction-audit.md` · `docs/protocol-freeze.md` · `docs/protocol-readiness.md` · `docs/stage5-final-report.md` · `docs/stage5-researcher-decisions.md` · `docs/stage5-local-completion-guide.md`
