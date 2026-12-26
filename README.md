# PersistenceGraph
A persistence-aware weighted graph framework for identifying microservice boundaries in monolithic .NET applications using Roslyn, EF Core, and Leiden community detection.

## Setup
- .NET 10 SDK (`dotnet --list-sdks`); pinned packages in `src/PersistenceGraph.Extractor/PersistenceGraph.Extractor.csproj`.
- Python 3.12 venv: `analysis/.venv` with `igraph==0.11.9` (`analysis/requirements.txt`, lock `analysis/requirements.lock.txt`).
- Check: `analysis\.venv\Scripts\python.exe analysis/check_environment.py`.

## Build, test and replay
```bash
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln
dotnet test PersistenceGraph.sln
dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/Calls/Calls.csproj --case synthetic --out artifacts/dev/synthetic
dotnet test
```
Outputs land under `artifacts/` (git-ignored). PROGRESS.md records actual commands, versions, failures and next steps.
