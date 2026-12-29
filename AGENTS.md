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
  (`stage5_readiness.py`) are implemented. Local Windows pilot execution and the timed human
  manual review remain **pending**.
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

## Next Stage
Stage 6 **engineering infrastructure** is implemented (formal-case configs, Jellyfin
four-cell sampling, Todo census, blinded reviewer package, reference labels,
graph comparison, connectivity/community diagnostics, size-preserving randomization,
paired statistics, 140-attempt dry-run plan + DRAFT gate; `analysis/stage6.py`,
`scripts/Complete-Stage6.ps1`). See `docs/stage6-engineering-report.md`. Formal
Stage 6 **research execution** (acquiring Todo/Jellyfin, sampling, the 140 runs)
begins only after researcher review and protocol freeze approval (D1–D7 pending);
the gate blocks it with no bypass. Note: local commit `1488ead` reported by the
previous session is absent from the connected repository — see the sync audit in
`docs/stage6-engineering-report.md` §0 before merging any local commits.
