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

## Scientific Invariants
- Layers `S`, `P`, `Q` normalized independently over unordered class pairs.
- Configurations: `G0=S`, `G1=0.50S+0.50P`, `G2=0.50S+0.25P+0.25Q`, `G3=0.75S+0.125P+0.125Q`, `G4=0.25S+0.375P+0.375Q`.
- Identity: `G2 - G1 = 0.25(Q - P)`.
- Leiden: undirected, modularity, resolution `1.0`, beta `0.01`, `n_iterations=-1`, singleton start, seeds `1–10`.
- Zero-total layers are marked unavailable — never redistribute weights silently.
- Never prefill manual review forms, fabricate human timings, or classify the selected human review files automatically.
- Do not analyze CleanArchitecture Todo or Jellyfin during Stage 5.

## Stage 7 checkpoint

Read [STAGE7_HANDOVER.md](STAGE7_HANDOVER.md) and [Stage 7 readiness](docs/stage7-readiness.md) first. Synthetic metrics and replay are verified. Protect both pilot trees. The Stage 6 handover below is historical.

## Next Stage
Stages 6–7 engineering are complete and merged (PRs #17/#18); a final pre-experiment audit added CI, benchmarks and readiness documents. Stage 8 formal execution remains blocked until human validation completes, D1–D7 are decided, the protocol is frozen, and separate authorization plus a reviewed scoring adapter exist. See `docs/pre-experiment-readiness.md`, `docs/final-engineering-audit.md`, `docs/research-traceability-matrix.md` and `docs/stage8-execution-plan.md`. Decision-independent synthetic engineering may proceed.

Use [STAGE6_HANDOVER.md](STAGE6_HANDOVER.md) for integrated engineering and verification. Keep both evidence trees unchanged.
