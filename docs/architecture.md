# Architecture

PersistenceGraph has two runtimes with a strict split of responsibility:

- **C# extractor** (`src/PersistenceGraph.Extractor`, CLI in `src/PersistenceGraph.Cli`) owns all
  source analysis. It loads a production .NET solution/project with Roslyn/MSBuild, finds the
  eligible production classes, records direct call sites, discovers EF Core `DbContext` mappings,
  and classifies persistence operations semantically. It writes 14 evidence files (Stage 1 + 2).
- **Python graph builder** (`analysis/persistence_graph`, CLI `python -m analysis.build_graphs`)
  owns only the approved mathematical model: raw layers, normalization, configurations G0–G4,
  edge differences, invariants, and structural connectivity. It never reads source code.
- **Python partitioner** (same package, CLI `python -m analysis.partition_graphs`)
  consumes Stage 3 exports unchanged and owns only the approved Leiden configuration:
  strict graph loading/validation, igraph construction, seeded partitioning, canonical
  memberships, per-attempt ledger/diagnostics, and reproducibility checks. It uses the
  pinned python-igraph (>= Stage 4 only); without igraph it fails loudly, never approximately.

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

## Python partitioning pipeline (Stage 4)

```
load_graphs (nodes + 7 edge files; manifest SHA-256 and summary inventory verified;
             unavailable configurations preserved as unavailable)
  -> build_igraph_graph (undirected, ordinal vertex order, sorted endpoints, weight attr)
  -> partition_graph per seed (approved Leiden call; edgeless degenerate guard)
  -> canonicalize_membership (community id = lowest member class id; shape statistics)
  -> in-process replay + identical-graph + completeness checks (reproducibility-checks.json)
  -> write_partition_exports (memberships/communities/summary/ledger/diagnostics)
  -> partition-manifest.json (versions, Leiden config, input + deterministic-output hashes)
```

Partitioning is sequential in one process because igraph's RNG is process-global and
must be reset from the seed before every call (Proposal Section 4.10). Co-membership
comparisons use contingency counts, never dense matrices.

## Repository layout

| Path | Contents |
|---|---|
| `src/PersistenceGraph.Core` | Identity types (`ClassId`, `ContextId`, `EntityId`), records, enums |
| `src/PersistenceGraph.Extractor` | Loader, scanner, walker, EF discovery/detector, exports |
| `src/PersistenceGraph.Cli` | `extract` command |
| `tests/Fixtures/Calls|Features` | Stage 1 synthetic fixtures |
| `tests/Fixtures/EfCore` | Stage 2 synthetic EF Core fixture (Domain + App) |
| `analysis/persistence_graph` | Stage 3 graph construction + Stage 4 partitioning |
| `analysis/build_graphs.py` / `analysis/partition_graphs.py` | Stage 3 / Stage 4 CLIs |
| `analysis/tests` | Stage 3 + Stage 4 acceptance tests (unittest, synthetic inputs) |
| `scripts/run-synthetic.ps1` | One-click synthetic pipeline (Windows PowerShell) |
| `docs/` | This documentation set |

## Evaluation preparation and evidence separation

With `--documents` the extractor writes a new sidecar outside the 14-file extraction directory. It uses the same Roslyn workspace, source projects and class identities as the evidence export. It selects Release and disables OpenAPI generation for this opt-in path. Each document records the project, framework, declarations, handler roles, exclusions and SHA-256. A source mismatch or failed workspace cannot yield a valid frame.

`stage6_evidence.py` validates builds, file and class membership, linked documents, exposures, supported predictions and E/T inventories. It derives fixed writer profiles using Stage 3 structural counts. `review_lock.py` seals independent build, prediction, selection, review, resolution and module records. Only opaque files, index, instructions, package manifest and blank forms enter the reviewer tree. The analyst retains the mapping and digests. Reference labels remain outside the graph and partition pipelines.

`analysis.stage6` and `Complete-Stage6.ps1` expose safe checks, planning, labelled synthetic demonstrations and preview validation. The formal data subcommands fail before reading supplied paths. The plan has no live executor. See [interfaces](stage6-engineering-report.md) and [decision boundaries](stage6-readiness.md).
