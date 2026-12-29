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

281 tests in the Stage 5-final sandbox run (280 executed + 1 skipped: the dotnet
end-to-end test, skipped only when no .NET SDK is present; on the researcher
machine it runs). After Stage 6 engineering the suite is 377 tests (375 executed
+ 2 skipped in the sandbox: dotnet end-to-end and live PowerShell parse). Without igraph installed, the igraph-dependent tests skip and
the remaining pass; with igraph 0.11.9 all run. The Stage 5-final phase added new
suites for form validation, timer, reconciliation and readiness, plus a historical
distribution sampling test (269), and the Windows PowerShell compatibility session
added `test_powershell_stage5_scripts` (11), plus the inventory-as-list regression test in `test_stage5_readiness` (1), bringing the total to 281.

| Suite | Covers |
|---|---|
| `test_graph_construction` (33) | Stage 3: mathematical acceptance fixture (exact S/P/Q/G1/G2 and Σ\|G2−G1\| = 1/3), empty/single-isolated/disconnected/zero-persistence/identical-P,Q cases, duplicate and self call sites, connectivity groups A–D, same-entity-different-contexts distinctness, sparse-vs-brute-force Jaccard, Rule E/T invariance, malformed-input and overwrite failures, byte-identical reruns, manifest hashes, edge-difference rows — plus Stage 4 review regressions: missing/extractor-manifest compile-errors/incompleteBuild/class-count mismatches rejected |
| `test_membership` (20) | canonical community ids (lowest member), renumbered-equivalence, singleton/collapsed/all-singleton stats, median `.5` case, one-class and empty memberships, rejection of malformed memberships, co-membership difference counts vs brute force on random partitions |
| `test_leiden` (31) | two strong groups, disconnected components, isolated singletons, one-class/empty/edgeless graphs, same-seed determinism after intervening calls, identical graphs under shuffled edge input, uniform weight rescaling, seed validation, edge validation (negative/zero/NaN/inf/self/duplicate incl. reversed/unknown), graph-loader validation (hash tamper, summary count mismatch, missing available file, unavailable preservation, empty node set) |
| `test_partition_pipeline` (14) | end-to-end hand-built graphs (70-attempt shape at smaller seed counts), unavailable rows preserved, single-config/seed selection, attempt numbering, output protection, Stage 3 integration (real `build_graphs` → partitions), seed/config parsing + CLI exit codes (0/2, `--help`), fresh-process reproducibility (two interpreter subprocesses, byte-identical deterministic files, ledger equal ignoring durations), dotnet extraction→partition when an SDK is present (skipped otherwise) |
| `test_pilot_diagnostics` (31) | Stage 5C: header-based CSV parsing of the actual exporter schema (access 4-column, writer 5-column), Rule E/T writer CSVs, access inventories, five-column writer relationships, multiple supporting operation IDs, duplicate writer relationships, identical entity names in different contexts, reordered columns, UTF-8 BOM, CRLF endings, empty inventories, missing headers, empty class/entity identifiers, incorrect rule values, malformed rows, unknown context references, quoted values, invalid operation references, duplicate headers, inconsistent entity-to-context mappings, compatibility with existing extraction outputs (end-to-end through `write_diagnostic_reports`), writer-inventory reconstruction from `operations.jsonl`, Q-layer metrics, repository-example dedup, overwrite protection |
| `test_pilot_review` (9) | Table C9 group precedence, ordinal sorting, per-group limit of 4, max 12 total, no duplicates, context-reference precedence, duplicate/empty-path rejection, strictly blank forms, overwrite refusal, generated-guide Attach/AttachRange correction |
| `test_pilot_inventory` (65) | Stage 5C pilot inventory generation: valid generation + manifest, genuine JSON booleans and fixed key order, missing source root / extraction dir / artifacts, source-commit mismatch (git), dirty checkout (git), extraction-commit mismatch, compile-error and incompleteBuild rejection, non-empty output refusal, extraction manifest SHA-256, declarations outside/missing from checkout, startupSeeding consistency refusal, interface-only/migrations/Startup/test-project/generated exclusions, context-reference classification incl. comments/strings/bare-EF/alias/qualified/whole-word cases, repository/service classification incl. base-list, multiple/partial/nested classes, group precedence + mutual exclusivity, ordinal order, group counts, fewer-than-four reporting (no backfill), max 12, strict inventory schema (missing/unknown fields, string booleans, duplicates, unsafe paths, non-.cs), loader errors, determinism (byte-identical reruns, timestamp isolation), end-to-end inventory -> review package with strictly blank forms, overwrite refusal, Attach protocol/documentation consistency, comment/string stripping |
| `test_workload` (18) | Table C9 `cap = min(15, floor(B/(k*m)))`: standard/clamped/exactly-one/below-one caps, `k != 4`, zero-duration ignoring, missing durations, incomplete reviews, negative budget/cells/durations, non-finite durations, pauses excluded from the median, CSV loading and duplicate `file_id` rejection |
| `test_protocol` (4) | protocol fingerprint determinism and validation against implemented constants |
| `test_pilot_review_validation` (19) | Stage 5-final form validation: blank/structure-only vs completed modes, multiple operations per file, negative files, missing evidence, unknown IDs, inconsistent path/group, contradictory positive+negative decisions, duplicate operation annotations, invalid operation families, unsupported/unresolved labels preserved, explicit negative decision required, duplicate/missing timing rows, invalid timestamps, negative and inconsistent active durations, identified-operations and negative-indicator cross-checks, zero-duration handling |
| `test_pilot_timer` (14) | Stage 5-final timer: start/pause/resume/finish, in-progress pause subtraction, no double subtraction, double-start refusal, finish-before-start refusal, invalid resume/pause, state persistence across invocations, finished-timing overwrite protection, reset+archive, timing-row update preserving unrelated rows and encoding, force replacement |
| `test_reconciliation` (7) | Stage 5-final reconciliation: exact matches, metrics withheld without matching-rule approval, unmatched human = false negative, unmatched automated = false positive, archive preserves original annotations + fingerprints, undefined metrics not substituted, line-tolerance matching |
| `test_stage5_readiness` (5) | Stage 5-final readiness: missing local artifacts reported pending (not success), full-run engineering checks pass while researcher decisions remain pending, incomplete human review blocks human validation, readiness report writing, prevention of false Stage 5 completion, inventory-as-list (real production format) handled without AttributeError |
| `test_powershell_stage5_scripts` (11) | Stage 5 Windows PowerShell fixes: all `.ps1` scripts pure ASCII (Defect 1 root cause — em dash / cp1252 string-break in PS 5.1), no cp1252 delimiter bytes, no em/en/smart dashes, no BOM; Readiness mode verifies both `stage5-readiness.json`/`.md` before success (Defect 2), Guided mode verifies too, fall-through is a hard failure not false success; runtime smoke tests of the readiness CLI writing both files, missing run dir → pending not crash, unwritable output → exit 2 error propagation |
| `test_stage6_cases` (11) | Stage 6 case configs (Table C4 commits/build projects), override validation, real-git commit MATCH/MISMATCH/UNAVAILABLE, file eligibility, compilation-manifest pending states, output protection, DRAFT gate with unchanged fingerprint |
| `test_formal_sampling` (13) | Jellyfin four-cell classification (C1-C4, k=4 hand frame), keyword case-insensitivity + mapped set names, known-example exclusion, stdlib `Random(13013)` shuffle reference, draw without replacement, pending-cap (no invented median), worked cap 11 (B=900,k=4,m=20), empty frame; Todo census known-subset separation |
| `test_reviewer_package` (6) | Blinded forms strictly blank, no group/cell/keyword/prediction columns, opaque REV ids, analyst mapping outside reviewer dir (inside rejected), overwrite/missing-source refusal, leakage scanner clean + planted-leak detection |
| `test_reference_labels` (7) | Coverage 3/5, conflict->ambiguous, unknown/duplicate reporting; separation 1/1, mixing 1/2 hand pairs; missing categories unavailable; CSV/JSON loading |
| `test_graph_compare` (7) | Hand contrast (1 added/1 removed/1 changed, sum 0.75), identical graphs, empty-union mean/max undefined, unavailable not zero-filled, identity deviation 0.5 fixture, empty Q layer |
| `test_connectivity_report` (7) | Components [2,2,1], groups A-D hand fixtures incl. spanning+isolated-writer overlap, writer-pair reachability, mediator diagnostics never become G0 edges, CSV roundtrip |
| `test_community_diagnostics` (8) | Sizes [2,2], crossing rate 1/6 (call sites), split 1/3, subsets B/C/D, reader separation 1/2, collapsed/all-singleton/zero-denominator edges, unavailable attempts preserved |
| `test_randomization` (8) | Seed formula (A,g2,s1 -> 1010201), size-vector preservation (50 seeds), type-7 percentiles (p97.5=0.925), MCSE 0.25 hand fixture, unavailable counted, deterministic rerun |
| `test_paired_statistics` (6) | Per-config medians/counts, matched-seed diff -0.2 (-20pp) with unavailable seed unmatched, membership change 4/6, cases never pooled, duplicate rejection, no p-value fields |
| `test_experiment_plan` (6) | 140 rows A01-SG0-01..B10-EG2-01 blank results, ID validation, duplicate/gap detection, overwrite refusal, safe resume (first success), DRAFT execution blocking |
| `test_stage6_reporting` (10) | Environment/fingerprint manifest, synthetic banner, blank C11 rows, markdown unavailable rendering, readiness BLOCKED + D1-D7 pending + Stage 5 deferred, CLI preflight/gate/plan/synthetic/validate-labels |
| `test_powershell_stage6_script` (7) | `Complete-Stage6.ps1` pure ASCII/no BOM, five safe modes, `analysis.stage6` delegation + casing, `$LASTEXITCODE`/output verification, no bypass tokens; live parse skipped without pwsh |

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
test). The researcher-reported 2026-12-28 local results (previously C# 61/61,
Python 224/224 with 0 skipped, invariants 10/10, synthetic counts) are recorded
in PROGRESS.md as reported results. **Updated 2026-12-28 (Stage 5-final session):** Python `Ran 281 tests, OK`
(skipped=1, the dotnet end-to-end test; no .NET SDK in the sandbox). The C#
baseline remains the researcher-verified 63/63 from PR #8. **Previously, after
PR #8 merge, researcher Windows terminal:** `dotnet test PersistenceGraph.sln -c Release`
→ total 63, failed 0, succeeded 63, skipped 0 — the 2 startup-seeding tests are
now researcher-verified included in the 63 (Core 19 + Calls 4 + Features 8 +
EfCore 30 + StartupSeeding 2); Python `Ran 224 tests, OK` with 0 skipped (the
dotnet end-to-end test ran); `verify_protocol` valid with the unchanged
fingerprint. No test result is claimed as executed unless it was actually run
in the session/machine recorded.

## Stage 5 Windows verification on 29 December 2026

Run `analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests` from the project root. The Windows run passed 291 tests with zero failures and zero skips. Ten tests were added to the 281-test baseline. Three in `test_windows_review.py` launch Windows PowerShell 5.1 with temporary packages, a disposable Git checkout, a fixture-specific pin in a copied script and a stub editor command. They exercise native argument passing, prompts, pause and recovery, resets, skips, multiple annotations, a negative file, read-only validation, workload, reconciliation gates, preservation and report generation. A real Guided invocation reached the first prompt with a clean pinned source. Actual editor opening awaits confirmation.

`dotnet build -c Release` completed with 12 NU1900 warnings about an unavailable vulnerability feed and zero errors. `dotnet test -c Release` aborted at the VSTest connection timeout before reporting results. A local untracked harness invoked `Xunit.Runners.AssemblyRunner.WithoutAppDomain` on the two Release assemblies. Core passed 19 and Extractor passed 44, with no failures or skips. These are xUnit results. Standard VSTest transport remains unverified in this sandbox.

## Deferred review and Stage 6 preparation

The Windows checkpoint on 29 December 2026 passed all 297 discovered Python tests. `test_stage5_readiness.py` verifies that deferral stays blocking and applies only to the associated run and draft. `test_review_packet.py` uses invented paths and checks the presentation order, UTF-8 CSV, duplicate paths and exclusion of private inputs. The in-memory writer neither reads formal cases nor draws a sample. No C# source changed at this checkpoint.

## Integrated Stage 6 Windows verification

The integrated local suite passed 429 Python tests and 64 C# tests via VSTest with zero failures and zero skips. These results supersede the historical environment notes above. See [reproduction commands](stage6-local-verification.md).

| Suite | Additional coverage |
|---|---|
| StartupSeedingFixtureTests | Separate compiled-document manifest, excluded partial, source hash and overwrite refusal |
| test_stage6_evidence | Temporary Git and .NET projects, restore plus two builds, linked and partial files, exposure accounting, stale inputs, pinned-case guard, four-cell maximum and empty cells |
| test_review_lock | Blinding and replay, complete evidence, negative and multiple rows, second review, resolution, digest protection and handoff |
| test_stage6_integration | Fresh paths with spaces, all five modes under Windows PowerShell and pwsh, dry-run safety, retry IDs, blocked formal inputs, fixed groups, size controls and paired statistics |

The tests never need pilot inputs or a formal source tree. Previous Windows case-recovery tests intentionally manipulate only disposable state. Their fixture identities and negative indicators must match their generated timing rows.
