# PersistenceGraph implementation plan

**Abdulmatin Maher · Bakhtar University MSCS**

*A Persistence-Aware Weighted Graph Framework for Microservice Boundary Identification in .NET Monolithic Applications*

Use the accepted **Abdulmatin_Maher_MSCS_Proposal_v3_Final(1).pdf**, Sections 4–6 and Appendices A–C, as the research protocol. It takes precedence over older drafts. PersistenceGraph, folder names and commands are suggested engineering choices. This document specifies work to do. It contains no measured research results.

## Start here

Save this file in your repository and provide the coding agent with the accepted PDF privately. Paste this first prompt.

> Read PersistenceGraph_Implementation_Plan.md and the accepted PDF. Inspect the existing workspace. Implement stages 0 and 1 only. Use a synthetic C# project. Create working code, automated tests and a short README. Run the tests. Show me one class and one direct call with the source line, and explain how they were found. Preserve existing work. Record actual commands, versions, tests, failures and next steps in PROGRESS.md. Stop before external applications, pilot work or formal evaluation. Never invent successful builds, source observations, labels or results.

For later sessions, replace N with the next stage.

> Read the plan, accepted proposal and PROGRESS.md. Implement stage N only. Run earlier regression tests and the stage checks. Preserve previous evidence. Report changed files, exact reproduction commands, actual output, unresolved risks and my next review task. Update PROGRESS.md. Do not hard-code benchmark names to force a result, tune against final cases or change the study design without my agreement.

**Researcher responsibilities** — Confirm departmental requirements under Section 4.12 before the formal pilot. Make the independent manual annotations and architectural assignments, review discrepancies, approve protocol changes and interpret the outcomes. The agent can prepare blank forms and score locked labels. Keep its predictions hidden during the independent review.

## Stage 0 — Reproducible setup

Use a C# command-line extractor and a Python analysis package connected through versioned data files. Start with a local console workflow. No production database or runtime instrumentation is required.

| Directory | Purpose |
|---|---|
| src/PersistenceGraph.Cli | Arguments, diagnostics and exports |
| src/PersistenceGraph.Core | Stable identifiers, record types and validation |
| src/PersistenceGraph.Extractor | Roslyn and EF Core analysis |
| analysis | Python graph layers, Leiden, evaluation and reporting |
| tests | Synthetic C# solutions, unit tests, integration tests and expected outputs |
| protocol | Case manifest, extraction rules, exclusions, seeds and amendment history |
| review | Private source inventory, blank forms and locked labels |
| artifacts/<version>/<case> | Build logs, evidence, graphs, partitions, metrics and reports |
| docs | Setup, design decisions, limitations and defense notes |

- [ ] Check Git and .NET 10 SDK availability. Record dotnet --info, installed SDKs, OS, processor and RAM. Check each project's SDK constraints. Pin compatible Roslyn, Microsoft.Build.Locator and Microsoft.CodeAnalysis.Workspaces.MSBuild packages.
- [ ] Create a CPython 3.12 virtual environment. Install igraph==0.11.9 and record the underlying C library version. Lock C# and Python dependencies.
- [ ] Add build, test and clean replay instructions. Exclude personal PDFs, credentials, raw third-party repositories, private labels and generated output from public Git history. Archive research evidence separately.
- [ ] Run external builds in isolation without credentials. Refuse to overwrite prior runs. Record input hashes, UTC times, commands, exit status and errors.

**Pass** — A clean checkout builds, C# tests run, and Python imports the pinned igraph version.

## Stage 1 — Extract direct dependencies

Use MSBuildLocator before loading MSBuild assemblies. Load a .csproj with MSBuildWorkspace and its production references. Add .sln support with a selected root. Keep workspace and compilation diagnostics. Flag incomplete builds.

- [ ] Identify production classes and record classes by project and fully qualified symbol. Merge partial declarations, retain paths and preserve isolated nodes. Exclude interfaces, record structs, tests, generated code, external libraries, migrations and startup seeding.
- [ ] Resolve direct calls through semantic symbols and Roslyn operations. Include explicit constructors and source property accessors. Compound assignments can invoke both getter and setter. Deduplicate by site, target and call kind. Use declared virtual targets.
- [ ] Preserve directed site records. Exclude self-calls and external targets from graph weights. Log unresolved interfaces and ISender.Send separately. Keep inferred request-to-handler links outside G0.
- [ ] Use deterministic ordering, relative paths, source spans and readable line numbers.

| Export | Required evidence |
|---|---|
| manifest.json | Case, commit, licence, build root, versions, exclusions and counts |
| classes.jsonl | Class ID, project, symbol and declaration locations |
| calls.jsonl | Site ID, caller, target, method, dispatch, call kind, file, span and line |
| unresolved.jsonl | Location, reason and available symbol evidence |
| operations.jsonl | Class, context, mapped type, operation, signature, category, support and source evidence |
| writers.csv | Rule, context, entity, writer class and supporting site IDs |

The last two files begin in stage 2. Implement this suggested command contract.

~~~bash
dotnet run --project src/PersistenceGraph.Cli -- extract \
  --project tests/Fixtures/Calls/Calls.csproj --case synthetic \
  --out artifacts/dev/synthetic
dotnet test
~~~

**Pass** — A synthetic partial class A calls B twice, B calls A once, C is isolated and an interface call is unresolved. Use static methods to avoid extra constructors. Expect three nodes, three direct sites, one unordered A–B edge of raw weight 3 and an interface diagnostic. Add tests for properties, constructors and exclusions.

## Stage 2 — EF Core operations

Implement Table C6 by resolved API signature and mapped type. Identify entities by context plus mapped type. A writer is a class, regardless of how many sites it contains.

| Category | Detection rule |
|---|---|
| Read | Find and FindAsync, plus traceable terminal queries including ToList, ToArray, ToHashSet, First, FirstOrDefault, Single, SingleOrDefault, Any, Count and their async forms. Emit each distinct mapped type in joined queries at the terminal span. |
| A | Explicit Add, Update, Remove and supported async/range variants, entry states Added/Modified/Deleted, ExecuteUpdate/Delete and async variants |
| B | Tracking lookup, mapped property assignment and a later save on the same context and feasible path |
| U | Ambiguous mapping, tracking, generic binding or save path. Keep source evidence and any resolved read. |
| Unsupported | Confirmed manual write outside supported families, such as raw SQL. Count against overall coverage. |

- [ ] For B inspect aliases, guard branches, order, no-tracking, detachment and reassignment. Keep all assignment sites in one episode per method, local, entity and save span.
- [ ] A save alone, Attach alone, an unrelated list Add or a filter alone gives no write. Count underlying repository operations once.
- [ ] Rule E retains reads and A. Rule T retains the same reads and A plus B. Deduplicate writer pairs without losing sites.
- [ ] Test successful updates, different contexts, missing saves, detached entities, joined reads, bulk operations, state changes and uncertain bindings.

**Pass** — Synthetic ground truth matches both rules. Two writes by the same class to one entity yield two sites and one writer.

## Stage 3 — Weighted graph construction

For each unordered pair i < j, count direct call sites in both directions as c. For each class form A, the set of accessed entities, and W, the subset written. Compute p as Jaccard similarity of access sets and q as Jaccard similarity of writer sets. Jaccard equals intersection size divided by union size, with zero for an empty union. Use inverted entity indexes and sparse call maps.

Divide each raw layer by its sum over unordered pairs to produce S = N(c), P = N(p), Q = N(q). A zero-total layer is unavailable. Do not redistribute weight. Skip only configurations requiring missing layers and record why. Preserve every node and only positive edges.

| Graph | Formula | Purpose |
|---|---|---|
| G0 | S | Shared structural baseline |
| G1 | 0.50 S + 0.50 P | General access |
| G2 | 0.50 S + 0.25 P + 0.25 Q | Write emphasis |
| G3 | 0.75 S + 0.125 P + 0.125 Q | Low persistence |
| G4 | 0.25 S + 0.375 P + 0.375 Q | High persistence |

- [ ] Export raw and normalized edges. Audit G1−G0, G2−G1 and G2−G0 over the union of positive pairs. Absent weights are zero. Count increases, decreases and unchanged pairs with tolerance 1e−12 and repeat at 1e−13 and 1e−11. Report sum, mean and maximum absolute differences. Preserve unrounded values.
- [ ] Test G2−G1 = 0.25(Q−P). Both share edge support. P = Q implies identical graphs. When all extra B writes already have corresponding reads, E and T must yield identical G1.
- [ ] Freeze writer inventories by rule before clustering. Record every writer's G0 degree, weighted strength, component ID (lowest class ID), component size, isolation and reachability to other writers.

**Numeric acceptance test** — X and Y write Order, Z only reads Order. Each accesses only Order. The only call is X to Z. In pair order XY, XZ, YZ expect S = (0,1,0), P = (1/3,1/3,1/3), Q = (1,0,0), G1 = (1/6,2/3,1/6), G2 = (1/3,7/12,1/12). Absolute differences sum to 1/3.

## Stage 4 — Reproducible partitioning

Build an undirected igraph graph with explicit vertex count, ordinal class order, sorted endpoints and unrounded weights. Use Python 3.12 and igraph 0.11.9.

~~~python
import random
import igraph as ig

def partition(g, seed):
    ig.set_random_number_generator(random.Random(seed))
    return g.community_leiden(
        objective_function="modularity", weights="weight",
        resolution=1.0, beta=0.01, n_iterations=-1,
        initial_membership=list(range(g.vcount()))
    ).membership
~~~

**Pass** — Replay synthetic fixtures in fresh processes. Compare co-membership, ignoring arbitrary group IDs. Identical inputs and seeds must agree. Confirm every class appears once, isolated nodes stay singleton and collapses are flagged.

## Stage 5 — Pilot and freeze

Use only MyMeetings for development on real code. Reserve Todo and Jellyfin for evaluation. Appendix C, Table C4 specifies these revisions.

| Case | Repository | Required Git commit | Build target |
|---|---|---|---|
| Pilot | [MyMeetings](https://github.com/kgrzybek/modular-monolith-with-ddd) | 91c8ef24b4cb6ef558c95d8267fa07d68c7059f8 | src/API/CompanyName.MyMeetings.API/CompanyName.MyMeetings.API.csproj |
| A | [Todo](https://github.com/jasontaylordev/CleanArchitecture) | daf46a6d250f85cf27e0489229f05cd3ccdde891 | src/Web/Web.csproj |
| B | [Jellyfin](https://github.com/jellyfin/jellyfin) | 17c3d43ebed013d8f4463dcc45dd5fa616d9f9ab | Jellyfin.Server/Jellyfin.Server.csproj |

For each case at its appropriate stage, use a clean checkout. Confirm the hash exactly. Do not silently substitute a newer version. Verify licensing and required SDKs. Capture the following Bash replay in a new dated log. Set project and expected_commit from the table.

~~~bash
set -euo pipefail
test "$(git rev-parse HEAD)" = "$expected_commit"
git rev-parse HEAD
dotnet --info
dotnet restore "$project"
case "$project" in
  src/API/*) set -- ;;
  *) set -- -p:OpenApiGenerateDocuments=false ;;
esac
dotnet build "$project" -c Release --no-restore "$@"
dotnet build "$project" -c Release --no-restore "$@"
~~~

- [ ] Verify the pilot example MeetingMemberCommentLikeRepository.cs, AddAsync at line 23 and Remove at line 54. Expect two sites and one writer. Investigate mismatches without hard-coding.
- [ ] Time manual review of up to four files per stratum in ordinal path order. Assign context references first, other repositories/services second and remaining files third. Record active minutes, pauses, operation counts and negative files. Calculate median nonzero duration m.
- [ ] Freeze the signature list, file exclusions, known examples, annotation guide, tests, tool versions, run manifest, seeds, ordering and sampling budget. Tag the protocol version before evaluation.
- [ ] Demonstrate two traceable source examples and a reproducible pilot partition. Keep preliminary records separate from dated replays. Never claim missing original logs were recovered.

**Pass** — Researcher reviews feasibility, runtime, blind forms, frozen configuration and pilot discrepancies. If pilot timing is unavailable, resolve it before choosing the sample size.

## Stage 6 — Evaluation data and independent review

**Engineering checkpoint, 29 December 2026.** The [traceability table](docs/stage6-engineering-report.md) records the tested infrastructure for these requirements. The following research actions are blocked until the [prerequisites](docs/stage6-readiness.md) are met. Retain Stage 5 deferral and the draft fingerprint.

Build A and B using the recorded revisions. Save predictions before manual annotation. Keep all previously inspected files outside independent estimates. Do not tune against evaluation outcomes.

1. **Todo census.** Review every eligible application request handler. Tables C3, C5 and C8 provide known examples. Check the three tracked updates and the weather handler negative. The preliminary TodoItem writer count is 2 under E and 4 under T. TodoList has 2 and 3. Report actual discrepancies rather than forcing agreement.
2. **Jellyfin checks.** Trace the UserDataManager state assignment, insert and bulk update, LinkedChildrenService bulk update/delete and insert, ItemPersistenceService shared writer and NextUpService joined read. Cross-check Tables C3 and C7 without double counting.
3. **Jellyfin sample.** List compiled production C# files in the server and transitive application projects. Apply exclusions and remove all development and known files. Deduplicate and sort relative paths ordinally. Search case-insensitively for DbContext, DbSet, SaveChanges, EntityFrameworkCore or mapped set names. A positive prediction means either rule found a read or write.
4. **Draw.** Form four cells in order — hit/positive, hit/negative, outside/positive, outside/negative. Record k nonempty cells and actual review budget B in minutes (900 proposed). Common cap = min(15, floor(B/(k × m))). Take at most that many from each cell, up to 60 total. If k = 0 no independent estimate is available. If the cap is below one, revisit the budget before drawing.
5. **Blind review.** Use a dedicated Python random.Random(13013) with Fisher–Yates in cell order, without replacement. Archive the ordered frame, selection, counts and inclusion probabilities privately. Present shuffled complete files without cells or predictions. Record negatives. Lock original labels before matching. If available, a second reviewer checks every fifth file and disputes. Retain both decisions.
6. **Architectural evidence.** Before viewing partitions, assign documented functional responsibilities using versioned sources and reasons. Leave shared, ambiguous or undocumented classes unassigned. Lock labels separately. Never use them in graph construction, weight selection or clustering.

**Pass** — Record exposure history, labelled coverage, sample size, unknowns and source-level discrepancies. If an evaluation case loses eligibility, follow Section 4.3 before comparing outcomes. A single writer pattern supports illustration only.

## Stage 7 — Metrics and validity controls

**Next development target.** Reuse the verified Stage 6 graph comparisons, fixed G0 profiles, partition diagnostics, module agreement, size controls and paired summaries. Develop synthetic site and writer scoring, complete versus partial inventories, rescoring and robustness checks. Keep formal inputs inaccessible.

Implement and test these calculations on synthetic inputs before opening formal results. Every rate must include its numerator and denominator. An undefined rate is unavailable with a reason.

| Measure | Calculation |
|---|---|
| Writer separation | Entities with writers in multiple groups divided by entities with at least two writer classes |
| Reader separation | Among entities with readers and writers, share with a reader outside every writer community |
| Structural crossings | Crossing original direct call sites divided by all original resolved interclass sites |
| Partition shape | Full size vector, count, minimum, median, maximum, singleton count and largest share. Flag a single collapsed group. |
| External separation | Fraction of labelled same-module pairs placed apart |
| External mixing | Fraction of labelled different-module pairs placed together |
| Membership change | Fraction of unordered class pairs whose co-membership differs |
| Operation accuracy | Match file, span, class, context, mapped type and operation. Wrong labels give a false positive and a miss. |
| Writer accuracy | Deduplicate class–entity pairs within review scope. Compute precision and recall without file weights. |
| Exact writer recovery | Compare predicted and confirmed sets only for fully reviewed entities with a predicted or confirmed writer. Mark partial sets separately. |

- [ ] Report connected, disconnected and all eligible writers by entity. A flag for isolated writers overlaps the disconnected group. Do not add it twice.
- [ ] For Jellyfin independent site precision and recall, weight each sampled file's TP, FP and FN by N/n within its cell before computing ratios. Keep known files and Todo separate. Exclude indeterminate labels and report counts. Separate supported recall from overall coverage including unsupported positives.
- [ ] Score each fixed partition against E, T and reviewed writers. Report entities entering and leaving eligibility and compare the common subset. Compare rebuilt E and T partitions against the same reviewed inventory.
- [ ] For each primary partition, shuffle memberships 1,000 times using Fisher–Yates, keeping group sizes, calls, writer sets and module labels fixed. Use a separate generator with seed 1000000 + 10000a + 100g + s where a is 1 for Todo or 2 for Jellyfin, g is 0, 1 or 2 and s is the Leiden seed.
- [ ] Recompute splits, crossings, external separation and mixing. Report observed, shuffled mean, observed minus mean, empirical 2.5th and 97.5th percentiles and sample SD divided by sqrt(1000). These are random allocation summaries. Do not interpret them as population confidence intervals.
- [ ] Use sparse edges and contingency counts for large graphs. Verify optimized calculations against brute-force fixtures. Test empty denominators, collapsed groups, identical graphs, permutations preserving size, overlapping writers and cluster ID renaming.

**Pass** — For a fixture with two eligible entities and one split, the rate is 1/2. A collapsed partition has zero splits and crossings with positive denominators and must be flagged. Empty denominators never become zeros.

## Stage 8 — Formal runs and analysis

Generate the complete run ledger before executing it. Mirror Tables C11a–C11g. Use seeds 1 through 10 in each row.

| Rule and graphs | Attempts per case | Both cases |
|---|---:|---:|
| Shared G0 | 10 | 20 |
| T, G1 and G2 | 20 | 40 |
| T, G3 and G4 | 20 | 40 |
| E, G1 and G2 | 20 | 40 |
| Total | 70 | 140 |

- [ ] Store G0 once per case and seed. Apply size controls to the 30 primary partitions per case. For 60 successful primary partitions this yields 60,000 shuffled allocations outside the 140 attempts.
- [ ] Keep run ID, protocol version, commit, input hashes, rule, graph, seed, attempt, status, duration, errors and membership. Example A01-SG0-01. Append retries and preserve failures. Use first successful attempt under the frozen protocol. A changed rule requires a new version and rerunning affected conditions.
- [ ] Pair only matched successful case/seed runs. Compare G1−G0, G2−G1 and G2−G0. Report percentage-point differences, matched counts, individual changes, medians, ranges, increases, decreases and ties by application.
- [ ] Report writer pair co-membership across seeds, direction reversals across weights, and leave-one-entity-out rescoring of fixed partitions. Keep optional mediator and graph reconstruction checks separate.
- [ ] Interpret writer separation and crossings as internal diagnostics. Without independent module evidence, do not claim better architecture. Report null or adverse outcomes, collapse and trade-offs. Seeds and shuffles do not increase the number of applications.

**Pass** — All 140 initial IDs are accounted for with honest status, unavailability or errors. A separate clean replay reproduces selected partitions and summary counts. Reconcile discrepancies before reporting.

## Stage 9 — Deliver and defend

- [ ] Package source, dependency locks, setup commands, licence notes, case hashes, configuration, tests, input reconstruction instructions and failure history.
- [ ] Produce per-case tables and figures for extraction errors, graph changes, connectivity, group sizes, primary contrasts, size controls, external agreement and stability. Link each result to its run IDs and underlying source records.
- [ ] Explain one split that changed and one that persisted where available. Show how shared entity access, structural calls or group size could explain the result.
- [ ] Map RQ1 to boundary trade-offs, RQ2 to extraction accuracy and RQ3 to robustness. Identify what remains unsupported. Record AI assistance accurately.
- [ ] Provide a short demo using a synthetic sample. Keep private records and restricted data out of any public package.

## Progress record for every agent session

~~~text
Stage and protocol version
Files changed
Exact build, test and replay commands
Test totals and failures
Evidence paths and input hashes
One example I can explain
Limitations and decisions requiring review
Next stage and its entry conditions
~~~

**Definition of done** — Another researcher can rebuild the framework, reconstruct permitted inputs, repeat runs, audit a reported boundary down to source evidence and understand unsuccessful cases. The thesis does not require G2 to win.

