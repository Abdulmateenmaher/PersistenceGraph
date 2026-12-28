# Pull Request Description — Stage 5C

## Title
Stage 5C: fix pilot CSV schema parsing, verify writer inventory / Q layer, and prepare protocol readiness

## Summary
Completes the remaining Stage 5 corrections, strengthens research-evidence
integrity, and prepares the framework for researcher-controlled protocol
finalization. **No Stage 6 work; no mathematical formula changes; the protocol
remains `DRAFT — RESEARCHER REVIEW REQUIRED`.**

## Key changes
- **CSV schema fix (critical).** `pilot_diagnostics.py` previously read the
  access/writer exports positionally as two-column files. The actual C# exporter
  writes `accesses-*.csv: Rule,ClassId,ContextId,EntityId` and
  `writers-*.csv: Rule,ContextId,EntityId,WriterClassId,SupportingOperationIds`.
  Added a single authoritative header-based reader (`inputs.read_csv_rows`,
  BOM/CRLF/quoted-safe, duplicate-header and malformed-row rejection) shared by
  Stage 3 and the diagnostics, and rewrote the diagnostics to resolve columns by
  verified header name with full validation (rule consistency, empty
  identifiers, unknown contexts/entities, invalid operation references,
  duplicate/inconsistent relationships). The export schema itself is unchanged.
- **Writer-inventory verification.** Independently reconstructs writer
  relationships from `operations.jsonl` and cross-checks the CSVs, reporting the
  10 required metrics and the raw Q-layer total weight. A zero-weight Q layer
  leaves G2/G3/G4/E-G2 **unavailable** (no redistribution, no zero-valued
  substitutes) and is documented as an extraction observation, not proof of
  architectural data independence.
- **Reports.** Diagnostics now emit `pilot-execution-summary.md`,
  `protocol-readiness-checklist.md`, and `diagnostic-manifest.json` (source
  SHA-256 hashes + tool version), alongside the existing inventories.
- **Manual review / workload.** Added `docs/how-to-complete-pilot-review.md`
  (synthetic examples only) and boundary tests for Table C9 group precedence
  (4/group, max 12) and the workload formula (`k != 4`, cap boundaries,
  incomplete reviews, pauses excluded).
- **Evidence audits.** `docs/synthetic-extraction-audit.md` (79→82 discrepancy
  explained via stable evidence; recommendation to preserve the current G0
  definition) and `docs/tracked-write-limitations.md` (Category B scope limits).
- **Protocol readiness.** Fingerprint verified unchanged
  (`47c5eb00…be18`); no protocol value changed. `docs/protocol-readiness.md` and
  `docs/dependency-security-record.md` added.

## Tests
- Python: **158 tests, OK (1 skipped** — dotnet e2e, no SDK in sandbox).
  Previously 121; +37 new Stage 5C tests. Baseline coverage not decreased.
- C#: **not executed in this sandbox** (no .NET SDK). Exact local commands are in
  `docs/stage5c-final-report.md` §12. The researcher-reported baseline is 61 C#
  tests; no C# was modified in this PR.

## Outstanding (researcher)
- Decision on whether metadata-only EF Core configuration expressions belong in G0.
- Local Windows pilot execution + regenerated corrected diagnostics.
- 12-file manual review with active timings.
- Jellyfin nonempty cell count `k`.
- Explicit protocol approval / freeze (mandatory; not automatic).

## Boundaries honoured
No Stage 6; no Todo/Jellyfin analysis; no formal experiments; no fabricated
evidence; no human manual review; no formula changes; no protocol approval/freeze;
no direct merge to `main`.
