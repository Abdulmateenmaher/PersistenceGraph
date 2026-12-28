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
output SHA-256 hashes (its own hash excluded by construction). Stage 3 construction *requires*
the extractor `manifest.json` in its input directory and rejects incomplete extractions
(`Counts.compileErrors > 0` or Notes containing `incompleteBuild`); that file's hash is then
also recorded in `graph-manifest.json` `inputFiles`.

## Partition outputs (Stage 4)

See `docs/leiden-clustering.md` for semantics. Run identifiers are synthetic-development ids
`dev-<case>-<ConfigId>-s<seed:02d>-a<attempt:02d>` — never formal Tables C11a–C11g ids.
`ConfigId` ∈ {`G0`, `T-G1`, `T-G2`, `T-G3`, `T-G4`, `E-G1`, `E-G2`}; `Rule` ∈ {`S`, `T`, `E`}
(G0 is shared, rule `S`). Booleans are `true`/`false`; floats are unrounded (`repr`); empty
means undefined/unavailable — never zero.

### `memberships.csv` (deterministic; successful runs only)

Header `RunId,Case,ConfigId,GraphLabel,Rule,Seed,Attempt,ClassId,VertexIndex,OriginalMembership,
CanonicalCommunityId,CommunitySize,SingletonCommunity,IsolatedInGraph,IsolatedG0`.
One row per class per successful run, in canonical run order then vertex (ordinal class) order.
`OriginalMembership` is the raw Leiden label; `CanonicalCommunityId` is the lowest ordinal class
id in the community. `IsolatedG0` is empty when `nodes.csv` carried no `Isolated` column.

### `communities.csv` (deterministic; successful runs only)

Header `RunId,Case,ConfigId,GraphLabel,Rule,Seed,Attempt,CanonicalCommunityId,OriginalMembership,
Size,Singleton,IsolatedVertex,Members`. `Members` is the `;`-joined ordinal member class list.
`IsolatedVertex` = singleton community consisting of a vertex isolated in this graph.

### `partition-summary.csv` (deterministic; successful runs only)

Header `RunId,Case,ConfigId,GraphLabel,Rule,Formula,GraphFile,Seed,Attempt,Vertices,Edges,
Communities,MinCommunitySize,MedianCommunitySize,MaxCommunitySize,SingletonCount,LargestShare,
Collapsed,Modularity,SizeVector`. `MedianCommunitySize` may end in `.5`; `Modularity` is empty
where undefined (edgeless/empty); `SizeVector` lists community sizes in canonical community
order, `;`-joined. Sizes always sum to `Vertices`.

### `run-ledger.csv` (execution evidence; every attempt)

Header `RunId,Case,ConfigId,GraphLabel,Rule,Formula,GraphFile,Seed,Attempt,Status,FailureReason,
Vertices,Edges,Communities,SingletonCount,LargestCommunitySize,LargestShare,Collapsed,Modularity,
DurationSeconds,InputFileHash`. One row per attempt in canonical run order, including failures
and unavailable configurations (shape fields empty for those). `Status` ∈
{`success`, `failure`, `unavailable`}. `DurationSeconds` includes the in-process replay
recomputation and is the only intended byte-level difference between replays.

### `partition-diagnostics.jsonl` (execution evidence; every attempt)

One JSON object per line (keys sorted): `runId, case, configId, graphLabel, rule, formula,
graphFile, seed, attempt, status, failureReason, vertices, edges, communities, communitySizes,
singletonCount, largestShare, collapsed, modularity, durationSeconds, inputFileHash`.
Null (not 0) marks undefined numeric fields for non-successful attempts.

### `reproducibility-checks.json` (deterministic)

`tool, toolVersion, case, attempt, passed, replayChecks[], identicalGraphChecks[],
completeness{successfulRuns, allClassesAssignedOnce, isolatedSingletonViolations[]},
unavailableConfigurations[], notes`. Each replay/identical check records `equivalent` plus
`disagreeingPairs/totalPairs/disagreementFraction` from exact co-membership counting.

### `partition-manifest.json` (deterministic)

`tool, toolVersion, case, attempt, seeds, selectedConfigurations, leidenConfiguration{...},
pythonVersion, igraphVersion, igraphCLibraryVersion, inputDirectoryName, inputFiles{...},
upstreamExtractionFiles{...}, outputs{...}, notes`. `inputFiles` hashes the Stage 3 files read
(incl. `graph-manifest.json` itself); `upstreamExtractionFiles` carries Stage 3's recorded
extraction hashes for provenance; `outputs` hashes only the four deterministic result files
(ledger/diagnostics excluded because durations legitimately vary; manifest itself excluded).
