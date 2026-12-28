# Tracked Modification (Category B) Coverage Limitations

Stage 5C review of why the MyMeetings pilot detected **zero Category B
(tracked-modification) writes**. This document is a **technical-understanding
record** of extraction-scope limitations. It is deliberately kept **separate**
from the independent validation records
(`shared-write-diagnostics.json`, `writer_inventory_verification`,
`entity-writer-inventory.csv`) and makes **no** claim that the application has
no tracked modifications.

A zero Category B count is an **extraction-scope observation**: under the
approved single-method, EF Core-only protocol, no supported tracked-write
episode was confirmed. It is **not** evidence that the codebase performs no
tracked modifications, and it is **not** proof of complete architectural data
independence.

## 1. What the detector requires (confirmed writes)

A Category B (tracked) write is confirmed only when **all** of the following
hold (see `PersistenceOperationDetector.cs`):

1. **Supported read with tracking**: the entity is retrieved by a supported EF
   Core query and the query is **not** marked `AsNoTracking`
   (`InstanceProvenance.Tracked`).
2. **Mapped-property modification**: a property assignment or collection
   mutation occurs on the retrieved entity, and the property is in the
   context's discovered **mapped-property** set (fluent `Ignore` / `[NotMapped]`
   properties are excluded — Stage 4 fix).
3. **Feasible save**: a `SaveChanges`/`SaveChangesAsync` call on the **same
   context instance** is reachable **after** the modification within the same
   method, verified by Roslyn control-flow-graph reachability
   (`CanReach`, `EmitTrackedEpisode`).
4. **Context identity**: the save receiver is the same context instance token
   (`this`, a local/parameter name, or a field chain) as the retrieval.

Anything that fails a gate emits a Category U (unresolved) record plus a
diagnostic reason; it is **never** promoted to a confirmed write.

## 2. Why the pilot observed zero Category B writes — supported hypotheses

The following are **plausible coverage limitations**, each grounded in the
approved protocol's scope. They are hypotheses for researcher review, not
confirmed facts about MyMeetings.

- **Interprocedural modification workflows are not traced.** The detector is
  single-method: an entity retrieved in one method and mutated in another (via a
  parameter, return value, or field) does not form a Category B episode.
  Repository/Unit-of-Work patterns that split retrieval and mutation across
  methods are therefore invisible.
- **Domain model mutation methods.** Property assignments hidden behind
  domain-model helper methods (`order.MarkPaid()`) are not resolved as
  modifications of the tracked instance unless the helper is inlined into the
  same CFG scope.
- **Repository encapsulation.** When a repository wrapper issues the EF call,
  operations are attributed to the class that issues the call (by design). If
  retrieval and save happen inside the wrapper while the mutation happens in the
  caller, the episode is split and not confirmed.
- **Unit-of-work / SaveChanges locations.** `SaveChanges` is only recognized on
  a `DbContext` receiver (`EfCoreSymbols.IsDbContext`). A save invoked through a
  unit-of-work abstraction, an ambient scope, or a helper that is not a
  `DbContext` is not matched as a save event.
- **Unsupported database access.** Dapper or raw SQL modifications are
  `Unsupported` and never counted. MyMeetings is known to use Dapper for reads;
  any Dapper-based writes would also be invisible.
- **Context identity resolution.** Context identity is structural (receiver
  token). A context stored in a field and also passed as a parameter, or a
  context returned by a factory (`call@span`), will not match, so the save is
  not attributed to the same instance as the retrieval.
- **Indirect persistence operations.** Operations assembled via compiled queries,
  EF interceptors, or expression trees built in helpers are not traced unless the
  local expression traces to a mapped source.

## 3. What was NOT done (boundaries honoured)

- No interprocedural analysis was added.
- No tracked-modification relationships were artificially generated.
- The approved research methodology (single-method CFG scope, EF Core only) was
  not expanded.
- No Todo or Jellyfin analysis was performed.

## 4. Source locations for technical understanding

The researcher may inspect the following locations to understand the
tracked-write detection and its limits. These are **understanding aids**, not
validation records.

| Area | Location |
|---|---|
| Tracked-episode emission and gates | `src/PersistenceGraph.Extractor/PersistenceOperationDetector.cs` — `EmitTrackedEpisodes()` (~line 1365), `EmitTrackedEpisode()` (~line 1474) |
| CFG reachability (`CanReach`) | same file — `CanReach()` (~line 1569) |
| Save recognition | same file — `SaveChanges`/`SaveChangesAsync` on a `DbContext` receiver (~line 909) |
| Tracking provenance / `AsNoTracking` | same file — `InstanceProvenance.NoTracking` (~line 377), `HasAsNoTracking` (~line 433), handling (~line 1430) |
| Mapped-property exclusion (`Ignore`/`[NotMapped]`) | same file — `MappedPropertiesKnown` (~line 400), mapped-property selection (~line 824), gate (~line 1222) |
| Context identity tokens | same file — instance-record construction and receiver-token matching |
| Entity discovery / mapped properties | `src/PersistenceGraph.Extractor/DbContextDiscovery.cs` |
| Writer inventory (Rule T includes WriteB) | `src/PersistenceGraph.Extractor/ExtractionService.cs` — `BuildInventories` (~line 380), `WriteWriterCsv` (~line 494) |
| Diagnostics reasons | `persistence-diagnostics.jsonl` — `noFeasibleSave`, `controlFlowUnavailable`, `operationBlockMappingUnavailable`, `noTrackingSource`, `untraceableTrackingSource` |

## 5. Distinguishing evidence classes

- **Observed evidence**: zero Category B sites in `operations.jsonl` for this
  pilot, confirmed by the diagnostics.
- **Mathematical consequence**: with zero tracked writes, Rule E and Rule T
  writer inventories are identical for this pilot (`rule_e_equals_rule_t_writers
  = true`).
- **Extraction limitation**: the single-method EF Core scope may miss
  interprocedural, domain-model, unit-of-work, and non-EF tracked modifications.
- **Unverified architectural explanation**: any claim that MyMeetings performs
  "no tracked modifications" architecture-wide is **not** supported by this
  observation and must not be inferred.
