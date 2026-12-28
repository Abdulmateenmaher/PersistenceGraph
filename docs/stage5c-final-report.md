# Stage 5C Final Report

**Branch:** `arena/2d9452c4-persistencegraph` (base `65ec53c`)
**Date:** 2026-12-28
**Status:** Stage 5C complete for researcher review. **Stage 6 not started. Protocol not approved/frozen.**

This report summarizes the Stage 5C work: pilot corrections, evidence-integrity
strengthening, and protocol-readiness preparation. All work is on the current
branch; nothing was merged directly into `main`.

## 1. CSV bug root cause

`analysis/persistence_graph/pilot_diagnostics.py::_read_csv_pairs` read the
access and writer export CSVs **positionally**, assuming a two-column
`class_id, entity_id` file. The authoritative C# exporter
(`src/PersistenceGraph.Extractor/ExtractionService.cs`) actually writes two
**different** schemas:

- `accesses-{E,T}.csv`: `Rule, ClassId, ContextId, EntityId` (4 columns)
- `writers-{E,T}.csv`: `Rule, ContextId, EntityId, WriterClassId, SupportingOperationIds`
  (5 columns)

The old reader took column 0 as `class_id` and column 1 as `entity_id`, so it
misread the `Rule`/`ClassId` (access) and `Rule`/`ContextId` (writer) columns as
class/entity pairs. This silently produced an incorrect — frequently empty —
writer/access inventory and undermined every downstream diagnostic.

## 2. Exact corrections implemented

- Added a single authoritative header-based CSV reader `read_csv_rows` in
  `analysis/persistence_graph/inputs.py`:
  - `utf-8-sig` (strips UTF-8 BOM), `newline=""` (CRLF/LF + multi-line quoted values).
  - Case/space-insensitive header resolution; **duplicate header rejection**.
  - Required-column validation; **malformed/extra-field row rejection**.
  - Values normalized to stripped strings; diagnostics include filename + 1-based row.
- Refactored `inputs._read_csv` to delegate to `read_csv_rows` (no behavior regression;
  Stage 3 tests still green).
- Rewrote `pilot_diagnostics.py` CSV reading to resolve columns **by verified header name**
  into `AccessRelationship` / `WriterRelationship` records, with validation of:
  rule consistency vs. filename, empty required identifiers, entity-to-context prefix
  consistency, unknown context/entity references, invalid supporting operation references,
  duplicate relationships, and cross-file entity-to-context conflicts.
- Added `reconstruct_writer_inventory` (independent reconstruction from `operations.jsonl`)
  and `verify_writer_inventory` (10-metric cross-check + raw Q layer).
- Extended `write_diagnostic_reports` to emit `pilot-execution-summary.md` and
  `protocol-readiness-checklist.md`, and to preserve supporting operation IDs in
  `entity-writer-inventory.csv`.
- Extended `analyze_pilot_results.py` CLI with `--protocol-dir`.
- Enhanced `scripts/compare-synthetic-runs.ps1` to compare on stable source evidence.

## 3. Files changed

| File | Change |
|---|---|
| `analysis/persistence_graph/inputs.py` | Added `read_csv_rows`; `_read_csv` delegates to it |
| `analysis/persistence_graph/pilot_diagnostics.py` | Header-based CSV parsing, validation, writer-inventory reconstruction/verification, new reports |
| `analysis/analyze_pilot_results.py` | Added `--protocol-dir` |
| `analysis/tests/test_pilot_diagnostics.py` | Rewritten for actual schema; 31 tests incl. 20 required cases + e2e |
| `analysis/tests/test_workload.py` | +9 boundary-case tests |
| `analysis/tests/test_pilot_review.py` | +2 group-precedence / max-12 tests |
| `scripts/compare-synthetic-runs.ps1` | Stable-evidence comparison + full evidence dump |
| `docs/synthetic-extraction-audit.md` | New |
| `docs/how-to-complete-pilot-review.md` | New |
| `docs/tracked-write-limitations.md` | New |
| `docs/protocol-readiness.md` | New |
| `docs/dependency-security-record.md` | New |
| `docs/stage5c-final-report.md` | New |
| `docs/known-limitations.md` | Stage 5C notes |
| `docs/pilot-study.md` | Stage 5C section |
| `docs/protocol-freeze.md` | Fingerprint verification note |
| `docs/manual-validation.md` | Stage 5C verification |
| `docs/testing.md` | Test counts and new suites |
| `README.md` | Stage 5C status + docs list |
| `PROGRESS.md` | Stage 5C session record |
| `AGENTS.md` | Current status |

## 4. New regression tests

- `test_pilot_diagnostics.py` (31 tests): valid Rule E/T writer CSVs, valid access
  inventories, five-column writer relationships, multiple supporting operation IDs, duplicate
  writer relationships, identical entity names in different contexts, reordered columns,
  UTF-8 BOM, CRLF endings, empty valid inventories, missing required headers, empty class/entity
  identifiers, incorrect rule values, malformed rows, unknown context references, quoted field
  values, invalid operation references, duplicate headers, inconsistent entity-to-context
  mappings, compatibility with existing extraction outputs (end-to-end through
  `write_diagnostic_reports`), writer-inventory reconstruction, Q-layer metrics, repository
  example dedup, overwrite protection.
- `test_workload.py` (+9): `k != 4`, cap exactly 1, cap below 1, incomplete reviews, negative
  budget/cells, non-finite durations, pauses excluded from median, single zero duration pending.
- `test_pilot_review.py` (+2): group precedence with 4-per-group cap and max 12 total; empty
  relative-path rejection.

## 5. Actual test results

- **Python:** `python -m unittest discover -s analysis/tests` → **Ran 158 tests, OK
  (skipped=1)**. The 1 skip is the dotnet end-to-end test (no .NET SDK in this sandbox). Suites:
  test_graph_construction 33, test_leiden 31, test_membership 20, test_partition_pipeline 14,
  test_pilot_diagnostics 31, test_pilot_review 7, test_workload 18, test_protocol 4.
  (Previously 121 → +37 new tests. Baseline coverage not decreased.)
- **C#:** **not executed** in this sandbox (no .NET SDK; NuGet/Microsoft hosts unreachable).
  No C# was modified. Exact local commands are in §12. The researcher-reported baseline is 61
  C# tests; no claim is made that they were re-run here.
- **End-to-end diagnostics CLI** run on a synthetic extraction using the actual exporter schema:
  all 8 reports produced; writer-inventory reconstruction matched the CSV inventories exactly;
  raw Q layer empty; protocol fingerprint reproduced.
- **Protocol:** `python -m analysis.verify_protocol` → `valid: true`, fingerprint
  `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`.
  **Addendum (2026-12-28, later the same day):** `extraction-signatures.json` was
  corrected to remove `Attach`/`AttachRange` from `explicit_writes` (Proposal
  Table C6). The protocol is now at 0.5.1-draft with fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`; see
  `protocol/protocol-change-log.md`. The fingerprint above is the historical
  Stage 5C value.

## 6. Pilot evidence verification

- The corrected parser was verified end-to-end against realistic exports in the actual schema
  (access 4-column, writer 5-column), including BOM, CRLF, quoted values, reordered columns, and
  all malformed-input rejection paths.
- The original pilot execution (`RunId 20261228_100816`) is **not** present in this environment
  (artifacts are git-ignored). The exact researcher command is:
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\analyze-pilot-results.ps1 -RunId "20261228_100816"
  ```
  It reads existing artifacts without recompiling or re-clustering and writes corrected
  diagnostics to a separate timestamped output directory, preserving the original run.
- Expected outputs: `pilot-execution-summary.md`, `pilot-scientific-diagnostics.md`,
  `entity-writer-inventory.csv`, `entity-access-summary.csv`, `shared-write-diagnostics.json`,
  `tracked-write-diagnostics.md`, `repository-example-verification.md`,
  `protocol-readiness-checklist.md`, and `diagnostic-manifest.json` (source-artifact SHA-256
  hashes + diagnostic tool version, marked corrected after the CSV fix).

## 7. Shared-write layer explanation

- The writer inventory was independently reconstructed from `operations.jsonl` and compared
  against `writers-E.csv`, `writers-T.csv`, `accesses-E.csv`, `accesses-T.csv`, and the graph
  summary. The 10 metrics (distinct entities, writer classes, relationships, explicit/tracked
  write sites, per-entity writer counts, shared-write pairs, Rule E vs T equality) are computed
  in `writer_inventory_verification`.
- In the reported pilot, no entity has two distinct writer classes, so the **raw Q layer has
  zero total weight**. G2, G3, G4, and E-G2 are correctly classified **unavailable** — they
  are **not** replaced with zero-valued normalized layers and weights are **not** redistributed.
- An empty Q layer is an **observed extraction result**, a **mathematical consequence** (Rule E
  and Rule T inventories coincide), and an **extraction-limitation** statement. It is **not** an
  **unverified architectural explanation** that the application has no shared database
  responsibilities. These four classes are kept distinct in the diagnostics and docs.

## 8. Tracked modification limitations

- The pilot detected **zero Category B (tracked) writes**. This is an **extraction-scope
  observation** under the approved single-method, EF Core, mapped-property, same-context,
  CFG-reachability protocol.
- Potential coverage limitations (hypotheses, not confirmed facts): interprocedural
  modification workflows, domain-model mutation methods, repository encapsulation / unit-of-work
  patterns, `SaveChanges` locations, unsupported database access (Dapper/raw SQL), context
  identity resolution, and indirect persistence operations.
- No interprocedural analysis was added; no tracked relationships were fabricated. Source
  locations for technical understanding are listed in `docs/tracked-write-limitations.md`,
  kept separate from independent validation records.

## 9. Synthetic discrepancy findings

- The 79→82 site / 16→17 edge / 28→29 persistence-edge / 86→87 unresolved deltas are explained
  at the code-review level by three EF Core model-configuration / non-persistent property
  operations: `customer.ScratchNote = …` (`propset`), `customer.TransientLabel = …`
  (`propset`), and `Ignore(c => c.ScratchNote)` (1 unresolved `externalTarget` invoke + 1
  resolved `propget`). This accounts for +3 sites, +1 resolved edge, +1 unresolved target.
- **Recommendation:** preserve the current scientific definition (metadata-only configuration
  expressions remain structural call sites in G0). Excluding them is a methodological change
  requiring researcher approval, a protocol-change-log entry, and a new fingerprint. Full
  evidence, interpretation, and the local evidence-collection command are in
  `docs/synthetic-extraction-audit.md`.

## 10. Outstanding researcher decisions

1. Whether metadata-only EF Core configuration expressions belong in G0 (see §9).
2. Local Windows execution of the pilot and regeneration of corrected diagnostics.
3. Completion of the 12-file manual review with active review timings.
4. Jellyfin nonempty sampling cell count `k` (not assumed to be 4; Jellyfin not inspected in
   Stage 5).
5. Explicit protocol approval / freeze (mandatory; not automatic).

## 11. Manual review instructions

- Blank Table C9 forms are generated by `analysis/prepare_pilot_review.py`; the three mutually
  exclusive groups, deterministic ordinal ordering, at-most-four-per-group (max 12), no
  duplicates, and strictly blank forms are verified by tests.
- Full instructions (opening files, identifying reads/explicit writes/tracked modifications/
  unsupported operations, recording ambiguous cases and negative files, recording active times,
  validating forms, calculating workload) are in **`docs/how-to-complete-pilot-review.md`**,
  with synthetic worked examples. No actual human review forms were filled and no manual
  validation results were fabricated.

## 12. Exact Windows execution commands

```powershell
# Build and test the C# solution
dotnet restore PersistenceGraph.sln
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release

# Python test suite (use the project venv)
analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests -v

# Protocol verification (fingerprint)
analysis\.venv\Scripts\python.exe -m analysis.verify_protocol

# Synthetic pipeline (fresh timestamped dir + fresh-process replay)
powershell -ExecutionPolicy Bypass -File scripts\run-synthetic.ps1

# Corrected pilot diagnostics on the existing run (does not recompile/re-cluster)
powershell -ExecutionPolicy Bypass -File scripts\analyze-pilot-results.ps1 -RunId "20261228_100816"

# Synthetic discrepancy audit (stable evidence)
powershell -ExecutionPolicy Bypass -File scripts\compare-synthetic-runs.ps1 `
    -FirstRunDir "artifacts\manual\20261228_082541" `
    -SecondRunDir "artifacts\manual\20261228_094613"
```

## 13. Remaining blockers before Stage 6

- Researcher decision on metadata-only configuration expressions in G0.
- Local Windows green run of C# (61 tests) and Python (158 tests) after this branch.
- Local pilot execution and regenerated corrected diagnostics into a timestamped directory.
- Completion of the 12-file manual review with recorded active review durations.
- Jellyfin nonempty cell count `k`.
- Explicit researcher protocol approval / freeze.

Stage 6 begins only after these are resolved and the protocol is frozen.

## 14. Closure addendum — startup-seeding fix and verified pilot of record (2026-12-28)

This addendum supersedes the execution-status items in §13 where noted. All
numbers below are researcher-verified Windows terminal results (exact values,
not invented); the sandbox re-ran only the Python suite and protocol
verification for the docs-only closure change.

**Startup-seeding exclusion (PR #8, merge `b84a696`).** The approved
`startupSeeding` exclusion is now enforced in `ProductionClassScanner.
IsExcluded` (any declaration in a file named exactly `Program.cs`/`Startup.cs`,
case-insensitive; class names alone never exclude). The pilot-inventory
generator's refusal is retained unchanged as stale-artifact protection and was
verified against the pre-fix run `20261228_100816`. PR #9 (merge `8397f46`)
forwarded the scoped `-DisableNuGetAudit` restore exception through
`run-pilot.ps1`; no `protocol/*.json` changed in either PR.

**Verified totals (researcher Windows terminal):**

- `dotnet test PersistenceGraph.sln -c Release` → **63/63 passed** (0 failed, 0 skipped).
- Python `unittest discover -s analysis/tests` → **224/224 OK** (0 skipped).
- `python -m analysis.verify_protocol` → valid; fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` unchanged.

**Fresh pilot of record — run `20261228_122615`** (pinned commit `91c8ef24…`):
875 classes, 2632 call sites, 0 compile errors, 4 contexts, 20 entities,
36 operations (19 reads / 17 writesA / 0 writesB), writers E/T 16/16,
invariants 10/10, G2–G4 unavailable (zero-total Q layer), Leiden 70 runs =
30 success / 40 unavailable / 0 failure, fresh-process replay passed.
Inventory: 826 eligible files; groups available 32/1/793, selected 4/1/4.
Review package generated (forms strictly blank) and `verify-pilot.ps1`
reported "Pilot verification passed." Run-directory bookkeeping for all five
runs (`100549`, `100816`, `122246`, `122615`, `122712`) is recorded as a run
registry in `PROGRESS.md`; nothing was deleted.

**Remaining before Stage 6:** human manual review of the 9 selected files
with recorded timings; protocol freeze decisions — 0.5.1-draft approval,
the G0 metadata-only question, and the Group 2 observation (exactly one
Group 2-eligible production file under the approved rule; a fact for freeze
review, not a proposed rule change — see `docs/protocol-readiness.md`).
