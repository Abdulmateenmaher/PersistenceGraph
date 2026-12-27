# PersistenceGraph
A persistence-aware weighted graph framework for identifying microservice boundaries in monolithic .NET applications using Roslyn, EF Core, and Leiden community detection (MSCS research).

## What is implemented
- **Stage 1 (C#)**: eligible production classes + direct call sites (`classes.jsonl`, `calls.jsonl`, `unresolved.jsonl`, `manifest.json`), multi-project aware, deterministic.
- **Stage 2 (C#)**: EF Core contexts/entities discovery, semantic reads, Category A/B writes, unresolved/unsupported classification, Rule E/T inventories, full evidence exports (14 files). See `docs/ef-core-extraction.md`.
- **Stage 3 (Python)**: raw layers, normalization, configurations G0–G4 (Rule T primary, Rule E replay), edge differences with the `G2−G1 = 0.25(Q−P)` identity check, 10 invariants, G0 connectivity groups A–D, hashed exports. See `docs/graph-construction.md` and `docs/mathematical-model.md`.
- **Not yet**: Leiden clustering (Stage 4), any real-codebase pilot. Synthetic fixtures only.

## Setup
- .NET 10 SDK (`dotnet --list-sdks`); pinned packages in `src/PersistenceGraph.Extractor/PersistenceGraph.Extractor.csproj`.
- Python 3.12 venv: `analysis/.venv` with `igraph==0.11.9` (`analysis/requirements.txt`, lock `analysis/requirements.lock.txt`) — only needed from Stage 4; Stage 3 uses the standard library.
- Check: `analysis\.venv\Scripts\python.exe analysis/check_environment.py` (Windows) or `python3 analysis/check_environment.py`.

## Build, test and replay
```powershell
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln
dotnet test PersistenceGraph.sln
dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/EfCore/EfCore.App/EfCore.App.csproj --case efcore --out artifacts/dev/efcore
python -m analysis.build_graphs --input artifacts/dev/efcore --output artifacts/dev/graphs --case efcore
python -m unittest discover -s analysis/tests -v
```
Outputs land under `artifacts/` (git-ignored). PROGRESS.md records actual commands, versions, failures and next steps — including the pending first C# build of the Stage 2 code (see its environment note).

## Documentation
`docs/architecture.md` · `docs/extraction-rules.md` · `docs/ef-core-extraction.md` · `docs/graph-construction.md` · `docs/mathematical-model.md` · `docs/data-dictionary.md` · `docs/known-limitations.md` · `docs/testing.md`
