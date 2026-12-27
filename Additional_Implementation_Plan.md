Continue developing my PersistenceGraph master's research framework.

Stages 0 and 1 have already been implemented. Your next assignment
is to correct the existing structural extraction issues and implement
Stage 2 — EF Core persistence dependency extraction.

Before writing code, read:

1. PersistenceGraph_Implementation_Plan.md
2. PROGRESS.md
3. README.md
4. All existing source code and tests.
5. My accepted research proposal:
   Abdulmatin_Maher_MSCS_Proposal_v3_Final(1).pdf

The accepted research proposal is the scientific authority.

Preserve the existing architecture and working functionality.
Do not unnecessarily regenerate existing projects or replace
correct implementation.

==================================================
PART 1 — CORRECT STAGE 1
==================================================

1. Fix JSONL serialization.

The existing ExtractionService uses WriteIndented = true for
JSONL records.

Ensure every JSONL record is serialized as one complete JSON
object on one physical line.

Keep manifest.json human-readable.

Add automated tests that validate every individual JSONL line
using System.Text.Json.

Verify Python json.loads compatibility.

2. Correct virtual method resolution.

Review CallSiteWalker.DeclaredRoot().

The accepted proposal requires declared call targets.

Use the compile-time target resolved by Roslyn rather than always
walking to the original base declaration.

Preserve the distinction between calls resolved to a base method
and calls resolved to an overridden method.

Apply equivalent corrections to property accessors.

Update affected tests according to the accepted research protocol.

3. Correct multi-project symbol resolution.

Do not automatically select the first class matching a qualified
symbol name.

Resolve class identities using the owning project, assembly
identity and Roslyn symbol information.

Handle identical fully qualified class names in different projects.

Record ambiguous targets as unresolved.

4. Correct project loading.

Review MSBuildWorkspace.LoadMetadataForReferencedProjects.

Ensure eligible referenced production projects are loaded for
source analysis even when compiled assemblies already exist.

Add a multi-project fixture with cross-project method calls.

Verify that the same results are produced before and after
building the referenced projects.

5. Improve solution root validation.

If a specified --root project cannot be found, return a clear
error and nonzero exit code.

Do not silently select another project.

6. Protect experimental evidence.

Reject existing nonempty output directories by default.

Prevent accidental overwriting of previous research artifacts.

Preserve failed runs and diagnostics.

7. Improve structural extraction coverage.

Review:

- Field initializers.
- Property initializers.
- Constructor initializers.
- Expression-bodied members.
- Nested property access.
- Partial class declarations.
- Generic classes.
- Test-project exclusions.
- EF Core migrations.
- Generated source files.
- Startup seeding exclusions.

Do not exclude an entire class solely because it is named
Program or Startup when it contains eligible production logic.

Document unsupported constructs explicitly.

8. Fix collect_code.py.

Exclude the generated collected_code.txt report from its own
collection.

Exclude unnecessary generated directories, binaries, package
caches, credentials and personal absolute paths.

Run all existing tests after completing these corrections.

==================================================
PART 2 — IMPLEMENT STAGE 2
EF CORE PERSISTENCE EXTRACTION
==================================================

Implement EF Core persistence dependency extraction according
to Sections 4.4–4.6 and Appendix C, particularly Table C6 of
the accepted research proposal.

Continue using C#, .NET 10 and Roslyn semantic analysis.

Use real EF Core packages in synthetic test fixtures.

Do not execute the target application's business logic or
connect to a production database.

Do not use regular expressions or method names alone as the
primary operation detection mechanism.

Use semantic symbols and Roslyn operation analysis.

==================================================
A. CORE DATA MODELS
==================================================

Introduce appropriate strongly typed models for:

- DbContext identity.
- Entity identity.
- Entity mapping.
- Persistence operation.
- Operation category.
- Operation support status.
- Tracking evidence.
- Writer identity.
- Access identity.
- Extraction diagnostics.
- Extraction rule.

Maintain stable identifiers.

Entity identity must consist of:

DbContext identity + fully qualified mapped entity type.

Writer identity must consist of:

Class identity + entity identity.

Preserve every supporting source location even when multiple
operations are deduplicated into one writer.

==================================================
B. DB CONTEXT AND ENTITY DISCOVERY
==================================================

Implement:

- DbContext subclass identification.
- DbSet<TEntity> discovery.
- DbContext.Set<TEntity>() resolution.
- Explicit model registrations where statically identifiable.
- Inherited context members.
- Statically resolvable context interface mappings.
- Generic entity type resolution.
- Multiple DbContext support.
- Ambiguous context diagnostics.

Do not assume every property or class is a mapped database
entity.

Do not assume identical entity types in different contexts
represent the same persistence identity.

==================================================
C. READ OPERATION DETECTION
==================================================

Detect supported EF Core read operations:

- Find
- FindAsync
- ToList
- ToListAsync
- ToArray
- ToArrayAsync
- ToHashSet
- ToHashSetAsync
- First
- FirstAsync
- FirstOrDefault
- FirstOrDefaultAsync
- Single
- SingleAsync
- SingleOrDefault
- SingleOrDefaultAsync
- Any
- AnyAsync
- Count
- CountAsync

Trace terminal queries to their original mapped entity sources.

Support identifiable:

- Where queries.
- Select projections.
- Query variables.
- Joined queries.
- AsNoTracking queries.
- Async operations.

A filter without query materialization must not automatically
count as a completed read operation.

Emit one operation per distinct mapped context and entity at
the terminal source span.

==================================================
D. EXPLICIT WRITE DETECTION — CATEGORY A
==================================================

Detect supported explicit writes:

- Add
- AddAsync
- AddRange
- AddRangeAsync
- Update
- UpdateRange
- Remove
- RemoveRange

Also support:

- EntityState.Added
- EntityState.Modified
- EntityState.Deleted
- ExecuteUpdate
- ExecuteUpdateAsync
- ExecuteDelete
- ExecuteDeleteAsync

Resolve actual EF Core API symbols.

Do not classify List.Add(), collection.Remove() or unrelated
methods as database operations.

Attach and AttachRange alone must not be counted as writes.

SaveChanges and SaveChangesAsync alone must not be counted
as entity-specific writes.

==================================================
E. TRACKED MODIFICATIONS — CATEGORY B
==================================================

Implement conservative tracked entity modification analysis.

A tracked modification requires sufficient evidence of:

1. Retrieval of a tracked mapped entity.
2. Identification of the relevant local instance.
3. Modification of a mapped property.
4. A subsequent SaveChanges or SaveChangesAsync operation.
5. The same DbContext identity.
6. A feasible execution path.

Use Roslyn control-flow and data-flow analysis where necessary.

Consider:

- Null guards.
- Conditional assignments.
- Aliases.
- Local variable reassignment.
- Detached entities.
- AsNoTracking.
- Context tracking configuration.
- Multiple DbContext instances.
- Early returns.
- Save operations preceding modification.
- Multiple assignments within one modification episode.

Group related assignments into one tracked write episode per
method, local instance, mapped entity and save span.

Retain all supporting evidence.

Do not classify uncertain property assignments as confirmed
database writes.

==================================================
F. UNRESOLVED AND UNSUPPORTED OPERATIONS
==================================================

Implement Category U for uncertain evidence.

Examples include:

- Ambiguous entity mappings.
- Unresolved generic arguments.
- Uncertain tracking state.
- Uncertain save paths.
- Competing contexts.
- Opaque repository wrappers.

Keep confirmed unsupported operations separate from unresolved
operations.

Preserve any independently confirmed read even when the
corresponding write is unresolved.

Do not invent database relationships.

==================================================
G. IMPLEMENT BOTH EXTRACTION RULES
==================================================

Rule E — Explicit-only:

- All supported reads.
- Category A writes only.

Rule T — Tracked-inclusive:

- The same supported reads.
- Category A and Category B writes.

Generate both inventories from the same source analysis.

Ensure identical read inventories across E and T.

For each class, construct:

Ai = Set of accessed entities.

Wi = Set of written entities.

Enforce Wi as a subset of Ai.

Deduplicate writer relationships while preserving operation
locations.

Do not implement graph clustering during this stage.

==================================================
H. REQUIRED OUTPUT FILES
==================================================

Preserve existing outputs:

- manifest.json
- classes.jsonl
- calls.jsonl
- unresolved.jsonl

Add:

- contexts.jsonl
- entities.jsonl
- operations.jsonl
- tracking-evidence.jsonl
- accesses-E.csv
- accesses-T.csv
- writers-E.csv
- writers-T.csv
- persistence-diagnostics.jsonl
- persistence-summary.json

Every operation should retain, where applicable:

- Stable operation identifier.
- Class identifier.
- Method identifier.
- Context identifier.
- Entity identifier.
- Operation category.
- Operation kind.
- Supported API signature.
- Relative source file.
- Source span.
- Line number.
- Tracking evidence.
- Save evidence.
- Resolution status.
- Diagnostic reason.

Extend the manifest with extraction configuration, package
versions, input hashes and operation counts.

Use valid UTF-8, deterministic ordering and proper CSV escaping.

==================================================
I. AUTOMATED TESTING
==================================================

Create a synthetic EF Core fixture project containing:

- Multiple DbContext classes.
- Multiple mapped entities.
- Independent reader classes.
- Independent writer classes.
- Shared writers.
- Explicit database writes.
- Tracked entity modifications.
- Joined queries.
- Bulk updates.
- Bulk deletes.
- Multiple operations on the same entity.
- Negative and ambiguous examples.

Write automated tests for all supported operation families.

Include the following essential acceptance cases:

1. Two writes by one class to one entity:
   Two operation sites and one writer relationship.

2. Two classes writing the same entity:
   Two distinct writer relationships.

3. Tracked entity modification followed by save:
   Category B when all evidence is established.

4. AsNoTracking modification followed by save:
   No confirmed Category B write without re-tracking evidence.

5. Property change without save:
   No confirmed tracked write.

6. Save before property modification:
   No confirmed tracked write from that earlier save.

7. Different DbContext instances:
   No incorrect attribution.

8. Unrelated List.Add():
   No EF Core write.

9. Joined queries:
   Correct distinct mapped entity reads.

10. Repeated reads and writes:
    Preserve operation sites and deduplicate entity sets.

11. Partial classes:
    One stable class identity.

12. EF migrations and test projects:
    Correctly excluded.

13. Explicit-only and tracked-inclusive rules:
    Identical read inventories and correct writer differences.

14. Deterministic replay:
    Identical inputs produce equivalent outputs.

15. Cross-project EF Core access:
    Correct context, entity and class resolution.

Add synthetic expected-output tests with independently defined
expected labels.

Do not hard-code research application names or benchmark results
into the extraction algorithms.

==================================================
J. DOCUMENTATION AND FINAL REPORT
==================================================

Update:

- README.md
- PROGRESS.md
- docs/architecture.md
- docs/ef-core-extraction.md
- docs/extraction-rules.md
- docs/data-dictionary.md
- docs/known-limitations.md

Explain the implementation in straightforward language suitable
for a master's student.

Run the actual restore, build, test and extraction commands.

Report:

1. Stage 1 corrections completed.
2. Stage 2 components implemented.
3. Files created and modified.
4. Test results.
5. Actual synthetic extraction counts.
6. Explicit versus tracked-inclusive differences.
7. An example traced from source code to exported operation.
8. Known limitations.
9. Remaining implementation risks.
10. Readiness for Stage 3.

Do not fabricate passing tests or successful execution.

Do not silently skip failing tests.

If a required dependency is unavailable, report the exact
blocker and complete all independent work.

==================================================
RESEARCH BOUNDARIES
==================================================

Use synthetic fixtures only.

Do not begin formal MyMeetings pilot execution.

Do not analyze Todo or Jellyfin data for development tuning.

Do not implement Stage 3 graph construction yet.

Do not implement Leiden clustering yet.

Do not develop a frontend, dashboard, authentication system,
web API or production database.

Do not change the research methodology.

Complete Stage 1 corrections and Stage 2 implementation,
run all tests, update documentation and stop for my review.