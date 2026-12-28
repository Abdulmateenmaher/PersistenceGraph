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

98 tests in the Stage 4 sandbox run (97 executed + 1 skipped: the dotnet
end-to-end test, skipped only when no .NET SDK is present; on the researcher
machine it runs). Without igraph installed, the 28 igraph-dependent tests skip
and the remaining 70 pass; with igraph 0.11.9 all run.

| Suite | Covers |
|---|---|
| `test_graph_construction` (33) | Stage 3: mathematical acceptance fixture (exact S/P/Q/G1/G2 and Σ\|G2−G1\| = 1/3), empty/single-isolated/disconnected/zero-persistence/identical-P,Q cases, duplicate and self call sites, connectivity groups A–D, same-entity-different-contexts distinctness, sparse-vs-brute-force Jaccard, Rule E/T invariance, malformed-input and overwrite failures, byte-identical reruns, manifest hashes, edge-difference rows — plus Stage 4 review regressions: missing/extractor-manifest compile-errors/incompleteBuild/class-count mismatches rejected |
| `test_membership` (20) | canonical community ids (lowest member), renumbered-equivalence, singleton/collapsed/all-singleton stats, median `.5` case, one-class and empty memberships, rejection of malformed memberships, co-membership difference counts vs brute force on random partitions |
| `test_leiden` (31) | two strong groups, disconnected components, isolated singletons, one-class/empty/edgeless graphs, same-seed determinism after intervening calls, identical graphs under shuffled edge input, uniform weight rescaling, seed validation, edge validation (negative/zero/NaN/inf/self/duplicate incl. reversed/unknown), graph-loader validation (hash tamper, summary count mismatch, missing available file, unavailable preservation, empty node set) |
| `test_partition_pipeline` (14) | end-to-end hand-built graphs (70-attempt shape at smaller seed counts), unavailable rows preserved, single-config/seed selection, attempt numbering, output protection, Stage 3 integration (real `build_graphs` → partitions), seed/config parsing + CLI exit codes (0/2, `--help`), fresh-process reproducibility (two interpreter subprocesses, byte-identical deterministic files, ledger equal ignoring durations), dotnet extraction→partition when an SDK is present (skipped otherwise) |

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

The Stage 4 development sandbox had no .NET SDK and blocked Microsoft/NuGet
hosts (CPython 3.12 also unavailable; verification used CPython 3.11.2 with
pinned igraph 0.11.9): all 98 Python tests above were executed there (1
skipped), and the C# fluent-Ignore fix + its regression test remain to be
verified by the researcher's local green run (61 C# tests expected). The
researcher-reported 2026-12-28 local results (C# 60/60 at handover, Python
29/29 then, invariants 10/10, synthetic counts) are recorded separately in
PROGRESS.md as reported — not reproduced — results. See PROGRESS.md for exact
pending commands.
