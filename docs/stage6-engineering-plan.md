# Stage 6 engineering plan | Evaluation data and independent review

29 December 2026. **Decision-independent infrastructure implemented and verified with isolated fixtures.** Stage 5 human validation is DEFERRED. D1 through D7 are pending. The protocol remains DRAFT. Formal extraction, sampling, review, partitioning and scoring are on hold.

The purpose of Stage 6 is to assemble auditable evaluation inputs, obtain independent human labels where possible and preserve them before comparisons. The unit of inference is one application revision. The pilot stays separate throughout.

## Authority and scope

The primary source is `Abdulmatin_Maher_MSCS_Proposal_v3_Final.pdf`, SHA-256 `683fdafae9ab109e3e673133debb3efaf220abbf23389c789686f99a3fbf93cd`. Page references use the printed page numbers. Sections 4.3 through 4.11, Table B1 and Appendix C supply the requirements. The Stage 6 section of `PersistenceGraph_Implementation_Plan.md` gives the repository sequence. [Architecture](architecture.md) and the [data dictionary](data-dictionary.md) define current interfaces.

| Planned case | Revision from Table C4, p. 35 | Build root from p. 41 | Evaluation scope |
|---|---|---|---|
| Todo | `daf46a6d250f85cf27e0489229f05cd3ccdde891` | `src/Web/Web.csproj` | Census of all eligible application request handlers |
| Jellyfin | `17c3d43ebed013d8f4463dcc45dd5fa616d9f9ab` | `Jellyfin.Server/Jellyfin.Server.csproj` | Independent production-file frame and separate known examples |

These are proposal references. Neither formal checkout was inspected. Keep formal case entries locked in `protocol/case-manifest.json` during preparation. The proposal reports a preliminary Linux SDK version of 10.0.405. The pilot Windows SDK is 10.0.402. Record the actual replay environment and any approved variation before attributing reproducibility.

## Decision boundaries

| Dependency | Safe engineering now | Before using formal data |
|---|---|---|
| D1 and D2 | Test identity, evidence preservation and nullable fields with invented records. | Settle the structural baseline and recognized signatures. Version the choices. |
| D3 and D4 | Specify exclusions, draw inputs and tests for missing inputs. | Validate the pilot, resolve the sample observation and timing limitations, approve the rule and actual budget. Observe k only from authorized extraction. |
| D5 and D6 | Check immutable manifest references and distinguish protocol versions by hash. | Resolve version provenance, complete the checklist and obtain explicit freeze and evaluation authorization. |
| D7 | Keep original labels separate from adjudication. Test duplicate rejection. | Resolve the pilot comparison independently. Formal site matching follows section 4.9, p. 21. The pilot line-tolerance comparator cannot substitute for it. |

No engineering check grants methodological approval. A change to the protocol after inspection requires a documented version and an explicit assessment of exposure before further work.

## Implementation checkpoint

The [engineering report](stage6-engineering-report.md) maps the following acceptance criteria to the integrated code and tests. [Windows verification](stage6-local-verification.md) records completed checks. Research execution is governed by [readiness](stage6-readiness.md). This plan separates future empirical acceptance from reusable engineering.

## Delivery sequence and acceptance tests

### 1. Revision and compilation manifest

**Implemented.** The optional compiled-document sidecar extends the Roslyn `WorkspaceLoader` and `ProductionClassScanner` design with a separate export of compiled project documents. Retain repository-relative paths, project membership, exclusion reasons, file hashes and class declarations. Keep the fourteen existing extractor exports stable. Preserve one class ID across partial declarations and one file entry for a linked file compiled by several projects. Compare compiled documents with existing `classes.jsonl` declarations. The recursive MyMeetings inventory alone cannot establish which files were compiled.

**Authorized replay only.** Verify clean revision, owner, licence, dependencies and executable build scope. Restore once and build Release twice without restore, with OpenAPI document generation disabled for the evaluation roots. Capture commands, effective properties, working directories, timestamps, exit status and logs. Stop on failure. Retain attempts separately. Verify workflows, resolved interclass calls and at least two distinct multi-writer patterns under T before inspecting outcomes. Count identical unordered writer sets once for pattern eligibility. If eligibility fails, follow section 4.3, p. 14. A single pattern permits illustration only.

**Tests.** Use synthetic projects with a linked file, a partial class, an uncompiled file, a generated file, tests, migrations and startup seeding. Validate exclusion precedence against section 4.4. Flag unresolved policy differences, including mixed production and seeding files. Reject stale revisions and incomplete builds.

### 2. Private validation frame and prediction archive

**Implemented.** `stage6_evidence.private_frame` wraps `inputs.py`, the extractor manifest, `operations.jsonl`, `tracking-evidence.jsonl` and both rule inventories. Validate file hashes, project-qualified class IDs, context plus mapped type, full spans, method and operation family. Preserve unresolved and unsupported evidence. Cross-check writer evidence against access sets. Keep graph generation and clustering outside this path.

**Authorized replay only.** Save predictions before labelling. Build the Todo census from eligible handlers and reconcile coverage with the prior inspection log. Tag the previously inspected handlers, including the weather example, as descriptive. Keep the Appendix C examples, all protocol-development exposures and pilot material outside independent estimates. Record who inspected what, when and why. Deduplicate repeated examples across Tables C3, C5, C7 and C8. Do not tune the extractor to reproduce preliminary counts.

**Tests.** Exercise overlapping prior exposures, duplicate operations, a missing prediction, a negative file, a supported read with an uncertain write, repeated writer pairs and incomplete entity coverage. Require a complete accounting of included and excluded paths.

### 3. Jellyfin draw specification

Sections 4.8 and 4.9, pp. 18-21, and Table C9, p. 40, govern future implementation. Deduplicate repository-relative paths and sort ordinally. Search case-insensitively for `DbContext`, `DbSet`, `SaveChanges`, `EntityFrameworkCore` and mapped set names. A prediction is positive if E or T predicts a read or write. Keep the following cell order, including empty cells.

1. Keyword hit with prediction
2. Keyword hit without prediction
3. No keyword hit with prediction
4. No keyword hit without prediction

Keep the ordered frame, eligibility, exposure log, rule predictions, cell and population N in private storage. For the proposed rule, record actual available minutes B, the accepted nonzero pilot median m and the number k of nonempty cells. The proposed 900 minutes exclude reconciliation and the Todo census. Missing or unusable timing blocks a draw. For k equal to zero there is no independent estimate. For positive k and m, the proposed common cap is `min(15, floor(B / (k * m)))`. A cap below one requires a budget review. Draw `n = min(N, cap)` per cell with at most 60 files overall. Forecast effort as m times the total draw.

Use a dedicated Python `random.Random(13013)` for Fisher-Yates in the specified order without replacement. Archive the implementation version, runtime, ordered inputs, actual draw and probabilities `n/N` for nonempty cells. Keep reviewer presentation order separate. The package builder shuffles sorted pooled paths with an explicit presentation seed stored in the analyst archive. No observed k, draw or cap is assigned here.

**Synthetic tests.** Exercise missing m, k equal to zero, an empty cell, an undersized cell, a cap below one, duplicate paths, exact replay and independence from global random state. Verify population accounting and the absence of backfill.

### 4. Reviewer materials and evidence lock

**Implemented for synthetic data.** `analysis/persistence_graph/review_packet.py` serializes an already ordered sequence of relative file paths as a UTF-8 CSV with only `review_order` and `relative_path`. It has no data source, selection logic, CLI or formal case binding. `analysis/tests/test_review_packet.py` checks deterministic output, Unicode, normalization, quoting, duplicates and rejection of private records. Run `python -m unittest analysis.tests.test_review_packet` from the repository root using the existing environment. This index alone does not establish blinding.

**Implemented.** `review_lock.prepare_selection` generates a separate reviewer directory containing complete files in shuffled order and blank forms. Before copying, resolve paths against the pinned source root, reject escapes and check source hashes. Keep predictions, cell membership, weights, exposure history and private filenames outside the reviewer directory. Check paths, directory listing, metadata and contents for disclosure. Do not include the pilot review or any prefilled decisions.

The evidence workflow follows Table B1, p. 32, with separate records for case, site, operation, tracked episode, reviewer label, resolution, sampling, writer set, profile and module. Record reviewer ID, date, confidence, rationale, file, span, class, context, mapped type and operation. Require explicit negatives. Keep supported, confirmed unsupported and indeterminate labels distinct. Preserve the full tracked episode evidence. Lock original labels and their SHA-256 manifest before revealing predictions. A second reviewer, if available, checks every fifth presented file and disputed sites. Preserve both labels and separate reasons for resolution. A single reviewer cannot establish inter-reviewer agreement.

**Tests.** Require rejection of missing negatives, inconsistent identities, duplicate labels, edited locked files and pre-existing output paths. Verify every presentation file has exactly one private provenance entry. Test separate reviewer records and disputes without modifying originals.

### 5. Independent architecture evidence and Stage 7 handoff

Before viewing partitions, preserve documented responsibilities with class ID, source revision, location, reason and assignment status. Leave shared, conflicting and undocumented classes unassigned. Record the fraction of eligible classes with a unique label. Lock the mapping outside graph construction, tuning and Leiden. Reuse `connectivity.py` to prepare the G0 writer profile and freeze rule-specific eligible lists before clustering. Keep component, isolation and reachability information without double counting overlapping flags.

Specify formal matches on file, span, class, context, mapped entity and operation. Keep wrong labels, misses and false positives traceable. Exclude indeterminate records from scoring while reporting their count. Hand off site counts grouped by file and cell for later `N/n` weighting of independent site totals. Deduplicate class and context-qualified entity writer pairs across files without file weights. Preserve supported recall, broader coverage and completeness flags separately. Exact writer recovery requires fully reviewed entities with a predicted or confirmed writer. Keep empty denominators unavailable.

**Exit criteria.** Verify immutable build and prediction manifests, eligibility, exposure and selection records, original labels, separate adjudication, coverage, unresolved cases, module locks, replay checks and approved exceptions. Issue a handoff manifest with hashes and a list of omissions. Stage 7 owns metric computation. No formal partition attempts, thesis estimates or architectural claims belong to this preparation.

## Integrated engineering inventory including reusable Stage 7 and 8 support

| Area | Deliverable |
|---|---|
| Formal cases | Case configuration (Proposal Table C4 commits, build projects), repository/commit verification, project discovery, file eligibility, compilation manifests from existing logs, output protection, formal-execution gate |
| Jellyfin sampling | Four-cell frame (keyword × prediction), known-example exclusion, `random.Random(13013)` Fisher–Yates draw without replacement, Table C9 cap from explicitly supplied median/budget, analyst manifest |
| Todo census | All eligible request handlers; known examples tagged separately |
| Reviewer package | Blinded forms/instructions, opaque IDs, copied sources under opaque IDs, analyst mapping kept outside; leakage scanner |
| Architectural evaluation | Reference-label import/validation/coverage; separation + mixing (approved metrics only) |
| Graph comparison | Added/removed/changed edges, signed/abs differences, identical-P/Q, empty layers, unavailable configs, identity deviation |
| Connectivity | Writer/entity diagnostics, groups A–D, component distribution, indirect-dispatch diagnostics (never edges) |
| Community diagnostics | Size vector/distribution, largest/singleton shares, collapsed flag, crossing call-site rate, split rates (all/connectivity subsets), reader separation |
| Randomization | Size-preserving Fisher–Yates shuffles, seed `1000000+10000a+100g+s`, observed-vs-shuffle summaries with percentiles/MCSE |
| Statistics | Matched-seed paired contrasts per case, median/mean/range, increase/tie/decrease counts, membership change; no significance tests, no pseudoreplication |
| Orchestration | 140-attempt dry-run plan (Table C11 IDs), validation, safe-resume calculation, DRAFT blocking with no bypass |
| Reporting | JSON/CSV/Markdown bundles, run manifests with hashes/fingerprint/environment, blank C11 templates, synthetic banner |
| CLI / PowerShell | `python -m analysis.stage6` subcommands; `scripts/Complete-Stage6.ps1` modes Preflight/Plan/SyntheticTest/Validate/Readiness |

## Explicitly out of scope / prohibited here

- Resuming or altering the deferred Stage 5 human review (File 3 remains
  paused; no timings or annotations are fabricated or regenerated).
- Approving D1–D7, freezing the protocol, or changing its fingerprint.
- Acquiring/building/extracting Todo or Jellyfin; executing any of the 140
  formal partition attempts; producing real thesis results.
- Inventing the pilot median `m`, the Jellyfin cell count `k`, architectural
  labels, statistical tests, or repository URLs for the formal cases.
- Modifying graph equations, normalization, or unavailable-layer handling.
