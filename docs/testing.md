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
| `EfCoreFixtureTests` | Stage 2 acceptance on `tests/Fixtures/EfCore`: discovery (3 contexts, 8 entity assignments), all 20 read + 18 Category-A families of the probe, writer dedup, Rule E/T inventories (68 operations = 36 reads + 26 A + 1 B + 4 U + 1 Unsupported; accesses 12/12; writers 5/6), tracked-episode evidence, no-tracking/save-order/context-instance negatives, join fan-out, local-variable tracing, cross-project resolution, raw SQL unsupported, global sequential IDs, JSONL/CSV shapes, determinism, overwrite protection, empty inventories on the non-EF fixture |

All expected values are derived by hand from the fixture sources, not from the extractor.

## Python tests (unittest, no third-party packages)

```bash
python -m unittest discover -s analysis/tests -v
```

29 tests: the mathematical acceptance fixture (exact S/P/Q/G1/G2 and Σ|G2−G1| = 1/3),
empty/single-isolated/disconnected/zero-persistence/identical-P,Q cases, duplicate and
self call sites, connectivity groups A–D, same-entity-different-contexts distinctness,
sparse-vs-brute-force Jaccard equivalence, Rule E/T invariance, malformed-input and
overwrite-protection failures, byte-identical reruns, manifest hashes, edge-difference rows.

## End-to-end replay (synthetic)

```powershell
dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/EfCore/EfCore.App/EfCore.App.csproj --case efcore --out artifacts/dev/efcore
python -m analysis.build_graphs --input artifacts/dev/efcore --output artifacts/dev/graphs --case efcore
```

## Environment note

The Stage 2/3 development sandbox had no .NET SDK and blocked NuGet/Microsoft hosts:
C# changes were syntax-checked (tree-sitter C# grammar) and statically reviewed, and all
Python tests were executed (29 passing). The C# suites must be run on a machine with the
.NET 10 SDK to close the Stage 2 gate; see PROGRESS.md for the exact pending commands.
