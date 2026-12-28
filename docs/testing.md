# Testing

## C# tests (xUnit)

```powershell
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln
dotnet test PersistenceGraph.sln
```

| Suite | Covers |
|---|---|
| `PersistenceGraph.Core.Tests` | identity round-trips/validation (`ContextId`, `EntityId`, writer identity), record invariants |
| `CallsFixtureTests` | Stage 1 contract on `tests/Fixtures/Calls`: 3 classes / 3 sites / 1 interface unresolved, partial-class merge, determinism, solution+root selection |
| `FeaturesFixtureTests` | compound assignment get+set, property reads, ctor sites, compile-time virtual targets, self-calls, exclusions, sender/external unresolved |
| `EfCoreFixtureTests` | Stage 2 acceptance on `tests/Fixtures/EfCore`: discovery (3 contexts, 8 entity assignments), all 20 read + 18 Category-A families of the probe, writer dedup, Rule E/T inventories (68 operations = 36 reads + 26 A + 1 B + 4 U + 1 Unsupported; accesses 12/12; writers 5/6), tracked-episode evidence, no-tracking/save-order/context-instance negatives, join fan-out, local-variable tracing, cross-project resolution, raw SQL unsupported, global sequential IDs, JSONL/CSV shapes, determinism, overwrite protection, empty inventories on the non-EF fixture, fluent-Ignore/`[NotMapped]` properties excluded from tracked episodes (Stage 4 regression; 25 tests in this suite) |

All expected values are derived by hand from the fixture sources, not from the extractor.

## Python tests (unittest)

```bash
python -m unittest discover -s analysis/tests -v
```

224 tests in the Stage 5C sandbox run (223 executed + 1 skipped: the dotnet
end-to-end test, skipped only when no .NET SDK is present; on the researcher
machine it runs). Without igraph installed, the igraph-dependent tests skip and
the remaining pass; with igraph 0.11.9 all run.

| Suite | Covers |
|---|---|
| `test_graph_construction` (33) | Stage 3: mathematical acceptance fixture (exact S/P/Q/G1/G2 and Σ\|G2−G1\| = 1/3), empty/single-isolated/disconnected/zero-persistence/identical-P,Q cases, duplicate and self call sites, connectivity groups A–D, same-entity-different-contexts distinctness, sparse-vs-brute-force Jaccard, Rule E/T invariance, malformed-input and overwrite failures, byte-identical reruns, manifest hashes, edge-difference rows — plus Stage 4 review regressions: missing/extractor-manifest compile-errors/incompleteBuild/class-count mismatches rejected |
| `test_membership` (20) | canonical community ids (lowest member), renumbered-equivalence, singleton/collapsed/all-singleton stats, median `.5` case, one-class and empty memberships, rejection of malformed memberships, co-membership difference counts vs brute force on random partitions |
| `test_leiden` (31) | two strong groups, disconnected components, isolated singletons, one-class/empty/edgeless graphs, same-seed determinism after intervening calls, identical graphs under shuffled edge input, uniform weight rescaling, seed validation, edge validation (negative/zero/NaN/inf/self/duplicate incl. reversed/unknown), graph-loader validation (hash tamper, summary count mismatch, missing available file, unavailable preservation, empty node set) |
| `test_partition_pipeline` (14) | end-to-end hand-built graphs (70-attempt shape at smaller seed counts), unavailable rows preserved, single-config/seed selection, attempt numbering, output protection, Stage 3 integration (real `build_graphs` → partitions), seed/config parsing + CLI exit codes (0/2, `--help`), fresh-process reproducibility (two interpreter subprocesses, byte-identical deterministic files, ledger equal ignoring durations), dotnet extraction→partition when an SDK is present (skipped otherwise) |
| `test_pilot_diagnostics` (31) | Stage 5C: header-based CSV parsing of the actual exporter schema (access 4-column, writer 5-column), Rule E/T writer CSVs, access inventories, five-column writer relationships, multiple supporting operation IDs, duplicate writer relationships, identical entity names in different contexts, reordered columns, UTF-8 BOM, CRLF endings, empty inventories, missing headers, empty class/entity identifiers, incorrect rule values, malformed rows, unknown context references, quoted values, invalid operation references, duplicate headers, inconsistent entity-to-context mappings, compatibility with existing extraction outputs (end-to-end through `write_diagnostic_reports`), writer-inventory reconstruction from `operations.jsonl`, Q-layer metrics, repository-example dedup, overwrite protection |
| `test_pilot_review` (8) | Table C9 group precedence, ordinal sorting, per-group limit of 4, max 12 total, no duplicates, context-reference precedence, duplicate/empty-path rejection, strictly blank forms, overwrite refusal, generated-guide Attach/AttachRange correction |
| `test_pilot_inventory` (65) | Stage 5C pilot inventory generation: valid generation + manifest, genuine JSON booleans and fixed key order, missing source root / extraction dir / artifacts, source-commit mismatch (git), dirty checkout (git), extraction-commit mismatch, compile-error and incompleteBuild rejection, non-empty output refusal, extraction manifest SHA-256, declarations outside/missing from checkout, startupSeeding consistency refusal, interface-only/migrations/Startup/test-project/generated exclusions, context-reference classification incl. comments/strings/bare-EF/alias/qualified/whole-word cases, repository/service classification incl. base-list, multiple/partial/nested classes, group precedence + mutual exclusivity, ordinal order, group counts, fewer-than-four reporting (no backfill), max 12, strict inventory schema (missing/unknown fields, string booleans, duplicates, unsafe paths, non-.cs), loader errors, determinism (byte-identical reruns, timestamp isolation), end-to-end inventory -> review package with strictly blank forms, overwrite refusal, Attach protocol/documentation consistency, comment/string stripping |
| `test_workload` (18) | Table C9 `cap = min(15, floor(B/(k*m)))`: standard/clamped/exactly-one/below-one caps, `k != 4`, zero-duration ignoring, missing durations, incomplete reviews, negative budget/cells/durations, non-finite durations, pauses excluded from the median, CSV loading and duplicate `file_id` rejection |
| `test_protocol` (4) | protocol fingerprint determinism and validation against implemented constants |

Leiden expectations are derived from graph construction (strong vs negligible
weights, disconnected components), never from recorded algorithm output, and no
test tunes resolution/beta/iterations.

## End-to-end replay (synthetic)

```powershell
dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/EfCore/EfCore.App/EfCore.App.csproj --case efcore --out artifacts/dev/efcore
python -m analysis.build_graphs --input artifacts/dev/efcore --output artifacts/dev/graphs --case efcore
python -m analysis.partition_graphs --input artifacts/dev/graphs --output artifacts/dev/partitions --case efcore --seeds 1-10
```

or the one-click `scripts\run-synthetic.ps1` (adds a fresh-process replay +
hash comparison). See `docs/windows-powershell-guide.md`.

## Environment note

The Stage 5C development sandbox has no .NET SDK and blocked Microsoft/NuGet
hosts (verification used CPython 3.11.2 with pinned igraph 0.11.9): all 224
Python tests above were executed there (1 skipped — the dotnet end-to-end
test), and the C# solution remains to be built/tested on the researcher machine.
The researcher-reported 2026-12-28 local results (C# 61/61, Python 224/224 with
0 skipped, invariants 10/10, synthetic counts) are recorded separately in
PROGRESS.md as reported — not reproduced — results. The 2026-12-28
startup-seeding follow-up adds 2 C# tests (63 hand-counted in total:
Core 19 + Calls 4 + Features 8 + EfCore 30 + StartupSeeding 2) which are
**pending** the researcher's Windows `dotnet test` run; the Python re-run in
that session reproduced Ran 224, OK (skipped=1, no .NET SDK in the sandbox).
See PROGRESS.md for the exact pending Windows commands. No test result is
claimed as executed unless it was actually run in this session.
