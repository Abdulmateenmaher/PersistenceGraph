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
  (no design-time EF model is built). Shadow properties and ignored properties are therefore
  treated as modifications when assigned on a tracked instance.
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

- The development sandbox for the Stage 2/3 session had **no .NET SDK** and no access to
  NuGet/Microsoft download hosts, so the C# solution could not be built or tested there.
  All C# was syntax-checked and statically reviewed, but the Stage 2 gate (green build + tests
  on a machine with the SDK) remains to be executed by the researcher — see PROGRESS.md.

## Graph layer notes

- A zero-total layer (e.g. no persistence operations) makes dependent configurations
  **unavailable** by design; consumers must check `graph-summary.json` instead of assuming
  weights exist.
- Entity connectivity groups use Rule T writers. Group D overlaps B/C and is a diagnostic only.
