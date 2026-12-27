# PROGRESS — PersistenceGraph stages 0 and 1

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
