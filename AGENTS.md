# AGENTS.md

Concise continuity guide for AI coding agents working on **PersistenceGraph**.

## Project Purpose
Master's research framework: *"A Persistence-Aware Weighted Graph Framework for Microservice Boundary Identification in .NET Monolithic Applications"*.

## Scientific Authority
1. Latest explicit researcher and supervisor decisions.
2. Accepted research proposal (`Abdulmatin_Maher_MSCS_Proposal_v3_Final.pdf`).
3. `PersistenceGraph_Implementation_Plan.md` / `Additional_Implementation_Plan.md`.
4. Current working implementation and `protocol/`.
5. `PROGRESS.md`.

## Current Status
- **Stages 0–4**: Complete (Roslyn extraction, EF Core extraction, weighted graph construction, Leiden clustering).
- **Stage 5 / 5B / 5C / 5-final**: Pilot infrastructure, scientific diagnostics, manual-review
  sampling, **form validation** (`pilot_review_validation.py`, `StructureOnly`/`Completed`),
  **review timer** (`pilot_timer.py` + `scripts/Start-PilotReviewTimer.ps1`), **guided one-command
  review workflow** (`scripts/Complete-Stage5.ps1`), **reconciliation** (`reconciliation.py` +
  `scripts/reconcile-pilot-review.ps1`) and the **Stage 5 readiness checker**
  (`stage5_readiness.py`) are implemented. The archived Windows pilot has been checked. Human validation is **DEFERRED** and D1 through D7 are **PENDING**. Preserve the paused timer and all evidence. Resume only on researcher request.
- **Protocol Status**: `DRAFT — RESEARCHER REVIEW REQUIRED` (do not mark frozen/approved automatically).
  Fingerprint `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` (0.5.1-draft;
  `Attach`/`AttachRange` removed from `explicit_writes` per Table C6; previous Stage 5C value
  `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`). See `protocol/protocol-change-log.md`.
  Note: the `protocol_version` string inside `research-protocol.json` still reads `0.5.0-draft`;
  the fingerprint is the authoritative identity. See `docs/stage5-researcher-decisions.md` (D6).
- **Pilot inventory**: `analysis/persistence_graph/pilot_inventory.py` +
  `analysis/build_pilot_inventory.py` + `scripts\\build-pilot-inventory.ps1` produce
  `inventory/pilot-inventory.json` (the required input of `analysis/prepare_pilot_review.py`);
  `scripts/run-pilot.ps1` now builds it as its last step. Spec: `docs/pilot-inventory.md`.

## Technology Stack
- .NET 10 SDK / C# / Roslyn / MSBuildWorkspace / EF Core
- Python 3.12 (Windows venv `analysis\\.venv\\Scripts\\python.exe`) with `igraph==0.11.9`

## Key Commands
- Build & test C#: `dotnet restore PersistenceGraph.sln && dotnet build PersistenceGraph.sln -c Release && dotnet test PersistenceGraph.sln -c Release`
- Test Python: `python -m unittest discover -s analysis/tests -v`
- Verify protocol: `python -m analysis.verify_protocol`
- Stage 5 one-command workflow: `scripts\\Complete-Stage5.ps1 -Mode <Preflight|Review|Validate|Workload|Readiness|Guided> -RunId "<run-id>"`
- Validate review forms: `scripts\\Validate-PilotReviewCsvs.ps1 -ManualReviewDir <dir> -Mode <StructureOnly|Completed>`
- Timer: `scripts\\Start-PilotReviewTimer.ps1 -Action <Start|Pause|Resume|Finish|Status|Reset> ...`
- Reconcile: `scripts\\reconcile-pilot-review.ps1 -RunId <run-id> -ExtractionDir <dir>`
- Synthetic pipeline: `powershell -ExecutionPolicy Bypass -File scripts\\run-synthetic.ps1`
- Pilot pipeline: `powershell -ExecutionPolicy Bypass -File scripts\\run-pilot.ps1 -WorkspaceRoot "D:\\Research\\Pilot"`
- Stage 8 one-command workflow: `scripts\\Complete-Stage8.ps1 -Mode <Preflight|Readiness|Plan|SyntheticTest|Validate|Replay|Report|Resume> ...`; Python CLI `python -m analysis.stage8 <preflight|readiness|plan|synthetic-test|resume|validate|replay|report|formal>`

## Scientific Invariants
- Layers `S`, `P`, `Q` normalized independently over unordered class pairs.
- Configurations: `G0=S`, `G1=0.50S+0.50P`, `G2=0.50S+0.25P+0.25Q`, `G3=0.75S+0.125P+0.125Q`, `G4=0.25S+0.375P+0.375Q`.
- Identity: `G2 - G1 = 0.25(Q - P)`.
- Leiden: undirected, modularity, resolution `1.0`, beta `0.01`, `n_iterations=-1`, singleton start, seeds `1–10`.
- Zero-total layers are marked unavailable — never redistribute weights silently.
- Never prefill manual review forms, fabricate human timings, or classify the selected human review files automatically.
- Do not analyze CleanArchitecture Todo or Jellyfin during Stage 5.

## Stage 8 checkpoint

Read [STAGE8_HANDOVER.md](STAGE8_HANDOVER.md), [framework architecture](docs/framework-architecture.md), [local execution guide](docs/local-execution-guide.md), [research readiness report](docs/research-readiness-report.md) and [final researcher decision checklist](docs/final-researcher-decision-checklist.md) first. Stage 8 engineering (synthetic orchestration, sealed input, ledger/safe resume, artifact verification, replay, thesis-ready CSV/JSON/Markdown/SVG export, evidence archiving, one-command PowerShell workflow) is complete and verified on synthetic fixtures only. 522 Python tests OK (13 platform-gated skips); protocol fingerprint unchanged. `python -m analysis.stage8 formal` exits 1 with 8 blocking reasons; there is no bypass. C# Release and live PowerShell verification remain for the Windows machine.

## Next Stage
Stages 6–8 engineering are complete; Stage 8 formal execution remains blocked until the protected Stage 5 human validation is resumed by the researcher, D1–D7 plus percentile interpolation and reviewer presentation seed are decided, the protocol is frozen (D5), and separate Stage 8 authorization plus a reviewed trusted adapter exist. The protected Windows checkpoint is inaccessible/unverified in this sandbox (historically reported as File 3 paused at 7m10s); do not resume any timer, classify research files, generate human durations, freeze the protocol, or execute Todo/Jellyfin formal attempts. See `docs/human-validation-resume-procedure.md`, `docs/experiment-execution-checklist.md` and `docs/stage8-execution-plan.md`.

Use [STAGE7_HANDOVER.md](STAGE7_HANDOVER.md) for the Stage 7 baseline. Keep both evidence trees unchanged.
