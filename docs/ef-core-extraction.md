# Stage 2 EF Core persistence extraction

Stage 2 turns EF Core API usage into confirmed persistence operations with context-scoped entity
identity, then derives the Rule E / Rule T access and writer inventories. All classification is
semantic (Roslyn symbols + traced query sources); method names alone never classify an operation.

## Identity model

- **Context**: `ContextId = <Project>|<FullyQualifiedContextSymbol>`.
- **Entity**: `EntityId = <ContextId>|<FullyQualifiedEntityType>` — the same CLR type in two
  contexts is two different entities.
- **Writer**: one distinct (class, entity) pair; multiple operation sites collapse to one writer
  while preserving every supporting site.

## Production-class exclusions

`ProductionClassScanner.IsExcluded` decides graph-node eligibility in this precedence order
(first match wins; the reason is the value recorded as `startupSeeding`-style evidence in the
manifest `Exclusions` list, which enumerates exactly these seven reasons):

1. `interface` — `TypeKind.Interface`;
2. `recordStruct` — record structs;
3. `testProject` — project name contains `Tests`, or its csproj references `Microsoft.NET.Test.Sdk`;
4. `generated` — `[GeneratedCode]`/`[DebuggerNonUserCode]`, or a declaration in a generated file
   (`*.g.cs`, `*.designer.cs`, `*.generated.cs`, `*.AssemblyAttributes.cs`, `AssemblyInfo.cs`);
5. `external` — no source declarations (metadata-only types);
6. `migrations` — EF Core `Migration` subclasses;
7. `startupSeeding` — **any** declaration of the class is in a file named exactly `Program.cs` or
   `Startup.cs` (case-insensitive). This enforces the approved "Startup seeding classes"
   exclusion in `protocol/source-exclusions.json` (researcher-approved Stage 5C follow-up,
   2026-12-28) with the same filename set the pilot-inventory generator applies at file level.
   The rule matches declaration **file names**, never type names: a class merely named
   `Program`/`Startup` but declared in another file remains a production class, while a partial
   class with any declaration in an entry-point file is excluded as a whole, because the
   file-level rule excludes the entire entry-point file.

Excluded classes are not graph nodes: their call sites and persistence operations are not
extracted. Consequently the next MyMeetings extraction excludes at least the API `Program.cs`
entry-point class, and its production-class, call-site and downstream counts are a new baseline
— they supersede, and must not be compared as targets against, the historical pre-fix
`20261228_100816` run (877 classes, 2654 call sites; preserved, never overwritten).

## Context and entity discovery

For every `DbContext` subclass in production projects (abstract bases included, so inherited sets
resolve everywhere):

1. `DbSet<T>` properties/fields anywhere in the context inheritance chain;
2. `DbContext.Set<T>()` calls found in context syntax (including expression-bodied
   `DbSet<T> P => Set<T>()` properties);
3. fluent `modelBuilder.Entity<T>()` registrations in context syntax.

Entities of base contexts are merged into derived contexts (matched by unique
name + assembly across compilations). Migrations are not contexts.

## Context resolution at operations

A receiver is resolved to a discovered context by: exact symbol match, then unique
name + assembly match. Interface receivers resolve only when exactly one discovered context
implements the interface (uniquely, by construct). Otherwise the operation is Category U with a
diagnostic — a context is never guessed by first match.

## Supported reads (Table C6 families)

`Find/FindAsync`, `ToList(/Async)`, `ToArray(/Async)`, `ToHashSet(/Async)`, `First(/Async)`,
`FirstOrDefault(/Async)`, `Single(/Async)`, `SingleOrDefault(/Async)`, `Any(/Async)`,
`Count(/Async)` — confirmed when the terminal's receiver traces back through query composition
(`Where`, `Select`, `Join`, `Include`, `AsNoTracking`, …) to a mapped DbSet/`Set<T>()` source.
One read record per distinct (context, entity) at the terminal's span; unmaterialized filters
alone are not reads; local query variables, projections and joins are traced. Plain LINQ-to-objects
over non-EF sources (e.g. `List<T>.First()`) produces no operation. A LINQ-to-objects terminal
over a query-typed but untraceable receiver is Category U (`untraceableQuerySource`).

## Category A — explicit writes

`Add/AddAsync`, `AddRange/AddRangeAsync`, `Update/UpdateRange`, `Remove/RemoveRange` on
`DbContext`/`DbSet<T>`; bulk `ExecuteUpdate(/Async)`, `ExecuteDelete(/Async)` on a traced
`IQueryable<T>`; and `Entry(x).State = EntityState.Added|Modified|Deleted`. Entity from the
DbSet type argument or the write argument's type; unmapped/unresolvable → Category U.
`SaveChanges`, `Attach`, and property assignment alone are **not** Category A.

## Category B — tracked modifications

Confirmed only when **all** hold for one local episode:

1. the instance was retrieved by a supported read from a mapped source (tracked, not `AsNoTracking`);
2. a mapped property of that known local instance is modified (assignment, compound assignment,
   increment/decrement) — all sites preserved;
3. a later `SaveChanges(/Async)` exists on the **same context instance** (structural receiver token);
4. the save is reachable from the modification in the Roslyn control-flow graph (source order is
   the fallback when no CFG exists), and the instance was not detached/`Clear()`ed in between.

Multiple modifications group into one episode per (method, entity, local, save). Aliases through
locals are followed; reassignment replaces the tracked record; an explicit write on the same local
suppresses a duplicate tracked episode. Failed evidence becomes Category U with a reason:
`noTrackingSource`, `noFeasibleSave`, `untraceableTrackingSource`. A modification with no save in
the method at all is not a write and produces no record.

## Category U and Unsupported

- **U (Unresolved)**: uncertain evidence — never counted as a confirmed write.
  Reasons include `unresolvedContext`, `ambiguousContext`, `unresolvedEntityType`,
  `entityNotMappedInContext`, `untraceableDbSetSource`, `untraceableQuerySource`,
  `noTrackingSource`, `noFeasibleSave`, `untraceableTrackingSource`.
- **Unsupported**: confirmed EF Core operations outside the supported families (raw SQL:
  `ExecuteSqlRaw(/Async)`, `ExecuteSqlInterpolated(/Async)`, `ExecuteSql(/Async)`) — recorded,
  diagnosed (`rawSqlUnsupported`), never counted as writes.

## Inventories (Rule E and Rule T, one analysis)

- Access set `A_i` = entities with a supported Read or write under the rule.
- Writer set `W_i` = entities with a supported write under the rule, so `W_i ⊆ A_i` by construction.
- **Rule E** = reads + Category A. **Rule T** = reads + Category A + Category B.
- Independently confirmed reads are identical under E and T; tracked-only accesses appear only
  in T. Unsupported/U records contribute to neither rule.

## Determinism

Findings are deduplicated (same span/category/context/entity/kind), sorted, and only then given
global sequential IDs (`op-0001…`, `track-0001…`). Fully-qualified method signatures distinguish
overloads. Repeated runs on identical input produce byte-identical outputs.
