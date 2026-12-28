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
- **Stage 5 / 5B / 5C**: Pilot infrastructure and scientific diagnostics implemented. The Stage 5C CSV
  schema correction (header-based access/writer reader sharing `inputs.read_csv_rows`), writer-inventory
  reconstruction/verification, protocol-readiness reporting, manual-review instructions, and regression
  tests are complete. Local Windows pilot execution and human manual review remain **pending**.
- **Protocol Status**: `DRAFT — RESEARCHER REVIEW REQUIRED` (do not mark frozen/approved automatically).
  Fingerprint `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18` verified in Stage 5C.

## Technology Stack
- .NET 10 SDK / C# / Roslyn / MSBuildWorkspace / EF Core
- Python 3.12 (Windows venv `analysis\.venv\Scripts\python.exe`) with `igraph==0.11.9`

## Key Commands
- Build & test C#: `dotnet restore PersistenceGraph.sln && dotnet build PersistenceGraph.sln -c Release && dotnet test PersistenceGraph.sln -c Release`
- Test Python: `python -m unittest discover -s analysis/tests -v`
- Verify protocol: `python -m analysis.verify_protocol`
- Synthetic pipeline: `powershell -ExecutionPolicy Bypass -File scripts\run-synthetic.ps1`
- Pilot pipeline: `powershell -ExecutionPolicy Bypass -File scripts\run-pilot.ps1 -WorkspaceRoot "D:\Research\Pilot"`

## Scientific Invariants
- Layers `S`, `P`, `Q` normalized independently over unordered class pairs.
- Configurations: `G0=S`, `G1=0.50S+0.50P`, `G2=0.50S+0.25P+0.25Q`, `G3=0.75S+0.125P+0.125Q`, `G4=0.25S+0.375P+0.375Q`.
- Identity: `G2 - G1 = 0.25(Q - P)`.
- Leiden: undirected, modularity, resolution `1.0`, beta `0.01`, `n_iterations=-1`, singleton start, seeds `1–10`.
- Zero-total layers are marked unavailable — never redistribute weights silently.
- Never prefill manual review forms or fabricate human timings.
- Do not analyze CleanArchitecture Todo or Jellyfin during Stage 5.

## Next Stage
Stage 6 (independent evaluation data and manual validation) begins only after researcher review and protocol freeze approval.
