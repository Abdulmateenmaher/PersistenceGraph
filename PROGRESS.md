# PersistenceGraph progress

## Current checkpoint | 29 December 2026

**Stage 7 engineering verified on Windows.** The current [handover](STAGE7_HANDOVER.md) links the [traceability matrix](docs/stage7-engineering-report.md) and [reproduction steps](docs/stage7-local-verification.md). The synthetic suite passed 64 C# and 474 Python tests. The empirical gate remains closed.

**Stage 7 independently re-verified on Linux (29 December 2026).** Python 3.11.2 with igraph 0.11.9 passed 469 Python tests (12 platform-gated skips for .NET/PowerShell, 0 failures) and reproduced the synthetic evidence package byte-identically in a fresh process; the `formal` mode refusal and protocol fingerprint `72df430c…` were re-confirmed. This pass fixed a Python <3.12 `Path.is_junction` portability error in `analysis/stage7.py`, added static Stage 7 PowerShell-contract tests (481 Python tests collected) and created the previously missing [STAGE7_HANDOVER.md](STAGE7_HANDOVER.md). See the Linux section in [local verification](docs/stage7-local-verification.md). C# on Linux remains unverified.

**Final engineering audit (29 December 2026).** A pre-experiment audit on branch `arena/f70ce6d0-persistencegraph` (from merged PR #18, `ed8be79`) added GitHub CI (Python 3.11/3.12 × Ubuntu/Windows, .NET 10 Release on Windows, Stage 7 wrapper under PowerShell 5.1 and 7, hygiene guards), a version-aware .NET SDK 10 test gate, synthetic scalability benchmarks (`analysis/benchmark_synthetic.py`) and Stage 7 failure-mode tests. Consolidated findings: [final audit](docs/final-engineering-audit.md), [traceability matrix](docs/research-traceability-matrix.md), [performance report](docs/synthetic-performance-report.md), [Stage 8 plan](docs/stage8-execution-plan.md), [readiness](docs/pre-experiment-readiness.md). Engineering is ready; formal execution remains BLOCKED_BY_PROTOCOL with the fingerprint unchanged.

**Earlier Stage 6 integration.** The integrated D: feature branch includes `a888d2c` and the seven local C: commits through `1488ead`. See [handover](STAGE6_HANDOVER.md), [requirements trace](docs/stage6-engineering-report.md) and [verification](docs/stage6-local-verification.md). Earlier sync warnings and test counts below are historical.

**Stage 5 engineering preserved. Human validation DEFERRED. D1 through D7 PENDING. Protocol DRAFT.** This checkpoint supersedes earlier acceptance for all seven decisions. Historical records remain available. No formal evaluation or protocol freeze is authorized.

- Run `20261228_122615` retains its original selection. Two files have finished timings, the third file has a partial annotation and a paused timer, and six remain unstarted. Private observations and durations stay outside Git.
- On a separate copy, the paused state resumed and paused again while retaining the same file, start time and accumulated active time. Compare hashes and follow the [recovery instructions](docs/stage5-local-completion-guide.md#deferred-checkpoint-recovery) only after explicit resumption. Use the current private working package, not an older baseline.
- The remaining human annotations, completed validation, final disclosure, workload decision and reconciliation are deferred. No interim observation establishes a final workload estimate. D7 must be decided before comparison. Preserve prior AI exposure and repeat timing limitations.
- The draft fingerprint remains `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`. The [decision register](docs/stage5-researcher-decisions.md) remains open. The [Stage 6 engineering plan](docs/stage6-engineering-plan.md) uses the accepted v3 final PDF located in Downloads. Only decision-independent synthetic engineering is in scope.

The new reviewer index emits only display order and relative path from an already ordered sequence. All 297 Python tests passed on Windows, including synthetic integration tests. No formal data was used. The review timer remained paused throughout verification.

## Historical record for stages 0 and 1

Stage: 0 (reproducible setup) and 1 (extract direct dependencies), implemented 2026-12-26 in one coding session.
Protocol: PersistenceGraph_Implementation_Plan.md, start-here first prompt, stages 0 and 1 only.
Accepted PDF `Abdulmatin_Maher_MSCS_Proposal_v3_Final(1).pdf` was not present on this machine (only older drafts in D:\xps\Documents\Thesis). Sections 4-6 / Appendices A-C were therefore not cross-checked; stage 0/1 work followed the plan's own checklists. Older drafts were not used as protocol.

## Environment (recorded, dotnet --info / systeminfo / git --version)
- .NET SDKs installed: 7.0.410, 8.0.425, 10.0.402; `dotnet --version` = 10.0.402; runtime 10.0.13; MSBuild 18.9.15; RID win-x64.
- OS: Windows 11 Pro 10.0.26300 x64, 1 socket, 24 logical processors, ~32 GB RAM (33752997888 bytes total physical).
- git 2.56.0.windows.2. Python 3.12.10 installed via winget (Python.Python.3.12 3.12.10) because only 3.15.2 was present; plan pins CPython 3.12.
- analysis/.venv created with python312; igraph==0.11.9 installed from PyPI (wheel igraph-0.11.9-cp39-abi3-win_amd64.whl); underlying C library version recorded by analysis/check_environment.py: python_igraph=0.11.9, igraph_c_library=0.10.16, leiden_available=True.
- Python lock: analysis/requirements.txt (igraph==0.11.9), analysis/requirements.lock.txt (igraph==0.11.9, texttable==1.7.6).
- C# pins (dotnet list package, actual resolved): Microsoft.Build.Locator 1.11.2; Microsoft.CodeAnalysis 5.13.0; Microsoft.CodeAnalysis.CSharp 5.13.0; Microsoft.CodeAnalysis.CSharp.Workspaces 5.13.0; Microsoft.CodeAnalysis.Workspaces.MSBuild 5.13.0; Microsoft.Build.Framework/StringTools/Utilities.Core 18.7.1 (ExcludeAssets=runtime, PrivateAssets=all per MSBL001); tests Microsoft.NET.Test.Sdk 18.13.0, xunit 2.9.3, xunit.runner.visualstudio 2.8.2.

## Files changed (this session)
src/PersistenceGraph.Core (ClassId.cs SiteId.cs SourceLocation.cs ClassRecord.cs CallSiteRecord.cs UnresolvedRecord.cs Manifest.cs + csproj), src/PersistenceGraph.Extractor (WorkspaceLoader.cs ProductionClassScanner.cs CallSiteWalker.cs ExtractionService.cs + csproj), src/PersistenceGraph.Cli (Program.cs + csproj), tests fixtures tests/Fixtures/Calls (A.Part1.cs A.Part2.cs B.cs C.cs Calls.csproj Calls.sln), tests/Fixtures/Features (Exclusions.cs Properties.cs Constructors.cs Virtual.cs SelfExternal.cs Features.csproj), tests/PersistenceGraph.Core.Tests/CoreRecordTests.cs, tests/PersistenceGraph.Extractor.Tests (CallsFixtureTests.cs FeaturesFixtureTests.cs), PersistenceGraph.sln, .gitignore, README.md, analysis/requirements*.txt analysis/check_environment.py, PROGRESS.md. Existing README/LICENSE/.gitignore preserved; PersistenceGraph_Implementation_Plan.md left untracked (researcher saves it; no commit was requested).

## Exact commands (actual, exit status)
- `winget install --id Python.Python.3.12 --version 3.12.10 -e --accept-source-agreements` -> Successfully installed (exit 0).
- `python312 -m venv analysis/.venv` exit 0; `analysis/.venv/Scripts/python.exe -m pip install --quiet igraph==0.11.9` exit 0.
- `analysis/.venv/Scripts/python.exe analysis/check_environment.py` exit 0, output above.
- `dotnet restore PersistenceGraph.sln` exit 0 (all projects restored).
- `dotnet build PersistenceGraph.sln` -> first run FAILED 3 errors MSBL001 (Microsoft.Build.Framework 18.7.1 without ExcludeAssets=runtime PrivateAssets=all) in Cli/Extractor/Extractor.Tests; fixed by pinning Microsoft.Build.Framework 18.7.1, Microsoft.NET.StringTools 18.7.1, Microsoft.Build.Utilities.Core 18.7.1 with ExcludeAssets=runtime PrivateAssets=all; then CS0102 Unresolved duplicate, CS0115 VisitAssignment/VisitUnary no override (renamed VisitSimpleAssignment/VisitCompoundAssignment/VisitCoalesceAssignment/VisitDeconstructionAssignment/VisitIncrementOrDecrement/VisitUnaryOperator), CS0841 test local ordering -> all fixed; final build 0 warnings 0 errors exit 0.
- `dotnet restore tests/Fixtures/Calls/Calls.csproj` exit 0 before first extract.
- Contract `dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/Calls/Calls.csproj --case synthetic --out artifacts/dev/synthetic` exit 0 output: `case=synthetic classes=3 sites=3 unresolved=1 compileErrors=0` + `unresolved[interface]=1`.
- `dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/Calls/Calls.sln --root Calls --case synthetic-sln --out artifacts/dev/synthetic-sln` exit 0 same counts; calls.jsonl byte-identical to the csproj run (Compare-Object IDENTICAL).
- `dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/Features/Features.csproj --case features --out artifacts/dev/features` exit 0 output classes=11 sites=12 unresolved=2 (`unresolved[externalTarget]=1`, `unresolved[sender]=1`).
- `dotnet test PersistenceGraph.sln` -> Passed! Failed:0 Passed:12 (Core.Tests) + Passed:12 (Extractor.Tests), Total 24, Skipped 0. First Extractor.Tests compile error CS0841 fixed; rerun all green.
- Incomplete-build probe (temp project outside workspace, C:\Users\MOF\AppData\Local\Temp\kilo\broken with undefined_call): extract exit 1, console `compileErrors=1`, manifest Notes="incompleteBuild"; temp dirs not part of the repository.

## Evidence paths and input hashes
artifacts/dev/synthetic/{manifest.json,classes.jsonl,calls.jsonl,unresolved.jsonl}; artifacts/dev/synthetic-sln; artifacts/dev/features. Repo HEAD at run time 0b170c8c976c99c9731849f6c832597a291f19e0 recorded in manifest Commit; Licence "MIT License" read from LICENSE first line; BuildRoot D:\xps\Documents\Thesis\PersistenceGraph; Versions dotnetRuntime 10.0.13 roslyn 5.13.0.0.

## One example I can explain
Class A (partial) merges two declarations: classes.jsonl row ClassId Calls|PersistenceGraph.Fixtures.Calls.A with Declarations tests/Fixtures/Calls/A.Part1.cs 3:1-10:2 and A.Part2.cs 3:1-8:2 found by ProductionClassScanner over INamedTypeSymbol DeclaringSyntaxReferences sorted by file/line. Direct call: calls.jsonl site-0003 Caller B Target A Method Delta Dispatch static CallKind invoke File tests/Fixtures/Calls/B.cs Span 13:9-13:18 Line 13, i.e. `A.Delta();` inside B.Gamma(IFoo foo); found by CallSiteWalker.SiteVisitor.VisitInvocation reading IInvocationOperation.TargetMethod semantic symbol and mapping containing type to the production class map.

## Limitations and decisions requiring review
- Accepted PDF missing; protocol sections not cross-checked this session.
- No commits were made (agent policy: commit only when asked); stage-0 pass "a clean checkout builds" therefore still requires the researcher to commit this working tree before evaluation.
- Exclusions automated for interface, recordStruct, generated ([GeneratedCode]/DebuggerNonUserCode or *.g.cs/*.designer.cs/*.generated.cs/AssemblyInfo.cs), external (no source declarations), startupSeeding (name Startup/Program), testProject (name Tests or Microsoft.NET.Test.Sdk in csproj). Migrations rule implemented by base-type string match only; not exercised by a fixture without EF Core packages. Test-project exclusion not covered by an automated test.
- ISender.Send detection is heuristic: interface method named Send on a type whose name contains Sender -> reason sender; other interface members -> interface.
- Coalesce assignment `x.P ??= v` records propget and propset even though the setter runs conditionally; compound assignments record propget+propset per plan.
- User-defined operator invocations and delegate Invoke targets are not recorded as invoke sites (skipped silently); calls whose TargetMethod symbol is null (semantic errors) are skipped, the build is flagged incompleteBuild instead.
- Program/Startup name exclusion may over-exclude entry-point classes in real cases; review before stage 5.
- operations.jsonl and writers.csv begin at stage 2 and are not implemented; no inferred request-to-handler links were produced (kept outside G0 by absence).
- BuildRoot recorded as absolute Windows path; symbols omit global:: prefix (FullyQualifiedFormat with Omitted global namespace style).

## Next stage and entry conditions
Stage 2 (EF Core operations) after researcher review of stage 0/1 pass criteria. Entry: rerun `dotnet restore PersistenceGraph.sln && dotnet test PersistenceGraph.sln` (24 tests green), re-run the extract contract, then stage-2 checklist Table C6 rules; operations.jsonl/writers.csv exports begin then.

---

# PROGRESS — Stages 1 (corrections), 2 and 3 (2026-12-27 session)

Stage: 1 corrections + 2 (EF Core persistence extraction) + 3 (Python graph construction) implemented in one coding session on branch `arena/abe933a1-persistencegraph` (base commit 13afaa1). No commits/pushes made (agent policy: only when asked).

## Environment of this session (honest blocker)
- Sandbox: Debian 12, Python 3.11.2 only. **No .NET SDK anywhere** (`dotnet` missing; apt lists empty/no cached debs). Outbound network restricted to github.com/codeload/api.github.com, registry.npmjs.org, pypi.org: NuGet, builds.dotnet.microsoft.com, dotnetcli.azureedge.net, MCR, GHCR, apt mirrors and the dotnet-install script all unreachable (TLS failures probed and recorded in session notes). Microsoft ships no SDK binaries on GitHub releases and no repo-committed SDK tarballs were findable via GitHub code search.
- Consequence: **the C# solution could not be built or tested in this session.** All C# was (a) syntax-checked with the tree-sitter C# grammar (all 42 .cs files OK) and (b) statically reviewed end-to-end by the author. Python Stage 3 was fully executed and tested here.
- **Stage 2 gate status: NOT yet closed.** Entry condition for Stage 4: on a machine with .NET 10 SDK run `dotnet restore PersistenceGraph.sln && dotnet build PersistenceGraph.sln && dotnet test PersistenceGraph.sln`, fix any residual compile errors (expect possibly a few Roslyn-API details in the new detector), re-run the synthetic EF Core extraction, and confirm the asserted inventories (68 operations). Stage 3 code is complete and independently tested, but per protocol the gate is recorded as pending until that green run exists.

## Stage 1 corrections applied
- One compact JSON object per physical JSONL line (`WriteIndented=false`); `manifest.json` remains one pretty-printed readable document. Verified by `EfCoreFixtureTests.JsonlFilesParseAndCsvShapes` (JsonDocument per line) — pending SDK run.
- Compile-time targets preserved for virtual methods/property accessors (existing symbol-based resolution kept).
- Multi-project class identity: exact symbol match, then unique name+assembly fallback across compilations (`CallSiteWalker.ResolveClass`); ambiguous = unresolved. Referenced production projects load from source (`LoadMetadataForReferencedProjects=false`) → before/after-build equivalence by construction.
- Missing `--root` project in a solution = clear nonzero error listing available projects. Non-empty output directory refused (evidence protection), also now exercised by tests.
- Walker covers field/auto-property initializers, expression-bodied members/accessors, constructor initializers.
- `collect_code.py`: absolute root path removed from header; skip-patterns now matched against repository-relative paths (the old absolute-path check could skip the whole tree under a home directory); own report, credentials files, generated dirs, binaries and package caches excluded; exercised once here (no `/home/user` strings in output).

## Stage 2 implemented (C#, pending first build)
- `DbContextDiscovery`: DbContext subclasses (incl. abstract bases) + entities via DbSet properties/fields (chain walk), `Set<T>()` in context syntax, fluent `Entity<T>()`; cross-compilation inheritance merge.
- `PersistenceOperationDetector` (rewritten): semantic gates (containing type/assembly + traced mapped source — never name-only, never first-match context); Table C6 read families with query-source tracing (locals, projections, joins, AsNoTracking); Category A (incl. bulk + EntityState); Category B tracked episodes (retrieval + mapped-property modification + same-context-instance later reachable save; aliases/reassignment/detach/Clear modeled; no-tracking → U); Category U reasons; raw SQL → Unsupported; deterministic global `op-NNNN`/`track-NNNN` IDs after sort+dedup; fully-qualified method signatures.
- `ExtractionService` integrates persistence: Rule E/T inventories (`Wi ⊆ Ai` by construction), all 14 exports, extended manifest counts + per-project input SHA-256 hashes + versions.
- Synthetic fixture `tests/Fixtures/EfCore` (Domain: Order/Customer/Product/Invoice/AuditEntry, SalesDbContext 5 entities, BillingDbContext 2, abstract AuditedDbContext 1; App: readers/writers/repository wrapper/negatives/probe) added to the solution. Hand-derived expectations asserted in `EfCoreFixtureTests` (24 tests): 68 operations = 36 reads + 26 WriteA + 1 WriteB + 4 U + 1 Unsupported; accesses E=T=12; writers E=5, T=6; 5 diagnostics.
- Two defects caught by static review and fixed before any build: undefined `FinalKeyFor` call in `Finish()` (replaced with a reference-equality map built before keyed copies), and increment/decrement modifications being dropped by an early return. Also fixed cross-compilation `ResolveClass` (above).

## Stage 3 implemented (Python, executed here)
- `analysis/persistence_graph/`: inputs validation (fail-fast, Wi⊆Ai), sparse layers (`c_ij` distinct sites, Jaccard via inverted index), normalization with unavailable-layer semantics, G0–G4 + Rule E replay, edge contrasts at 1e-13/1e-12/1e-11 with `G2−G1=0.25(Q−P)` identity check, 10 invariants, G0 connectivity (groups A/B/C/D), exports with SHA-256 manifest; `python -m analysis.build_graphs --input … --output …` CLI refusing non-empty outputs.
- Actual execution here: `python3 -m unittest discover -s analysis/tests` → **29 tests OK**. Math acceptance fixture reproduced exactly: S=(0,1,0), P=(⅓,⅓,⅓), Q=(1,0,0), G1=(⅙,⅔,⅙), G2=(⅓,7/12,1/12), Σ|G2−G1|=1/3, identity deviation ≈7e-17, invariants 10/10.

## To close the Stage 2 gate (researcher machine, .NET 10 SDK)
```
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln
dotnet test PersistenceGraph.sln
dotnet run --project src/PersistenceGraph.Cli -- extract --project tests/Fixtures/EfCore/EfCore.App/EfCore.App.csproj --case efcore --out artifacts/dev/efcore
python -m analysis.build_graphs --input artifacts/dev/efcore --output artifacts/dev/graphs --case efcore
```
Expected console: contexts=3 entities=8 operations=68 reads=36 writesA=26 writesB=1 unresolvedOps=4 unsupportedOps=1 writersE=5 writersT=6; diagnostics rawSqlUnsupported=1, noTrackingSource=1, noFeasibleSave=2, untraceableQuerySource=1.

## Next stage and entry conditions
Stage 4 (Leiden clustering over G0–G4) only after the Stage 2 gate above is green and reviewed. No real-codebase (MyMeetings/Todo/Jellyfin) analysis has been started, per protocol.

---

# PROGRESS — Stage 4 Leiden partitioning (2026-12-28 session, sandbox)

Stage: 4 (reproducible Leiden community detection) implemented on branch
`arena/7321391e-persistencegraph` (base `a7d7757` "framework successfully executed
through Stage 3"). Accepted proposal PDF was supplied this session
(`Abdulmatin_Maher_MSCS_Proposal_v3_Final.pdf`, 49 pp.); Sections 4.6–4.10,
Table C1 (G0 λ=0 ρ unused; G1 λ=ρ=0.5/0; G2 0.5/0.5; G3 0.25/0.5; G4 0.75/0.5),
Tables C11a–C11g (140 formal attempts) were cross-checked against the code and
the plan in `PersistenceGraph_Implementation_Plan.md` Stage 4 before coding.
Boundaries honoured: synthetic fixtures only; no MyMeetings/Todo/Jellyfin;
no formal 140 runs; no Stage 5+ metrics; no new dependencies (igraph already pinned).

## Result provenance (read first — three different kinds of result)

1. **Researcher-reported (not reproduced in the sandbox):** local Windows run
   2026-12-28 — C# 60/60 tests, Python 29/29 then, invariants 10/10, synthetic
   EF Core extraction (17 classes, 79 sites, 3 contexts, 8 entities, 68 ops =
   36 reads + 26 A + 1 B + 4 U + 1 Unsupported, writers E=5/T=6) and graph sums
   (all 1.0; G0 16 pairs, others 28). Artifacts were under
   `artifacts/manual/20261228_082541/` (git-ignored, not in this checkout).
2. **Independently reproduced in this sandbox:** all Python results below
   (Stage 3 regression 33 tests, Stage 4 suites, synthetic 70-attempt demo).
   Sandbox Python is CPython 3.11.2 with pinned igraph 0.11.9 (abi3 wheel);
   the protocol environment is CPython 3.12 — manifests record the actual
   version, and the algorithm lives in igraph C 0.10.16 in both cases.
3. **Implemented but NOT verified here (needs researcher machine):** the two
   small C# changes below and their regression test. This sandbox has no .NET
   SDK and Microsoft/NuGet hosts are blocked (probed: dotnet download hosts and
   GitHub release-asset host fail TLS; only github.com/api, PyPI, npm-class
   hosts reachable). No C# was modified on the basis of compilation guesses
   beyond the two minimal, statically-reviewed edits; expected C# total after
   them: **61 tests** (60 reported + 1 new regression test).

## Environment of this session (actual)

- Linux sandbox, git 2.39.5, system Python 3.11.2; `dotnet` absent, attempt to
  fetch CPython 3.12 standalone from GitHub releases blocked at the asset host.
- Isolated venv `/tmp/pgvenv` (outside repo) with `igraph==0.11.9` +
  `texttable==1.7.6` from `analysis/requirements.lock.txt`.
  `check_environment` values: python_igraph=0.11.9, igraph_c_library=0.10.16,
  leiden_available=True. API verified by inspection: `community_leiden`
  parameters (objective_function, weights, resolution, beta, n_iterations,
  initial_membership) match the approved call exactly.
- **igraph degenerate bug probed:** `community_leiden(n_iterations=-1)` never
  terminates on edgeless graphs (verified for n=1 and n=3, with/without an
  explicit weight attribute) and modularity is NaN there. Stage 4 guards only
  vcount==0 (→ []) and ecount==0 (→ singletons, modularity undefined); every
  graph with ≥1 positive edge uses the approved igraph call unchanged.

## Previous-stage correctness review (items 1–9 from the handover brief)

1. *Roslyn CFG supported APIs* — OK as-is: `ControlFlowGraph.Create` over the
   analyzed operation roots (method/constructor/block/initializer) or
   `(SyntaxNode, SemanticModel)`, `GetLocalFunction/AnonymousFunctionControlFlowGraph`,
   `FallThroughSuccessor/ConditionalSuccessor.Destination`. No change (compiles
   per researcher-reported local run; not recompilable here).
2. *Missing CFG ⇒ confirmed write?* — Already safe: `CanReach` returns false
   without a graph; `EmitTrackedEpisode` requires `feasible` (graph present AND
   reachable) for WriteB, else Category U `controlFlowUnavailable`. No change.
3. *Uncertain tracked modifications* — Already safe: NoTracking/Untraceable and
   insufficient-evidence episodes emit only Category U + diagnostics. No change.
   Minor diagnostic fix applied: leftover-episode reason now accumulates
   `_blockMappingFailed` across all reachability probes (was last-probe-only);
   reason string only, never confirmation.
4. *Ignored/NotMapped properties* — **Confirmed defect, fixed.** Discovery applied
   fluent `Ignore`/`[NotMapped]`, but `PersistenceOperationDetector` recomputed
   mapped properties from the CLR type alone, re-admitting fluent-ignored
   properties as tracked modifications. Fix: tracked records now take the
   discovered entity's `MappedProperties` for the retrieval context
   (`MappedPropertiesKnown` flag preserves the legacy permissive fallback only
   for untraceable sources). Regression fixture: `Customer.ScratchNote`
   (fluent-ignored in Sales) + `Customer.TransientLabel` (`[NotMapped]`)
   assigned inside the existing tracked episode; counts unchanged (68 ops),
   episode evidence must stay `ModifiedProperties=["Name"]`, 2 locations.
   New test `IgnoredAndNotMappedPropertiesExcludedFromTrackedEpisode`.
   **Requires local C# verification.**
5. *Incomplete extraction rejected by graph construction* — **Confirmed gap, fixed:**
   Stage 3 `load_inputs` never read `manifest.json`. Now required and validated:
   corrupt/missing manifest, `compileErrors` missing/non-integer/>0/negative,
   `Notes` containing `incompleteBuild`, or `productionClasses` ≠ classes.jsonl
   all reject with GraphInputError. +4 regression tests (Stage 3 suite 29→33).
6. *Manifests with compilation errors rejected* — same fix as (5).
7. *Malformed/inconsistent identities* — Stage 3 already validates classes/calls/
   accesses/writers and Wi⊆Ai; Stage 4 loader adds graph-level identity, duplicate/
   self-loop/unknown-edge, summary-count, and SHA-256 inventory validation.
8. *Overwrite protection* — Already present (C# extractor, Stage 3 pipeline);
   Stage 4 CLI/pipeline refuse non-empty outputs identically. No change.
9. *Determinism* — Already sound (ordinal order, sorted IDs, repr floats);
   Stage 4 canonical ids + sorted construction preserve it end-to-end.

Also reviewed (no change): `FindBlockDirect.ContainsDescendant` is effectively a
span-containment ancestor test — acceptable; block-mapping failure downgrades to
unresolved rather than confirming.

## Stage 4 implemented (new files)

- `analysis/persistence_graph/graph_loader.py` — strict Stage 3 directory loader:
  7 canonical configurations (G0 shared, T-G1..T-G4, E-G1, E-G2), ordinal class
  order with isolated classes kept, canonical sorted endpoints, positive finite
  weights, duplicate/self-loop/unknown rejection, graph-manifest SHA-256
  verification, summary availability/count/sum cross-checks; unavailable stays
  unavailable; empty node set rejected; alias-tolerant config resolution.
- `analysis/persistence_graph/leiden.py` — approved call verbatim + documented
  edgeless/empty guard; lazy igraph import with actionable error; seed validation;
  modularity helper (None where undefined).
- `analysis/persistence_graph/membership.py` — canonical communities (id = lowest
  member class id), full shape statistics (min/median/max, singletons, largest
  share, collapsed flag), O(N) co-membership equivalence/difference counting.
- `analysis/persistence_graph/partition_exports.py` + `partition_pipeline.py` —
  pipeline mirroring Stage 3 evidence rules; run ids `dev-<case>-<cfg>-s<seed>-a<attempt>`
  (kept distinct from formal C11 ids); seed-spec parsing (`1-10`, `3`, `1,4,7`,
  `1-3,7`; duplicates/descending/negative rejected); in-process replay per run;
  identical-graph matched-seed checks; completeness/isolated-singleton checks;
  exports + manifest (hashes deterministic outputs only; ledger/diagnostics carry
  durations and are deliberately unhashed).
- `analysis/partition_graphs.py` — CLI mirroring `build_graphs.py`
  (`--input/--output/--case/--seeds/--graphs/--attempt`, exit 0/1/2 semantics).
- Tests: `analysis/tests/graph_fixture.py` (hand-built Stage 3 dirs),
  `test_membership.py` (20), `test_leiden.py` (31, incl. loader validation),
  `test_partition_pipeline.py` (14, incl. Stage 3 integration, fresh-process
  subprocess reproducibility, conditional dotnet end-to-end).
- Package version 0.1.0 → 0.2.0 (`__init__.py` docstring updated).

Modified existing files: `analysis/persistence_graph/inputs.py` (manifest
validation), `analysis/tests/test_graph_construction.py` (fixture writes
manifest.json + 4 tests), `src/PersistenceGraph.Extractor/PersistenceOperationDetector.cs`
(fluent-Ignore fix + diagnostic flag), EF Core fixture
(`Entities.cs`, `SalesDbContext.cs`, `OrderWriter.cs`) +
`EfCoreFixtureTests.cs` (1 test), docs (README, architecture, graph-construction,
known-limitations, testing, data-dictionary) and new docs
(`leiden-clustering.md`, `reproducibility.md`, `windows-powershell-guide.md`),
`scripts/run-synthetic.ps1`.

## Actual execution here (sandbox, CPython 3.11.2 + igraph 0.11.9)

- `python -m unittest discover -s analysis/tests` → **Ran 98 tests, OK
  (skipped=1)** — 97 passed, 1 skipped (dotnet end-to-end, no SDK here).
  Suites: test_graph_construction 33, test_membership 20, test_leiden 31,
  test_partition_pipeline 14. Without igraph (system python): Ran 98,
  OK (skipped=28) — graceful degradation; CLI exits 2 with install guidance.
- Synthetic demo (hand-built extraction fixture, 7 classes A1–A3/B1–B3/Iso,
  tracked-only writes A3/Invoice + B3/Audit; NOT the C# fixture):
  `build_graphs` → all sums 1.0, G0 7 pairs, G1–G4/E-replays 10 pairs,
  invariants 10/10. `partition_graphs --seeds 1-10` →
  **total=70 success=70 failure=0 unavailable=0**, reproducibility passed.
  G0: 3 communities (3;3;1 — Iso singleton) at every seed. Every persistence
  configuration: 2 communities (4;3 — Iso joins the A readers of shared Order)
  at every seed. Modularity range 0.3671875…0.46203041672086365. Identical-graph
  checks: T-G1≡E-G1 (identical graphs, P_E=P_T) equivalent at all 10 seeds;
  T-G2/E-G2 (different weights) coincidentally equivalent memberships at all
  seeds — both reported, neither tuned for.
- Fresh-process replay (second `partition_graphs` process):
  memberships/communities/partition-summary/reproducibility-checks/
  partition-manifest **byte-identical** (SHA-256 compared in-session);
  ledger/diagnostics differ only in durations by design.
- Artifacts of the demo are under `artifacts/dev/stage4/` (git-ignored) and
  were generated with the venv python; regenerate identically with the guide
  commands on the researcher machine (Python 3.12 manifest will differ in
  `pythonVersion` only, by design).

## To close the Stage 4 gate (researcher machine, Windows + .NET 10 + Python 3.12)

```
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v
powershell -ExecutionPolicy Bypass -File scripts\run-synthetic.ps1
```
Gate conditions: C# green at 61 tests (incl. the new fluent-Ignore regression);
Python green with **0 skips** (dotnet end-to-end runs); synthetic extraction
still 68 operations / writers 5/6 (fixture property additions must not change
inventories); script's fresh-process hash comparison passes. Record actual
outputs here before Stage 5. Full step-by-step: `docs/windows-powershell-guide.md`.

## Remaining limitations / Stage 5 entry conditions

- C# fix unverified until the local green run above (sandbox cannot compile).
- Formal CPython 3.12 partitioning not yet executed (sandbox 3.11.2; igraph C
  library identical, but the protocol record must come from 3.12).
- Stage 5 (MyMeetings pilot + freeze) only after the gate above is green and
  reviewed. Entry conditions unchanged from the plan: pinned commits, pilot
  verification (MeetingMemberCommentLikeRepository AddAsync/Remove writer),
  timing budget, protocol freeze/tag. No Todo/Jellyfin analysis before their
  stages; no formal 140 attempts before Stage 8. Stage 7 metrics (writer
  separation, crossing calls, shuffles) are intentionally not implemented yet.

---

# PROGRESS — Stage 5C (2026-12-28 session, sandbox)

Stage: 5C (pilot corrections, evidence verification, protocol readiness) on branch
`arena/2d9452c4-persistencegraph` (base `65ec53c` "Merge pull request #4"). Previous Stage 5/5B
work merged via PRs #3 and #4. Boundaries honoured: no Stage 6, no Todo/Jellyfin analysis, no
formal experiments, no fabricated evidence, no human manual review, no formula changes, no
protocol approval/freeze, no direct merge to main.

## Environment of this session (actual)
- Linux sandbox, no .NET SDK, no `dotnet`. Outbound hosts restricted to GitHub/PyPI/npm-class.
- Verification used an isolated venv with **CPython 3.11.2** and pinned **igraph 0.11.9**
  (same C library 0.10.16 as the protocol environment; the protocol record must still come from
  CPython 3.12 on the researcher machine).
- C# solution could **not** be built/tested here; C# commands are provided for the researcher
  machine and no C# was modified in this session.

## 1. CSV schema compatibility fix (critical)
- **Root cause**: `analysis/persistence_graph/pilot_diagnostics.py::_read_csv_pairs` read the
  access/writer CSVs **positionally** as two-column `(class_id, entity_id)` files. The actual
  C# exporter (`ExtractionService.cs`) writes different schemas:
  - `accesses-{E,T}.csv`: `Rule,ClassId,ContextId,EntityId` (4 columns)
  - `writers-{E,T}.csv`: `Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds` (5 columns)
  The old reader therefore misread the Rule/ClassId/ContextId columns as class/entity pairs and
  silently produced a wrong (often empty) inventory.
- **Correction**: added a single authoritative header-based reader `read_csv_rows` in
  `analysis/persistence_graph/inputs.py` (BOM-safe via `utf-8-sig`, `newline=""` for CRLF/quoted
  values, case/space-insensitive header resolution, duplicate-header rejection, required-column
  validation, malformed/extra-field row rejection). Refactored `inputs._read_csv` to delegate to
  it. `pilot_diagnostics.py` now reads access/writer CSVs by verified header name into
  `AccessRelationship`/`WriterRelationship` records, validating rule consistency, empty
  identifiers, entity-to-context prefix consistency, unknown contexts/entities, invalid operation
  references, duplicate relationships, and cross-file entity-to-context conflicts. The export
  schema itself was **not** changed.

## 2. Writer-inventory verification (zero shared-write layer)
- `pilot_diagnostics.reconstruct_writer_inventory` independently rebuilds writer relationships
  from `operations.jsonl` (supported Category A writes; Rule T adds supported Category B).
- `verify_writer_inventory` cross-checks the CSV inventories against the reconstruction and
  reports the 10 required metrics (distinct entities, writer classes, relationships, explicit/
  tracked write sites, per-entity writer counts, shared-write class pairs, Rule E vs T equality)
  and the raw Q layer total weight. When no entity has two distinct writer classes the raw Q
  layer has zero total weight; G2/G3/G4/E-G2 remain **unavailable** (no redistribution, no
  zero-valued normalized substitutes). An empty Q layer is explicitly documented as an
  extraction observation, **not** proof of architectural data independence.

## 3. Tracked-write (Category B) limitations
- Documented in `docs/tracked-write-limitations.md` (single-method CFG scope, mapped-property
  gate, same-context-instance save, interprocedural/domain-model/unit-of-work/non-EF gaps, and
  source locations for technical understanding). No interprocedural analysis added; no tracked
  relationships fabricated.

## 4. Synthetic discrepancy audit
- `docs/synthetic-extraction-audit.md`: the 79→82 site discrepancy is explained at the
  code-review level by property-access sites (`propset` for `customer.ScratchNote` /
  `customer.TransientLabel`) and the `Ignore(c => c.ScratchNote)` metadata-only expression
  (1 unresolved `externalTarget` invoke + 1 resolved `propget`), consistent with the +3 sites,
  +1 edge, +1 unresolved. Recommendation: **preserve the current definition** (metadata-only
  expressions stay in G0); excluding them is a methodological change requiring researcher
  approval. `scripts/compare-synthetic-runs.ps1` now compares on stable evidence
  (`File|Span|Caller|Target|Method|CallKind|Dispatch` + manifest Commit), not site ids.

## 5. Manual review, workload, protocol
- `docs/how-to-complete-pilot-review.md` added (synthetic worked examples only; no forms filled).
- `test_pilot_review.py` extended (group precedence, 4-per-group cap, max 12, no duplicates).
- `test_workload.py` extended (boundary cases: `k != 4`, cap exactly 1 / below 1, incomplete
  reviews, negative budget/cells/durations, non-finite, pauses excluded from median).
- Protocol fingerprint verified unchanged: `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`
  (`python -m analysis.verify_protocol` -> `valid: true`). No protocol value changed.
- `docs/protocol-readiness.md` and the generated `protocol-readiness-checklist.md` added.
- `docs/dependency-security-record.md` added (NU1902 / IdentityServer4 4.1.2 preserved; the
  `-DisableNuGetAudit` restore exception is opt-in, scoped, and never global).

## Actual execution here (sandbox, CPython 3.11.2 + igraph 0.11.9)
- `python -m unittest discover -s analysis/tests` -> **Ran 158 tests, OK (skipped=1)**.
  Suites: test_graph_construction 33, test_leiden 31, test_membership 20,
  test_partition_pipeline 14, test_pilot_diagnostics 31, test_pilot_review 7,
  test_workload 18, test_protocol 4. (Previously 121; +37 new Stage 5C tests.)
- End-to-end diagnostics CLI run on a synthetic extraction using the actual exporter schema:
  `python -m analysis.analyze_pilot_results --extraction ... --output ... --run-id 20261228_100816`
  -> produced all 8 reports; writer-inventory reconstruction matched the CSVs exactly;
  raw Q layer empty; protocol fingerprint reproduced. Artifacts under `artifacts/stage5c-e2e/`
  (git-ignored).
- `python -m analysis.verify_protocol` -> `valid: true`, fingerprint as above.

## Not executed here (requires researcher machine, .NET 10 + CPython 3.12)
```powershell
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v
powershell -ExecutionPolicy Bypass -File scripts\run-synthetic.ps1
powershell -ExecutionPolicy Bypass -File scripts\analyze-pilot-results.ps1 -RunId "20261228_100816"
```
Baseline to preserve: 61 C# tests, 121 Python tests (now 158 after Stage 5C). Never claim
unexecuted tests passed.

## Next stage and entry conditions
Stage 6 (independent evaluation data and manual validation) begins **only** after researcher
review of Stage 5C and explicit protocol freeze approval. Remaining blockers: researcher
decision on metadata-only expressions in G0; local Windows pilot execution + regenerated
diagnostics; completion of the 12-file manual review with timings; Jellyfin nonempty cell
count `k`; explicit protocol approval.

## Stage 5C follow-up: pilot inventory generation (2026-12-28, later session)

Root cause: `analysis/prepare_pilot_review.py` requires `inventory/pilot-inventory.json`
but no component produced it (`scripts/run-pilot.ps1` ended at reproducibility replay;
full-repo search found no equivalent generator). Implemented, preserving the approved
methodology and reusing the existing Table C9 machinery:

- `analysis/persistence_graph/pilot_inventory.py` (new): deterministic inventory generator.
  Frame = every `.cs` file under the source root (minus `.git/`, `obj/`, `bin/`); file-level
  exclusions mirror `ProductionClassScanner.cs` + `protocol/source-exclusions.json`
  (testProject nearest-project rule, generated filename pattern, Migrations path,
  Startup.cs/Program.cs startupSeeding, noProductionClass via Roslyn `classes.jsonl`);
  classification strips comments/string literals before whole-word context-name matching
  (`contexts.jsonl` names; qualified/global::/using-alias forms; bare EF usings and
  non-context interface receivers do not count) and marks repository/service classes via
  Roslyn symbols, declarations, base lists, or file-name stem; group assignment + selection
  reuse `pilot_review.classify_and_select` unchanged (strict 1 > 2 > 3 precedence, first 4
  per group in ordinal path order, max 12, no duplicates, no backfill, no randomness,
  no use of `operations.jsonl`/`writers-*.csv`/predictions). Outputs genuine-boolean
  `inventory/pilot-inventory.json` (strictly validated schema: missing/unknown fields,
  non-boolean flags, unsafe/duplicate paths rejected) plus `pilot-inventory-manifest.json`
  (repo id, verified commit, extraction manifest ref + SHA-256, generator version, rules,
  eligible total, exclusion counts, group counts, inventory SHA-256, UTC timestamp isolated
  from deterministic content via `manifest_deterministic_sha256`). Validates pinned commit +
  clean working tree via git; refuses compile-error/incompleteBuild/commit-mismatch
  extractions; refuses declared files that are excluded (`startupSeeding` scanner gap) or
  missing from the checkout; never overwrites non-empty outputs.
- `analysis/build_pilot_inventory.py` (new): CLI (`python -m analysis.build_pilot_inventory`).
- `scripts/build-pilot-inventory.ps1` (new): Windows wrapper, independent of
  extraction/graph/partitioning reruns; `scripts/run-pilot.ps1` now builds the inventory as
  its last step (root-cause fix); `scripts/prepare-pilot-review.ps1` now validates inputs and
  never overwrites existing outputs.
- `analysis/prepare_pilot_review.py`: inventory loading hardened through the strict
  `load_inventory_records` validator; actionable error message when the inventory is missing.
- Protocol correction (0.5.1-draft): `protocol/extraction-signatures.json` no longer lists
  `Attach`/`AttachRange` as explicit writes; `attach_note` added (Proposal Table C6:
  "Attach or AttachRange alone supplies no write"). Extractor semantics unchanged (extractor
  already treats Attach as non-write). Generated annotation guide
  (`pilot_review._annotation_guide_markdown`) and `docs/how-to-complete-pilot-review.md`
  corrected. New DRAFT fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
  (was `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`);
  entry added to `protocol/protocol-change-log.md` — researcher review required.
- Tests: `analysis/tests/test_pilot_inventory.py` (65 new) + Attach-correction test in
  `test_pilot_review.py`. Sandbox run: **Ran 224 tests, OK (skipped=1)** — the skipped test
  is the dotnet end-to-end (no .NET SDK here). Counts previously researcher-reported
  (61 C# / 121 Python) remain unverified here.
- Docs: `docs/pilot-inventory.md` (new spec), `docs/pilot-execution-guide.md`,
  `docs/manual-review-guide.md`, `docs/testing.md`, protocol freeze/readiness fingerprint
  updates. Real MyMeetings/Windows inventory generation and review-package generation remain
  **pending** (researcher machine); the researcher-reported baseline (Run ID
  `20261228_100816`, 877 classes, 2654 call sites, 4 contexts, 36 operations, Rule E/T
  16/16, invariants 10/10, Leiden 70/30/40/0) is still not independently verified here.

---

# PROGRESS — Stage 5C follow-up: startup-seeding exclusion enforced in the extractor (2026-12-28)

Researcher decision (approved, Option A; the alternative of weakening the inventory guard was
explicitly **not** approved): enforce the approved `protocol/source-exclusions.json` exclusion
"Startup seeding classes" in the C# extractor. The inventory generator's refusal when
`classes.jsonl` declares a class in an excluded file is kept unchanged as protection against
stale (pre-fix) or foreign extraction artifacts.

## Root cause (researcher-verified on Windows, 2026-12-28)

`ProductionClassScanner.IsExcluded` declared `ReasonStartupSeeding = "startupSeeding"` but never
applied it, while the extraction manifest `Exclusions` list advertised it. Real extractions
therefore declared the API `Program.cs` entry-point class in `classes.jsonl`, and
`build-pilot-inventory.ps1` correctly refused (file-level `startupSeeding` rule vs declared
production class) — the fail-safe worked as designed; the extractor was the gap.

## Fix (this session)

- `src/PersistenceGraph.Extractor/ProductionClassScanner.cs`: added compiled case-insensitive
  `StartupSeedingFile` regex `^(Program|Startup)\.cs$` (same filename set as the Python
  inventory rule, `_STARTUP_FILENAMES`); in `IsExcluded`, after the `migrations` check (precedence
  `testProject`, `generated`, `external`, `migrations`, then `startupSeeding` — mirroring the
  Python order for the shared reasons), a class is excluded with reason `startupSeeding` when
  **any** of its `DeclarationsOf(type, rootPath)` file names matches. The manifest `Exclusions`
  list already contained `startupSeeding` and required no change; it is now truthful. No other
  extractor semantics changed (no G0–G4, normalization, Q-weight, partitioning or sampling change;
  no `protocol/*.json` change).
- New fixture `tests/Fixtures/StartupSeeding/` (`Program.cs`: `EntryPointFromProgram` + partial
  `Spanning(pt.1)`; `Startup.cs`: `EntryPointFromStartup`; `Spanning.Other.cs`: `Spanning(pt.2)`;
  `NamedProgramAndStartup.cs`: classes named `Program`/`Startup`; `Helper.cs`: `Helper`) and new
  suite `StartupSeedingFixtureTests` (2 tests): direct `IsExcluded` reason assertions and
  end-to-end hand-derived counts (**3 production classes** `{Helper, Program, Startup}`, **2 call
  sites** `Program.Seed→Helper.Ping`, `Startup.Boot→Helper.Ping`, **0 unresolved**, 0 compile
  errors; every excluded body also calls `Helper.Ping()`, so a regression changes all counts).
- `FeaturesFixtureTests.ExclusionsLeaveProductionClassesOnly`: strengthened to assert the classes
  named `Program`/`Startup` declared in `Exclusions.cs` remain production classes (name alone
  never excludes).

## Hand-derived impact on pre-existing fixtures (no expectation changes needed)

All expected values below derived from fixture sources before running anything:

- `Calls` (A.Part1/A.Part2/B/C): no `Program.cs`/`Startup.cs` file → unchanged
  (3 classes / 3 sites / 1 unresolved).
- `Features`: `Program`/`Startup` are declared in `Exclusions.cs` → still included (13 production
  classes by hand count); their empty bodies contribute no sites either way; existing assertions
  unaffected.
- `EfCore`: there is **no** `Program.cs` in `EfCore.App` (sibling files only: InvoiceClerk,
  OperationFamilyProbe, OrderReader, OrderRepositoryAndService, OrderWriter, ProductAndAudit) and
  no class is declared in an entry-point file → 68 operations (36 reads + 26 A + 1 B + 4 U +
  1 Unsupported), accesses 12/12, writers 5/6 all unchanged.

## Actual execution in this sandbox (Linux, no .NET SDK)

- `dotnet`: **not available** (`command not found`) — C# build/test **pending** the researcher
  Windows run. Hand-counted C# total after this change: **63** (Core 19 + Calls 4 + Features 8 +
  EfCore 30 + StartupSeeding 2; previously researcher-verified 61). No C# result is claimed here.
- Python (isolated venv, CPython 3.11.2 + igraph 0.11.9):
  `python -m unittest discover -s analysis/tests` → **Ran 224 tests, OK (skipped=1)** — 223
  passed, 0 failed, 1 skipped (dotnet end-to-end; no SDK in sandbox).
  `python -m unittest analysis.tests.test_pilot_inventory` → Ran 65 tests, OK.
- `python -m analysis.verify_protocol` → `valid: true`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` (0.5.1-draft) — **unchanged**;
  no `protocol/*.json` file was modified.

## Python-side changes (wording only; guard behaviour unchanged)

- `analysis/persistence_graph/pilot_inventory.py` module docstring and
  `analysis/tests/test_pilot_inventory.py` (`test_production_class_in_excluded_file_rejected`):
  replaced "scanner does not enforce startupSeeding" wording with the resolved rule; the test now
  documents the guard as stale/foreign-artifact protection and still asserts refusal.

## Docs updated

- `docs/pilot-inventory.md`: "Known scanner gap" section replaced by "Startup-seeding exclusion
  (resolved 2026-12-28)"; example commands now use a fresh `<new-run-id>` placeholder and warn
  never to reuse `20261228_100816`.
- `docs/ef-core-extraction.md`: new "Production-class exclusions" section (full precedence order
  and the startupSeeding any-declaration rule).
- `docs/extraction-rules.md`: startupSeeding row added; "no name-only exclusion" clarified.
- `docs/testing.md`: StartupSeeding suite row added, EfCore suite count corrected 25 → 30
  (hand-counted `[Fact]`s), pilot-inventory row reworded, environment note updated.
- `AGENTS.md`: no change — it does not mention the scanner gap.

## Consequences / remaining researcher steps (Windows)

The next extraction excludes entry-point classes (at least the API `Program.cs` class), so
production-class, call-site and downstream Stage 3/4 counts **will differ** from the historical
`20261228_100816` run (877 classes, 2654 call sites, …). Those historical numbers are pre-fix
evidence, preserved and never overwritten — not targets. The researcher must re-run the pilot
into a **fresh** run-id directory:

```powershell
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v
python -m analysis.verify_protocol
powershell -ExecutionPolicy Bypass -File scripts\run-pilot.ps1 -WorkspaceRoot "D:\Research\Pilot"
powershell -ExecutionPolicy Bypass -File scripts\prepare-pilot-review.ps1 `
    -InventoryJson ".\artifacts\pilot\MyMeetings\<new-run-id>\inventory\pilot-inventory.json" `
    -OutputDir ".\artifacts\pilot\MyMeetings\<new-run-id>\manual-review"
powershell -ExecutionPolicy Bypass -File scripts\verify-pilot.ps1 -RunDir ".\artifacts\pilot\MyMeetings\<new-run-id>"
```

Stage 6 is not started by this change.

## Researcher Windows verification of the merged fix + first fresh pilot attempt (2026-12-28, after PR #8 merge `b84a696`)

Researcher terminal output (Windows, .NET 10.0.13 runtime, after PR #8 merged):

- `dotnet restore PersistenceGraph.sln` → complete; `dotnet build PersistenceGraph.sln -c Release`
  → **Build succeeded** (all projects incl. StartupSeeding fixture dependencies).
- `dotnet test PersistenceGraph.sln -c Release` → **total: 63, failed: 0, succeeded: 63,
  skipped: 0** (44.7s). The startup-seeding exclusion is now researcher-verified on Windows,
  including the 2 new `StartupSeedingFixtureTests` otherwise hand-derived in the sandbox.
- `analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v` →
  **Ran 224 tests in 13.598s, OK** (no skips reported — the dotnet end-to-end test ran and passed).
- `python -m analysis.verify_protocol` → `valid: true`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` — unchanged.
- Fresh pilot attempt (`scripts\run-pilot.ps1 -WorkspaceRoot "D:\Research\Pilot"`, RunId
  `20261228_122246`): pinned checkout verified at `91c8ef24…`, then the MyMeetings
  `dotnet restore` **failed (exit 1)** with `NU1902: Warning As Error` for **IdentityServer4
  4.1.2** advisories `GHSA-55p7-v223-x366` and `GHSA-ff4q-64jc-gx98`
  (`CompanyName.MyMeetings.Modules.UserAccess.Infrastructure.csproj` via the API project).
  No extraction occurred; the failed run directory `20261228_122246` is preserved as a failed
  attempt and must not be reused. Root cause is the external pinned source's warnings-as-errors
  audit posture, not the extractor (the fix's own solution restored/built/tested green above).
- Fix applied in this follow-up (repo scripts only, pinned sources untouched):
  `scripts/run-pilot.ps1` now accepts `-DisableNuGetAudit` and forwards it to the existing
  scoped exception in `scripts/build-pilot.ps1` (`-p:NuGetAudit=false`, static-analysis restore
  only, recorded `nuget_audit_disabled=true` in `build-summary.json`; see
  `docs/dependency-security-record.md`). Default behaviour (auditing enabled) is unchanged.
  Next attempt must use a **fresh** run-id:
  `powershell -ExecutionPolicy Bypass -File scripts\run-pilot.ps1 -WorkspaceRoot "D:\Research\Pilot" -DisableNuGetAudit`
- The `<new-run-id>` placeholder errors in the researcher terminal (`Test-Path: Illegal
  characters in path`) are expected when the placeholder is pasted literally; substitute the
  actual fresh run-id from the successful pilot output in the `prepare-pilot-review.ps1` /
  `verify-pilot.ps1` commands.

Stage 6 remains not started.

## Run registry (pilot artifact directories, researcher checkout)

All run directories live under `artifacts/pilot/MyMeetings/` in the researcher
checkout (git-ignored; not present in the sandbox). **Nothing is deleted.**
Status below is from the researcher-verified terminal record; the sandbox
could not inspect these artifact manifests directly.

| Run id | Status |
|---|---|
| `20261228_100549` | Earliest pre-fix pilot run of the day; superseded by the `100816` baseline. Preserved; not the pilot of record. |
| `20261228_100816` | **Pre-fix baseline** (877 classes, 2654 call sites). Inventory generation correctly refused (`startupSeeding` gap) — the failure PR #8 fixed. Preserved; never overwrite or reuse for inventory. |
| `20261228_122246` | **Failed attempt** — MyMeetings restore blocked by `NU1902` (IdentityServer4 4.1.2); no extraction occurred. Preserved as failed-attempt evidence. |
| `20261228_122615` | **Pilot of record (post-fix).** Full pipeline completed and verified 2026-12-28 (numbers in the closure record below). |
| `20261228_122712` | **Confirmed independent full-pipeline rerun** of the pilot of record (`20261228_122615`) on the researcher machine. All research artifacts byte-identical across the two runs (SHA-256, 11/11 — extraction incl. manifest, partitions memberships, inventory hashes); researcher-verified 2026-12-28. |

## Stage 5C closure record (final verified results, 2026-12-28)

Researcher-verified on Windows (exact terminal numbers; not invented):

- `dotnet test PersistenceGraph.sln -c Release` → **63/63 passed** (0 failed, 0 skipped).
- Python `unittest discover -s analysis/tests` → **224/224 OK** (0 skipped).
- `python -m analysis.verify_protocol` → valid; fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` **unchanged**
  (no `protocol/*.json` modified in PR #8, PR #9, or this closure change).
- Fresh post-fix pilot run **`20261228_122615`** (pinned commit `91c8ef24…`):
  **875 classes, 2632 call sites, 0 compile errors, 4 contexts, 20 entities,
  36 operations (19 reads / 17 writesA / 0 writesB), writers E/T 16/16,
  invariants 10/10, G2–G4 unavailable (zero-total Q layer), Leiden 70 runs =
  30 success / 40 unavailable / 0 failure, fresh-process replay passed.**
- Pilot inventory for that run: **826 eligible files**, groups available
  **32/1/793**, selected **4/1/4** (9 files; Group 2 shortfall reported, no
  backfill). The inventory **guard refusal was verified against the pre-fix
  run `20261228_100816`** before the fix (the original fail-safe behaviour),
  and the post-fix run generates the inventory successfully.
- `prepare-pilot-review.ps1` built the manual-review package (forms strictly
  blank, `PENDING_MANUAL_REVIEW`) and `verify-pilot.ps1` reported
  **"Pilot verification passed."**

Remaining before Stage 6 (all researcher/human decisions, nothing automated):

- Human manual review of the **9 selected files** with recorded timings.
- Protocol freeze decisions: **0.5.1-draft approval**, the **G0 metadata-only**
  question, and the **Group 2 note** (exactly one G2-eligible production file;
  see `docs/protocol-readiness.md`).

Sandbox note for this closure change: C# could not be re-run here (no .NET
SDK); the 63/63 figure is the researcher's Windows result recorded above.
Python tests and protocol verification were re-run in the sandbox for this
change (docs/config only — no extractor or Python semantics changed).

---

# PROGRESS — Stage 5-final (remaining engineering completion, 2026-12-28 session, sandbox)

Stage: Stage 5-final (remaining automatable Stage 5 requirements) on branch
`arena/32defaab-persistencegraph` (base `65fc296` "Merge pull request #11"). Previous
Stage 5/5B/5C/5D work merged via PRs #3–#11. Boundaries honoured: no Stage 6, no
Todo/Jellyfin analysis, no formal experiments, no fabricated evidence or human labels,
no changes to approved formulas/normalization/partitioning/sampling, no protocol
approval or freeze, no C# modification.

## Environment of this session (actual)
- Linux sandbox, no .NET SDK, no `dotnet`. Outbound hosts restricted to GitHub/PyPI/npm-class.
- Verification used an isolated venv with **CPython 3.11.2** and pinned **igraph 0.11.9**
  (same C library 0.10.16 as the protocol environment; the protocol record must still come
  from CPython 3.12 on the researcher machine).
- C# solution could **not** be built/tested here; no C# was modified. C# commands are
  provided for the researcher machine.

## Gap assessment (Phase A) and corrections implemented
1. **Manual review form validator** (`analysis/persistence_graph/pilot_review_validation.py`):
   validates `pilot-review-form.csv` against `pilot-selected-files.csv` — every selected file
   represented, multiple rows per file allowed, unknown IDs / inconsistent path+group /
   duplicate operation annotations / contradictory positive+negative decisions rejected,
   explicit negative decision required for negative files, category-appropriate evidence
   required, valid `Unsupported`/`Unresolved` labels preserved.
2. **Timing form validator** — exactly one row per selected file, duplicate rejection,
   timestamp validation, negative-duration rejection, active-duration consistency with
   permitted rounding (1 min), pause validation, `identified_operations` and
   `negative_file_indicator` cross-checks, zero-duration handling.
3. **Validation modes** — `StructureOnly` (package integrity, blank fields allowed) and
   `Completed` (genuine annotations/evidence/timings; incomplete forms never valid).
4. **Review timer** (`analysis/persistence_graph/pilot_timer.py` +
   `analysis/pilot_review_timer.py` + `scripts/Start-PilotReviewTimer.ps1`): start/pause/
   resume/finish/status/reset, state persisted across invocations, double-start / finish-
   before-start / invalid-resume prevention, exact pause subtraction (no double subtraction),
   finished-timing overwrite protection, in-place timing-row update preserving unrelated rows
   and encoding, timestamped backups.
5. **Guided one-command workflow** (`scripts/Complete-Stage5.ps1`): modes `Preflight`,
   `Review`, `Validate`, `Workload`, `Readiness`, `Guided`. Guided mode verifies tools/run/
   source-commit/artifacts/package, backs up human data, processes one file at a time, asks
   for readiness before starting the timer, opens the file in VS Code (safe fallback),
   supports pause/resume, lets the researcher enter their own observations, finishes the
   timer, writes the timing row, verifies the record, then runs completed validation,
   workload and readiness. It never reads/classifies the source for the researcher and never
   uses extractor predictions as labels.
6. **`scripts/Validate-PilotReviewCsvs.ps1`** wrapper; `scripts/verify-manual-review.ps1`
   corrected to delegate to the real validator (it previously only ran the workload calc).
7. **Reconciliation** (`analysis/persistence_graph/reconciliation.py` +
   `analysis/reconcile_pilot_review.py` + `scripts/reconcile-pilot-review.ps1`): archive-first
   with SHA-256 fingerprints, comparison of completed human annotations vs automated
   extraction by file + category + line proximity. Derived metrics gated behind explicit
   researcher approval of the matching rules; raw matched/unmatched counts always reported;
   undefined metrics never substituted; original annotations never modified.
8. **Stage 5 readiness checker** (`analysis/persistence_graph/stage5_readiness.py` +
   `analysis/check_stage5_readiness.py`): 22 checks categorised PASS/FAIL/
   PENDING_RESEARCHER/PENDING_LOCAL_EXECUTION/NOT_APPLICABLE; emits `stage5-readiness.json`
   and `.md`. Missing local artifacts are reported pending, never as success; Stage 5 is
   never reported complete while research evidence/approvals are missing.
9. **Disclosure template** (`docs/stage5-review-disclosure-template.md`): reproducible
   AI-assistance / repeat-review disclosure with an independent-reviewer blank-form option;
   no invented dates/signatures/approvals.

## Documentation
- New: `docs/stage5-final-report.md`, `docs/stage5-researcher-decisions.md` (D1–D7),
  `docs/stage5-local-completion-guide.md`, `docs/stage5-review-disclosure-template.md`.
- Updated: `README.md`, `AGENTS.md`, `docs/manual-validation.md`,
  `docs/how-to-complete-pilot-review.md`, `docs/testing.md`,
  `protocol/protocol-freeze-checklist.md`, `PROGRESS.md`.

## Tests (sandbox, CPython 3.11.2 + igraph 0.11.9)
- `python -m unittest discover -s analysis/tests` → **Ran 269 tests, OK (skipped=1)** —
  267 executed, 1 skipped (dotnet end-to-end; no SDK in sandbox). New suites:
  `test_pilot_review_validation` (19), `test_pilot_timer` (14), `test_reconciliation` (7),
  `test_stage5_readiness` (4), plus a historical-distribution sampling test in
  `test_pilot_review` (now 9).
- `python -m analysis.verify_protocol` → `valid: true`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` **unchanged**
  (no `protocol/*.json` modified).

## Not executed here (requires researcher machine, .NET 10 + CPython 3.12)
```powershell
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 -Mode Preflight -RunId "20261228_122615" -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 -Mode Guided -RunId "20261228_122615" -SourceRoot "D:\Research\Pilot\modular-monolith-with-ddd"
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage5.ps1 -Mode Readiness -RunId "20261228_122615"
```
Baseline to preserve: 63 C# tests, 224 Python tests (now 269 after Stage 5-final). Never
claim unexecuted tests passed.

## Remaining researcher-only tasks (not automated)
- Timed repeat human review of the 9 selected files; record the disclosure.
- Decide G0 metadata-only expressions (D1), approve the Attach correction (D2), review the
  Group 2 observation (D3), determine Jellyfin `k` (D4).
- Approve matching rules and run reconciliation (D7).
- Explicitly approve and freeze the protocol (D5); resolve the version-label note (D6).

Stage 6 is not started by this change.

- **2026-12-28 (Stage 5-final delivery):** all automatable Stage 5 work committed as
  `74b178a` on `arena/32defaab-persistencegraph` and pushed; pull request **#12** opened
  against `main` (state `OPEN`, not merged — the merge remains a researcher action per the
  freeze constraints). `Ran 269 tests, OK (skipped=1)`; `verify_protocol` valid, fingerprint
  `72df430c…` unchanged. Remaining work is researcher-only (see above).

- **2026-12-28 (repository hygiene cleanup):** removed 538 Git-tracked virtual environment files
  from the root `.venv/` using `git rm --cached` (local working copies preserved on disk; no
  history rewrite, no force-push). Verified all tracked `.venv/` content was generated
  environment files (site-packages `igraph 0.11.9` / `texttable 1.7.6`, `pip`, `Scripts`,
  `Include`, `pyvenv.cfg`) with no source or research artifacts inside. Added `.gitignore`
  rules for `.venv/`, `venv/`, `env/`, `ENV/` and `analysis/.venv/`. Reproducibility of the
  Python environment verified from `analysis/requirements.lock.txt` in a fresh venv
  (`igraph==0.11.9`, `texttable==1.7.6`). Regression suite re-run: `Ran 269 tests, OK
  (skipped=1)`; protocol fingerprint unchanged (`72df430c…`). Windows recreation steps
  documented in `docs/reproducibility.md`.

- **2026-12-28 (Stage 5 Windows PowerShell compatibility correction):** fixed two
  defects in `scripts/Complete-Stage5.ps1`.
  - *Defect 1 (Preflight failure):* the script was UTF-8 without BOM and contained two
    em dashes (U+2014, bytes E2 80 94). Windows PowerShell 5.1 reads no-BOM files as
    ANSI (cp1252); byte 0x94 decodes to a right double quotation mark, which PowerShell
    treats as a string terminator, breaking the string literal and cascading into a
    `CommandNotFoundException` for `expected`. Root cause fixed by making the script pure
    ASCII (em dashes replaced with `--`); all `scripts/*.ps1` verified ASCII-only.
  - *Defect 2 (missing readiness report):* the Readiness mode invoked the Python readiness
    CLI, printed a success message and exited 0 without verifying the output files. Added a
    `Verify-ReadinessOutput` helper that checks both `stage5-readiness.json` and
    `stage5-readiness.md` exist (used by Readiness and Guided modes), distinguished report
    generation from research readiness, and turned the final fall-through into a hard
    failure so a skipped mode can never report false success.
  - Added `analysis/tests/test_powershell_stage5_scripts.py` (11 regression tests):
    ASCII/encoding checks for all `.ps1` scripts, Readiness/Guided verification gating,
    fall-through failure, and runtime smoke tests of the readiness CLI (both files
    written, missing run dir → pending, unwritable output → exit 2).
  - Regression: `Ran 280 tests, OK (skipped=1)`; protocol fingerprint unchanged
    (`72df430c…`). Real PowerShell 5.1/7 execution is not available in the analysis
    sandbox (no `pwsh`/`dotnet`; PowerShell release download redirects to a host outside
    the sandbox allow-list) — exact Windows verification commands are in
    `docs/windows-powershell-guide.md` §13. No research methodology, graph equations,
    protocol fingerprint, extraction or Stage 6 work touched.

- **2026-12-29 (Stage 5 Windows readiness crash fix):** the researcher's Windows Readiness
  run surfaced a real root cause behind Defect 2 that PR #13's output-verification fix
  correctly surfaced but did not address. `stage5_readiness.py` check 9 called
  `inventory.get('total_eligible_source_files', ...)` on `pilot-inventory.json`, but the
  production `pilot_inventory.py` writes that file as a JSON **list** of eligible-file
  records (the eligible count lives in the companion `pilot-inventory-manifest.json`).
  The `.get()` call raised `AttributeError: 'list' object has no attribute 'get'`, so the
  readiness CLI exited 1 and no report was written. Fixed check 9 to handle the real list
  form (eligible count = list length), with a defensive legacy-dict fallback. Updated the
  readiness test fixture to the real list format and added
  `test_inventory_as_list_is_handled_without_attribute_error`. Verified end-to-end: the
  list-format inventory no longer crashes and both `stage5-readiness.json`/`.md` generate
  with check 9 = PASS. Regression: `Ran 281 tests, OK (skipped=1)`; protocol fingerprint
  unchanged (`72df430c…`). No research methodology, graph equations, protocol fingerprint,
  extraction or Stage 6 work touched.

- **2026-12-29 (Stage 6 engineering):** implemented all technically independent Stage 6
  engineering in one session on `arena/39d460f7-persistencegraph` (from `6451f01`):
  formal-case infrastructure (Table C4 commits, commit verification, eligibility,
  compilation manifests, DRAFT gate with no bypass), Jellyfin four-cell sampling
  (`Random(13013)`, Table C9 cap from supplied median only) + Todo census, blinded
  reviewer package with leakage scanning, independent reference labels
  (separation/mixing), graph-comparison reporting, connectivity diagnostics,
  community diagnostics, size-preserving randomization (seed `1000000+10000a+100g+s`),
  descriptive paired statistics, 140-attempt dry-run plan, reporting/readiness,
  `python -m analysis.stage6` CLI and `scripts/Complete-Stage6.ps1`
  (Preflight/Plan/SyntheticTest/Validate/Readiness). Protocol unchanged
  (fingerprint `72df430c...`); no Todo/Jellyfin acquired or executed; Stage 5 human
  review untouched (still deferred/paused). Sync audit: local commit `1488ead` and its
  Stage 6 plan/reviewer-generator are **absent** from the connected repository —
  see `docs/stage6-engineering-report.md` §0. Tests (sandbox): `Ran 377 tests OK
  (skipped=2)` (dotnet e2e + live pwsh unavailable); C#/PowerShell runtime verification
  pending on Windows — exact commands in `docs/stage6-local-verification.md`.
## 29 December 2026 | Windows Stage 5 checkpoint

The PowerShell timer now normalizes action names. Guided archives a finished state before switching files, protects saved timings and pauses for confirmation. Runtime tests exercise the workflow with disposable forms. Readiness handles the production manifest, invariant list, ledger and diagnostic hashes. Reconciliation requires explicit approval before comparison and preserves a separate archive.

Release build succeeded with 12 NU1900 warnings. VSTest timed out connecting to its hosts. Direct xUnit passed 63 and Python passed 291, with no skips. Preflight passed on the clean pinned checkout and original run `20261228_122615`. The review copy has nine selected IDs, zero recorded decisions and nine missing durations. The first Guided prompt was reached with timing off. The protocol remains draft at fingerprint `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`. No Stage 6 work began. See the final report and D1 through D7 decision register.

## 29 December 2026 | Historical decision record, superseded by deferral

**Superseded by the deferral above.** The earlier checkpoint recorded acceptance of D1 through D7. Exact-line reconciliation is authorized only after validated human review and archival. A three-line window is for manual investigation only. Preserve draft status, the historical version labels and the fingerprint. Neither a freeze nor Stage 6 was authorized.

## Stage 6 integration audit

Both local histories located. The Windows recovery safeguards and Stage 6 proposal plan are being integrated on a feature branch. D1–D7 remain pending. Stage 5 human validation stays deferred.

The two histories were integrated at 97a7bbd. All 29 Windows review and PowerShell regression tests passed with temporary fixtures. The original D: baseline had three timer wrapper parse failures. The first compiled-frame test run passed 28 case, evidence and sampling tests, including a separate synthetic Git checkout with restore and two Release builds. No formal source was used.

## Stage 6 verified checkpoint

`97a7bbd` integrated the local branches. `7febf45` added compiled-file and prediction evidence. `7bde896` added opaque reviewer packages and separate locks. `d8c3b81` corrected diagnostics, retry planning and command safeguards. `33d2188` tightened provenance and review scope checks.

Release built with zero warnings and errors. Standard VSTest passed 64 tests. Python passed all 429. Windows PowerShell 5.1 and PowerShell 7.7 passed all five safe modes. Synthetic EF Core passed 10/10 invariants and two fresh 70/70 partition runs with five byte-identical replay files. Both artifact and protocol trees matched their initial SHA-256 baselines.

Formal work remains blocked. No new human labels, timing, reconciliation, sampling of actual sources or empirical results. Continue with synthetic Stage 7 metrics under the existing scientific constraints.

## Stage 7 start at e882873

- [x] Verified integrated histories, protected tree baseline and proposal. Baseline Release build clean, 64 C# and 429 Python tests passed. [Gap matrix](docs/stage7-engineering-report.md).
- [x] Site audit, design weights, agreement and writer recovery. Fixtures A–C and degeneracy checks passed (19 tests).
- [x] Fixed partitions, matched rebuilds, seed and weight checks, omissions and size controls. Eleven further tests passed including fixtures D and E.
- [x] Integrated Stage 6 projections, synthetic-only CLI, PowerShell modes, reports and fresh-process replay. Both Windows hosts passed, including refusal paths.
- [x] Full Release checks passed, 538 tests and 19 byte-identical Stage 7 artifacts. All four protected trees matched the pre-edit baseline. No formal or pilot execution.

## 31 December 2026 | Stage 8 engineering completion (synthetic only)

Implemented the decision-independent Stage 8 infrastructure on
`arena/3228ddf1-persistencegraph` (from `8277c4b`), reusing Stages 6/7
mathematical definitions, locks, sampling, diagnostics and statistics.

- New Python modules: `analysis/persistence_graph/stage8_{cases,pipeline,ledger,
  orchestration,statistics,export,archive,readiness}.py` and `analysis/stage8.py`
  CLI (preflight, readiness, plan, synthetic-test, resume, validate, replay,
  report, formal). Formal execution remains blocked with 8 explicit reasons,
  `TRUSTED_ADAPTERS = ()` and no enabling switch or bypass.
- New Windows workflow: `scripts/Complete-Stage8.ps1` (ASCII, BOM-less,
  PS 5.1-safe) with Preflight, Readiness, Plan, SyntheticTest, Validate,
  Replay, Report and Resume modes; output verification and exit-code handling.
- Synthetic pipeline: 140 rehearsal attempts on the sealed fictional fixture,
  `dev-S8-` ledger IDs, first-success-wins safe resume, SHA-256 manifest and
  input lock, graph identity <= 1e-12, descriptive paired statistics only.
- Thesis export: 14 CSV/JSON/Markdown table families + 3 vector SVG charts,
  all banner-labelled as synthetic; read-only evidence archiving.
- New regression tests: `test_stage8_cases.py`,
  `test_stage8_pipeline_and_ledger.py`, `test_stage8_integration.py`,
  `test_powershell_stage8_script.py` (29 tests).
- Documentation: `STAGE8_HANDOVER.md`, `docs/framework-architecture.md`,
  `docs/local-execution-guide.md`, `docs/stage8-engineering-report.md`,
  `docs/experiment-execution-checklist.md`,
  `docs/thesis-results-export-guide.md`,
  `docs/research-readiness-report.md`,
  `docs/final-researcher-decision-checklist.md`,
  `docs/human-validation-resume-procedure.md`; updated `AGENTS.md`, `README.md`
  and `.github/workflows/ci.yml`.

**Sandbox verification (CPython 3.11.2, igraph 0.11.9, Linux):**
`python -m unittest discover -s analysis/tests` -> **Ran 522 tests, OK
(skipped=13)** (493 baseline + 29 new). `python -m analysis.verify_protocol`
-> `valid: true`, fingerprint
`72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
unchanged. Stage 7 synthetic-test/validate/replay/formal unchanged and green
(70/70, VALID, IDENTICAL, exit 1). Stage 8 synthetic-test 140 attempts / 148
files, validate VALID, replay IDENTICAL; 40-attempt interruption + resume
reproduces the byte-identical full manifest; report 14 tables + 3 SVG charts;
archive verified; `stage8 formal` exits 1 with 8 blocking reasons.

**Not executed here:** `dotnet` Release build/tests and live Windows
PowerShell 5.1/7 (runtimes unavailable in sandbox); CI now covers Stage 8
safe modes on both Windows PowerShell hosts.

**Protected research state unchanged — unverified in this environment:** the
`C:`/`D:` Windows trees are inaccessible from this Linux sandbox and were not
touched. `STAGE7_HANDOVER.md` historically reports pilot `20261228_122615` /
`91c8ef24...` files 1–2 complete, file 3 paused at 7m10s, files 4–9 unstarted;
the zero-decisions/nine-missing-durations counts in the 2026-12-29 Windows
checkpoint entry refer to a **separate disposable review copy**, not the
original protected review (`docs/human-validation-resume-procedure.md`). No
timer resumption, annotation edits, human observations or invented durations.
D1–D7, percentile interpolation and reviewer presentation seed remain
PENDING_RESEARCHER; protocol remains DRAFT; no formal Todo or Jellyfin
execution.
