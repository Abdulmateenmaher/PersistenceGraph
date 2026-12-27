# Data dictionary

All extractor outputs are UTF-8. JSONL files contain exactly one complete JSON object per
physical line. CSVs use `\n` line endings with standard quoting. Paths are repository-relative.
Deterministic ordering everywhere; no timestamps in graph outputs.

## Extractor outputs (14)

### `manifest.json`
Single pretty-printed JSON document: `Case`, `Commit`, `Licence`, `BuildRoot`, `Versions`
(dotnetRuntime, roslyn, extractor, microsoftEntityFrameworkCore when present), `Exclusions`,
`Counts` (productionClasses, callSites, unresolvedSites, compileErrors, contexts, entities,
persistenceOperations, reads, writesA, writesB, unresolvedOperations, unsupportedOperations,
accessesE, accessesT, writersE, writersT, persistenceDiagnostics), `InputHashes`
(project → SHA-256 over its source files), `Notes` (`incompleteBuild` when compileErrors > 0).

### `classes.jsonl`
One per eligible production class: `ClassId` (`Project|Symbol`), `Project`, `Symbol`,
`Declarations[]` (`File`, `StartLine`, `StartColumn`, `EndLine`, `EndColumn`).
`IsPartial` is computed, not serialized.

### `calls.jsonl`
One per direct call site: `SiteId` (`site-NNNN`, global after deterministic ordering), `Caller`,
`Target`, `Method`, `Dispatch` (static/virtual/instance), `CallKind` (invoke/ctor/propget/propset),
`File`, `Span` (`startLine:startCol-endLine:endCol`), `Line`.

### `unresolved.jsonl`
Structural unresolved sites: `Location` (`file:line`), `Reason` (interface/sender/externalTarget/
recordStruct/testProject/generated/external/migrations/startupSeeding), `Evidence`.

### `contexts.jsonl`
One per discovered DbContext: `ContextId`, `Project`, `Symbol`, `Abstract`, `EntityCount`,
`File`, `Span`, `Line`.

### `entities.jsonl`
One per (context, entity) assignment: `ContextId`, `EntityId`, `EntityType`, `EntityClrType`,
`DbSetProperty`, `DiscoveryMethod` (DbSet/Set/FluentApi), `MappedProperties[]`, `File`, `Span`, `Line`.

### `operations.jsonl`
One per persistence operation: `OperationId` (`op-NNNN` global sequential),
`ClassId`, `MethodId` (fully-qualified signature with parameter types), `ContextId`, `EntityId`
(empty when unresolved), `Category` (Read/WriteA/WriteB/Unresolved/Unsupported),
`OperationKind` (e.g. `ToListAsync`, `ExecuteUpdate`, `EntityState.Modified`, `TrackedModification`),
`ApiSignature`, `File`, `Span`, `Line`, `SupportStatus` (Supported/Unsupported/Unresolved),
`TrackingEvidenceKey` (nullable), `SaveEvidence` (nullable, `file:span`), `ResolutionStatus`
(Resolved/Unresolved/Unsupported), `DiagnosticReason` (nullable), `EvidenceLocations[]`
(all modification sites of a Category B episode).

### `tracking-evidence.jsonl`
One per tracked-modification episode (confirmed or unresolved): `Key` (`track-NNNN`),
`RetrievalSite`, `RetrievalLocation`, `LocalInstance`, `EntityId`, `ContextId`,
`ModifiedProperties[]`, `ModificationLocations[]`, `SaveSite`, `SaveLocation`, `SameContext`,
`FeasiblePath`, `UnresolvedReason` (nullable), `SupportingEvidence[]` (human-readable chain).

### `accesses-E.csv` / `accesses-T.csv`
Header `Rule,ClassId,ContextId,EntityId`. One row per distinct (class, entity) access under the
rule. Rule E = supported reads + Category A; Rule T adds Category B.

### `writers-E.csv` / `writers-T.csv`
Header `Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds` (`;`-separated op ids).
One row per distinct writer (class + entity).

### `persistence-diagnostics.jsonl`
`Severity`, `Message`, `File`, `Line`, `Reason`, `Evidence` (nullable). One per uncertain or
unsupported operation finding.

### `persistence-summary.json`
Object keyed by rule (`E`, `T`): `Rule`, `ContextCount`, `EntityCount`, `OperationCount`
(supported in rule), `ReadCount`, `WriteACount`, `WriteBCount`, `UnresolvedCount`, `WriterCount`,
`AccessCount`, `OperationsByKind`, `OperationsByCategory`, `Diagnostics[]` (full records).

## Graph outputs (Stage 3)

See `docs/graph-construction.md` for the file list. Edge CSVs share the header
`ClassA,ClassB,Weight` with `ClassA < ClassB` ordinally; weights are unrounded (`repr`).
`edge-differences.csv` columns: `Contrast`, `Tolerance`, `ClassA`, `ClassB`, `HigherWeight`,
`LowerWeight`, `Difference`, `Classification`. `graph-summary.json` records layer/configuration
availability and sums, contrast statistics, the `G2−G1 = 0.25(Q−P)` deviation, connectivity
group counts, and per-invariant pass/fail with detail. `graph-manifest.json` records input and
output SHA-256 hashes (its own hash excluded by construction).
