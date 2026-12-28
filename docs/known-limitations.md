# Known limitations

Unsupported or approximate constructs are documented here, with their effect on results.
Anything not listed as supported in `docs/ef-core-extraction.md` must be treated as absent
evidence, never as a confirmed write.

## Source-scope limits (extractor)

- **Lambdas and local functions** inside a method are not persistence-analyzed (query lambdas
  are fine — they are traced as part of the query, not analyzed as bodies). EF calls made only
  inside a lambda/local function are missed.
- **Field/property initializers** are walked for structural call sites but are not
  persistence-analyzed; EF reads/writes there are missed.
- **Interprocedural flow is not traced**: an entity retrieved in one method and modified in
  another (passed as a parameter) is not a Category B episode. Repository wrappers therefore
  attribute operations to the class that issues the EF call (by design — see fixture
  `OrderRepository`/`OrderService`).
- **Collection elements**: modifications through `list[0].Prop = …` or foreach elements over a
  tracked collection are supported for direct local/element patterns; more complex aliasing
  (method returns, fields holding entities across calls) is not resolved and stays unattributed.
- **Context instance identity is structural** (receiver token: `this`, local/parameter name,
  field chain). Two different calls returning a context (`call@span`) never match, which is
  conservative. A context stored in a field and also passed as a parameter will not match.
- **Guarded saves** use Roslyn CFG reachability; when no CFG can be built for a method, source
  order is the fallback (documented in the evidence string).
- `ChangeTracker.Clear()` detaches tracked instances of that context token; `Entry(...).State =
  Detached` detaches the argument local. Other detachment APIs (`ChangeTracker.Entries()`
  loops, `context.Entry(e).State` on non-local roots) are not modeled.

## Semantic limits

- **Mapped properties** are approximated as all public instance properties of the entity type
  (no design-time EF model is built). Statically identifiable exclusions *are* applied:
  `[NotMapped]` properties/entities and fluent `Ignore(property)` / `Ignore(entity)` remove
  entries from the discovered mapping, and tracked-modification detection uses the discovered
  per-context mapped-property list, so assignments to fluent-ignored properties do not support
  Category B writes (Stage 4 fix + regression fixture). Remaining edges: shadow properties
  cannot be known without a design-time model; an entity inherited across compilations and
  merged after discovery carries its base context's exclusions; and the permissive fallback
  for untraceable sources (empty known set) is unchanged — such episodes can never become
  confirmed writes and stay Category U.
- **Raw SQL** (`ExecuteSqlRaw`, interpolations, `FromSqlRaw` queries) is recorded as
  Unsupported and never counted; entities touched only by raw SQL are invisible to P/Q.
- **Compiled queries, EF interceptors, and expression trees built in helpers** are not traced:
  a query assembled elsewhere and materialized locally resolves only if the local expression
  traces to a mapped source.
- **Dynamic dispatch** (`dynamic` receivers) is unresolved.
- Interface-typed context receivers resolve only when exactly one discovered context implements
  the interface; multiple implementers → `ambiguousContext` (Category U).

## Structural layer limits

- Delegate `Invoke` targets and user-defined operator invocations are not recorded as sites.
- `??=` records both a get and a set although the setter is conditional (approximation kept
  from Stage 1).
- Reason `sender` is a legacy Stage 1 heuristic (`Send` on a `*Sender*` interface); all other
  interface calls use reason `interface`. Either way they stay outside G0.

## Environment limits (this workspace)

- The development sandboxes for the Stage 2/3 and Stage 4 sessions had **no .NET SDK** and no
  access to NuGet/Microsoft download hosts (only GitHub/PyPI/npm-class hosts), so the C# solution
  could not be built or tested there; CPython 3.12 downloads were likewise blocked in the Stage 4
  sandbox (development verification used system CPython 3.11.2 with the same pinned igraph
  0.11.9). The researcher-reported local execution on Windows (2026-12-28: C# 60/60, Python 29/29,
  invariants 10/10, synthetic extraction/graph counts) is recorded in PROGRESS.md as reported
  results — the Stage 4 sandbox independently reproduced the Python side only. The Stage 4 C#
  fluent-Ignore fix and its new regression test (61 C# tests expected) require the researcher's
  green local run before they count as verified.

## Partitioning limits (Stage 4)

- **Edgeless igraph hang guarded, not hidden**: pinned igraph 0.11.9 does not terminate on
  edgeless modularity Leiden; the guarded singleton result and undefined modularity are
  documented in `docs/leiden-clustering.md`. In the normal Stage 3→4 flow such configurations
  are recorded unavailable upstream and never partitioned.
- **Sequential RNG**: igraph's generator is process-global; partitioning is single-process
  sequential by design (reset per call). Parallel workers would need separate processes.
- **Empty node set rejected**: a graph directory with zero eligible classes is incomplete
  evidence (GraphInputError), never an empty partition. A one-class *available* graph
  partitions to its single singleton community.
- **Loader scope**: graph-manifest hash verification covers files listed by Stage 3; the
  upstream extraction hashes inside it are carried into the partition manifest for
  provenance but cannot be re-verified from the graph directory alone (the extraction
  files are not present there). Weight *sums* are cross-checked against the summary when
  recorded, but are not required to equal 1.0 — Stage 4 deliberately accepts any positive
  weights so synthetic/hand-built graphs remain testable; Stage 3 guarantees sum 1.0 for
  real pipeline outputs.
- **Durations are execution metadata**: ledger/diagnostics durations include the in-process
  replay recomputation and vary between machines/runs; they are excluded from the manifest
  hashes and from all deterministic result files.

## Graph layer notes

- A zero-total layer (e.g. no persistence operations) makes dependent configurations
  **unavailable** by design; consumers must check `graph-summary.json` instead of assuming
  weights exist.
- Entity connectivity groups use Rule T writers. Group D overlaps B/C and is a diagnostic only.

## Stage 5C notes

- **CSV diagnostics schema**: `analysis/persistence_graph/pilot_diagnostics.py` reads the
  access/writer exports with a header-based reader that shares the single authoritative
  reader in `analysis/persistence_graph/inputs.py` (`read_csv_rows`). The authoritative
  export schemas are `accesses-*.csv: Rule,ClassId,ContextId,EntityId` and
  `writers-*.csv: Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds`; columns
  are resolved by verified header name, never by position. UTF-8 BOM, quoted values, and
  CRLF/LF endings are handled. Malformed rows, duplicate headers, missing required columns,
  empty identifiers, rule mismatches, unknown contexts/entities, invalid operation
  references, and inconsistent entity-to-context mappings all fail fast with filename and
  row. See `docs/pilot-study.md` and the Stage 5C test suite.
- **Metadata-only EF Core configuration expressions** (e.g. `Ignore(c => c.ScratchNote)`)
  are recorded as structural call sites under the approved definition and therefore appear
  in G0. They are not mapped persistence operations. This is a known structural-layer
  approximation; excluding them would be a methodological change requiring researcher
  approval. See `docs/synthetic-extraction-audit.md`.
- **Tracked-write (Category B) coverage** is limited to single-method, EF Core, mapped-
  property, same-context-instance episodes verified by CFG reachability. Interprocedural,
  domain-model, unit-of-work, and non-EF (Dapper/raw SQL) tracked modifications are not
  detected. A zero Category B count is an extraction-scope observation, not evidence of
  architectural data independence. See `docs/tracked-write-limitations.md`.
- **Shared-write (Q) layer**: when no entity has two distinct writer classes the raw Q
  layer has zero total weight and dependent configurations (G2/G3/G4/E-G2) are marked
  **unavailable** — never replaced with zero-valued normalized layers and never with
  redistributed weights. An empty Q layer reflects only the observed EF Core writer
  relationships and is not proof of architectural data independence.
