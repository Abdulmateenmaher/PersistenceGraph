# Architecture

PersistenceGraph has two runtimes with a strict split of responsibility:

- **C# extractor** (`src/PersistenceGraph.Extractor`, CLI in `src/PersistenceGraph.Cli`) owns all
  source analysis. It loads a production .NET solution/project with Roslyn/MSBuild, finds the
  eligible production classes, records direct call sites, discovers EF Core `DbContext` mappings,
  and classifies persistence operations semantically. It writes 14 evidence files (Stage 1 + 2).
- **Python graph builder** (`analysis/persistence_graph`, CLI `python -m analysis.build_graphs`)
  owns only the approved mathematical model: raw layers, normalization, configurations G0–G4,
  edge differences, invariants, and structural connectivity. It never reads source code.

## C# extractor pipeline

```
WorkspaceLoader (MSBuildWorkspace, referenced projects loaded from SOURCE)
  -> ProductionClassScanner (eligible classes in root + referenced production projects)
  -> CallSiteWalker (direct call sites: invoke / ctor / propget / propset)
  -> DbContextDiscovery (contexts + mapped entities: DbSet props/fields, Set<T>(), fluent)
  -> PersistenceOperationDetector (semantic reads, Category A/B writes, U, Unsupported)
  -> ExtractionService (Rule E/T inventories, deterministic IDs, 14 exports, manifest)
```

Determinism rules that run through the whole extractor:

- Operation IDs (`op-0001…`) and evidence keys (`track-0001…`) are assigned **once**, after all
  findings are sorted by (file, span, category, context, entity, kind) — never per-visitor counters.
- Class identity is `Project|FullyQualifiedSymbol` from the owning project; cross-compilation
  matches require a unique fully-qualified-name + assembly match, otherwise the site is unresolved.
- Context/entity identity is always resolved from the actual receiver expression. The first
  matching `DbContext` is never guessed; unreliable cases become Category U records + diagnostics.
- Exports refuse to write into a non-empty output directory (evidence protection).

## Python pipeline

```
load_inputs (validate classes/calls/accesses/writers; Wi ⊆ Ai enforced)
  -> build_layers (sparse c_ij counts, Jaccard P/Q via inverted index, normalization, G0–G4)
  -> contrasts + identity check (G2−G1 = 0.25·(Q−P))
  -> verify_invariants (10 invariants, pass/fail with numeric detail)
  -> compute_connectivity (G0 components, groups A/B/C/D)
  -> write_exports (CSVs + graph-summary.json + graph-manifest.json with SHA-256 hashes)
```

All layers are sparse dictionaries keyed by class-index pairs (i<j); no dense N×N matrix is
ever built, and isolated classes remain nodes.

## Repository layout

| Path | Contents |
|---|---|
| `src/PersistenceGraph.Core` | Identity types (`ClassId`, `ContextId`, `EntityId`), records, enums |
| `src/PersistenceGraph.Extractor` | Loader, scanner, walker, EF discovery/detector, exports |
| `src/PersistenceGraph.Cli` | `extract` command |
| `tests/Fixtures/Calls|Features` | Stage 1 synthetic fixtures |
| `tests/Fixtures/EfCore` | Stage 2 synthetic EF Core fixture (Domain + App) |
| `analysis/persistence_graph` | Stage 3 graph construction |
| `analysis/tests` | Stage 3 acceptance tests (unittest, synthetic inputs) |
| `docs/` | This documentation set |
