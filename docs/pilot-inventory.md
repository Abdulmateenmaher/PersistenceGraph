# Pilot Inventory Generation (Stage 5C, Table C9)

## Purpose

`inventory/pilot-inventory.json` is the required input of
`analysis/prepare_pilot_review.py` (Table C9 manual review package). Before
Stage 5C it had no generator: `scripts/run-pilot.ps1` ran extraction, graph
construction, partitioning and reproducibility replay, but never produced the
inventory, so the manual-review step could not run. The generator described
here closes that gap. It **never reruns extraction, graph construction or
partitioning** and it **never uses predicted persistence outcomes** to choose
review cases.

- Implementation: `analysis/persistence_graph/pilot_inventory.py`
- CLI: `python -m analysis.build_pilot_inventory`
- Windows wrapper: `scripts\build-pilot-inventory.ps1`
- Primary output: `inventory/pilot-inventory.json`
- Provenance output: `inventory/pilot-inventory-manifest.json`

## Inputs and validation

| Input | Validation |
|---|---|
| `--source-root` (pinned MyMeetings checkout) | directory exists; `git rev-parse HEAD` equals the pinned commit; `git status --porcelain` is empty (`--skip-git-validation` is for synthetic fixtures only) |
| `--extraction-dir` (existing Stage 1+2 artifacts) | contains `manifest.json`, `classes.jsonl`, `contexts.jsonl`; manifest `Counts.compileErrors` is `0`; `Notes` does not contain `incompleteBuild`; manifest `Commit` equals the pinned commit; every declared file exists under the source root |
| `--output-dir` | must be empty or nonexistent — existing research artifacts and human annotations are never overwritten |

The generator is independent of graph and partitioning outputs; it can run at
any time after extraction.

## Output schema

`pilot-inventory.json` — a list of records with genuine JSON booleans, fixed
key order, ordinal `relative_path` order:

```json
[
  {
    "relative_path": "src/Example/ExampleRepository.cs",
    "has_context_reference": true,
    "is_repository_or_service": true
  }
]
```

The schema is exactly the shape consumed by `pilot_review.PilotFileRecord`.
`analysis.persistence_graph.pilot_inventory.load_inventory_records` re-loads
and strictly validates the file: missing or unknown fields, non-boolean flags
(JSON `true`/`false` only — never `"true"` strings or numbers), absolute or
unsafe paths (`.`, `..`, empty segments, drive letters), non-`.cs` paths and
duplicate normalized paths are rejected before any review package is written.

## Frame and eligibility (file level)

Every `.cs` file under the source root (excluding `.git/`, `obj/`, `bin/`) is
considered. Exclusions are checked in strict precedence order (first match
wins, reason counted) and mirror `ProductionClassScanner.cs` plus
`protocol/source-exclusions.json`:

1. `testProject` — nearest ancestor directory with a `.csproj` whose project
   name contains `Tests` or references `Microsoft.NET.Test.Sdk`.
2. `generated` — file name matches the scanner pattern (`*.g.cs`,
   `*.Designer.cs`, `*.generated.cs`, `*.AssemblyAttributes.cs`,
   `AssemblyInfo.cs`).
3. `migrations` — a path segment is `Migrations`.
4. `startupSeeding` — file is `Startup.cs` or `Program.cs`.
5. `noProductionClass` — the file declares no production class in
   `classes.jsonl` (Roslyn evidence). Interfaces, record structs, enums and
   top-level-statements-only files land here.

Otherwise the file is **eligible**: exactly one inventory row per file,
regardless of persistence operations, extractor predictions, or keyword
searches. Group 3 therefore contains genuinely negative files. Predicted
outcomes (`operations.jsonl`, `writers-*.csv`) are never read by this
generator.

### File vs class eligibility

Eligibility is decided at **file** level; production-class evidence is
Roslyn-semantic (`classes.jsonl`). Multiple classes in one file produce one
row; partial classes produce one row per declaration file (Proposal §4.4
keeps both locations); nested classes share their file's single row. 877
production classes do **not** mean 877 files.

### Startup-seeding exclusion (resolved — enforced in the extractor since PR #8)

Resolved 2026-12-28 by researcher-approved PR #8 (merge `b84a696`):
`ProductionClassScanner.IsExcluded` now enforces `ReasonStartupSeeding` — a
class is excluded when **any** of its declarations is in a file named exactly
`Program.cs` or `Startup.cs` (case-insensitive), checked after `migrations`
in the precedence order above. The file-level rule is whole-file, so a
partial class with any declaration in an entry-point file is excluded
entirely; a class merely *named* `Program`/`Startup` but declared in another
file is **not** excluded. The manifest `Exclusions` list already advertised
`startupSeeding`; since PR #8 it is truthful, and the extractor and this
generator use the same filename set.

The generator's refusal is retained unchanged as stale-artifact protection:
if `classes.jsonl` declares a production class in an excluded file (for
example a pre-fix extraction such as `20261228_100816`, or any foreign/stale
artifact), the generator **refuses** with a clear error instead of silently
accepting an extraction inconsistent with the approved exclusions. The
remedy is always to re-run extraction against the pinned revision into a
**fresh** run-id directory — never to overwrite or reuse a historical run.

**Sanity note (run `20261228_122615`):** exclusion counts were
`noProductionClass: 109`, `startupSeeding: 3`, `testProject: 124`, and zero
`generated`/`migrations`. Checked against the committed tree at the pinned
commit `91c8ef24…` (`git ls-files`, 1062 `.cs` files): no `.cs` file has a
`Migrations` path segment (only `.sql` scripts under
`src/Database/…/Scripts/Migrations/`), and no `*.g.cs`/`*.Designer.cs`/
`*.generated.cs`/`*.AssemblyAttributes.cs` exists — the only generated-pattern
names are 6 `AssemblyInfo.cs` files inside test projects, counted under
`testProject` by precedence; the 3 entry-point files (API `Program.cs`,
API `Startup.cs`, `DatabaseMigrator/Program.cs`) match `startupSeeding: 3`.

## Classification (Table C9 groups)

- **`has_context_reference` (Group 1)** — the file's source with comments and
  string/char literals removed mentions a discovered `DbContext` simple type
  name (from `contexts.jsonl`) as a whole word: qualified (`Ns.Context`),
  `global::` forms, constructor-injection parameters, and `using` aliases
  whose target names a context. Bare `using Microsoft.EntityFrameworkCore;`,
  `DbSet<T>`/`SaveChanges` usage without naming a context, and receivers
  typed as non-context interfaces do **not** count. Whole-word matching
  prevents substring false positives (e.g. `MeetingsContextualPolicy`).
- **`is_repository_or_service` (Group 2)** — a production class declared in
  the file (Roslyn symbol or class/record declaration) has a simple name
  ending in `Repository` or `Service`, or its base list names a type ending
  in `Repository` or `Service` (e.g. `IOrderRepository`), or the file name
  stem ends in `Repository` or `Service`.
- **Group 3** — all remaining eligible production files.

Group assignment and selection reuse `pilot_review.classify_and_select`
unchanged: strict precedence Group 1 > Group 2 > Group 3, first four files
per group in ordinal relative-path order, maximum 12 selected, no duplicates,
no cross-group backfill, no random sampling. Shortfalls are reported in the
manifest (`group_counts_available` vs `group_counts_selected`), never
silently replaced.

### Documented classification limits

The source-text classifier deliberately prefers reproducibility over
Roslyn-semantic depth, with these recorded behaviors:

- Comments and string/char literals are stripped before matching, so they
  cannot establish a reference; interpolated/verbatim/raw literals and their
  interpolation holes are stripped as a whole.
- Context aliases via `using X = ...Context;` are resolved by name; DI
  constructor parameters count when their parameter type names a discovered
  context; a receiver typed as a repository/service interface does **not**
  count as a context reference unless a context type name appears.
- Interfaces/record structs are excluded from the frame before
  classification, so interface-typed members do not create false positives.

## Provenance manifest

`pilot-inventory-manifest.json` records: source repository identifier,
verified source commit, extraction manifest reference + SHA-256, generator
version, package version, eligibility/classification/normalization rules,
total eligible files, exclusion counts by reason, group counts
(available/selected), per-group limit, inventory file name, inventory
SHA-256, UTC generation timestamp, and a `manifest_deterministic_sha256`
computed **without** the volatile `generated_at_utc` key. Repeated
executions with identical inputs produce byte-identical inventory content
and identical deterministic hashes; only the timestamp differs.

## Commands

```powershell
# Independent inventory generation (extraction artifacts must already exist).
# Use a FRESH run-id directory from a post-fix extraction; never reuse the
# historical pre-fix run 20261228_100816 (its classes.jsonl still declares the
# API Program.cs entry-point class, so the generator correctly refuses it).
.\scripts\build-pilot-inventory.ps1 `
    -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd" `
    -ExtractionDir ".\artifacts\pilot\MyMeetings\<new-run-id>\extraction" `
    -OutputDir ".\artifacts\pilot\MyMeetings\<new-run-id>\inventory"

# Then the existing review package step
.\scripts\prepare-pilot-review.ps1 `
    -InventoryJson ".\artifacts\pilot\MyMeetings\<new-run-id>\inventory\pilot-inventory.json" `
    -OutputDir ".\artifacts\pilot\MyMeetings\<new-run-id>\manual-review"
```

`scripts\run-pilot.ps1` now also builds the inventory automatically after
partitioning, so a full pilot run ends with `inventory/` populated.

## Status

- Completed implementation + automated verification (Python; synthetic
  fixtures).
- **Real MyMeetings execution completed 2026-12-28 (researcher Windows
  machine), run `20261228_122615` (pilot of record):** inventory generated
  with 826 eligible files (groups available 32/1/793, selected 4/1/4) and
  the review package built successfully. The historical pre-fix run
  `20261228_100816` inventory refusal was verified against that run before
  the fix; its artifacts are preserved and must not be overwritten or reused.
