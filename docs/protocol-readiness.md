# Protocol Readiness Report (Stage 5C)

The [integrated readiness record](stage6-readiness.md) supersedes the historical execution checklist below. D1–D7 remain pending and human validation remains deferred.

**Status: `DRAFT — RESEARCHER REVIEW REQUIRED`**
**Fingerprint: `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`**
(recomputed 2026-12-28 after the 0.5.1-draft Attach/AttachRange signature
correction in `extraction-signatures.json`; previous fingerprint
`47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`; see
`protocol/protocol-change-log.md`)

This report records the Stage 5C verification of the research protocol and its
readiness for researcher-controlled finalization. The protocol is **not**
approved and is **not** frozen automatically. Researcher approval is mandatory.

## Fingerprint verification

- Mechanism: `analysis/persistence_graph/protocol.py` → `compute_protocol_fingerprint`
  (deterministic SHA-256 over the seven required protocol JSON files, sorted keys,
  filename-prefixed).
- Command: `python -m analysis.verify_protocol` (or `scripts\verify-protocol.ps1`).
- Result: `valid: true`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` (0.5.1-draft,
  Attach/AttachRange correction; the original 0.5.0-draft fingerprint was
  `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`).
- **Stage 5C changed no configuration value.** A later 0.5.1-draft correction
  (`Attach`/`AttachRange` removed from `explicit_writes`) regenerated the
  fingerprint; the exact difference and reason are documented in
  `protocol/protocol-change-log.md`, as required below.
- **No protocol configuration value was changed in Stage 5C.** The fingerprint is unchanged
  because the configuration is consistent; it was not altered merely to preserve the old value.
  If any configuration legitimately changes in future, a new fingerprint must be generated and
  the exact differences and reasons documented in `protocol/protocol-change-log.md`.

## Readiness table

| Requirement | Current status | Supporting evidence | Outstanding action | Responsible | Classification |
|---|---|---|---|---|---|
| Structural dependency definitions (S layer) | Implemented | Stage 1 Roslyn extractor + Stage 3 graph construction | None | Researcher | Non-blocking |
| Context and entity identities | Implemented | `entities.jsonl` schema; `EntityId`/`ContextId` validation in `pilot_diagnostics.py` | None | Researcher | Non-blocking |
| Read/write extraction rules (Rule E/T) | Implemented | Rule E/T inventories in `accesses-*.csv` / `writers-*.csv` | None | Researcher | Non-blocking |
| Supported signatures | Documented (`Attach`/`AttachRange` corrected 2026-12-28) | `protocol/extraction-signatures.json` (Table C6; `attach_note` records that Attach alone supplies no write) | Researcher review of the 0.5.1-draft change | Researcher | Non-blocking |
| Graph formulas (G0–G4) | Implemented | `protocol/graph-configurations.json`; `layers.py`/`build_graphs.py` | None | Researcher | Non-blocking |
| Edge tolerances | Implemented | `edge-differences.csv` at 1e-13 / 1e-12 / 1e-11 | None | Researcher | Non-blocking |
| Leiden settings | Implemented | `leiden.py` constants match `protocol/research-protocol.json` | None | Researcher | Non-blocking |
| Sampling rules (Table C9) | Implemented | `pilot_review.py` + `protocol/sampling-policy.json` | None | Researcher | Non-blocking |
| Manual review guidelines | Draft | `docs/how-to-complete-pilot-review.md`, `docs/manual-review-guide.md` | Researcher review | Researcher | Non-blocking |
| Reproducibility procedures | Implemented | fresh-process replay in `partition_pipeline.py`; Cross-run reproducibility: two independent full-pipeline executions (20261228_122615 / 20261228_122712) produced byte-identical research artifacts (researcher machine, 2026-12-28), in addition to the within-run fresh-process replay | None | Researcher | Non-blocking |
| CSV diagnostics schema compatibility | **Fixed (Stage 5C)** | header-based reader sharing `inputs.read_csv_rows`; 31 regression tests | None | Researcher | Non-blocking |
| Shared-write (Q) layer verification | Independently reconstructed | `writer_inventory_verification` in diagnostics | None | Researcher | Non-blocking |
| Tracked-write (Category B) coverage | Documented limitation | `docs/tracked-write-limitations.md` | Researcher review | Researcher | Non-blocking |
| Synthetic extraction discrepancy | Investigated | `docs/synthetic-extraction-audit.md` | Researcher decision (see below) | Researcher | Non-blocking |
| Security / dependency records | Preserved | `scripts/build-pilot.ps1` `-DisableNuGetAudit` is opt-in and scoped; NU1902 (IdentityServer4 4.1.2) preserved | None | Researcher | Non-blocking |
| **Protocol approval / freeze** | **PENDING** | researcher sign-off required | Researcher approval mandatory | Researcher | **Blocking** |

## Verified pilot observation — Table C9 Group 2 (2026-12-28)

Recorded from the post-fix pilot run `20261228_122615` (pinned MyMeetings
commit `91c8ef24…`, researcher-verified): applying the approved
Repository/Service classification rule exactly as specified yields
**exactly one** eligible production file in Group 2 (available G1/G2/G3 =
32/1/793; selected 4/1/4 = 9 files). This matches the application's
architecture, which uses command handlers + Dapper queries rather than
repository classes. This is a **fact for researcher review at protocol
freeze**, recorded so the shortfall is explicit — it is **not** a proposed
change to the Table C9 rule, the per-group limit, or the no-backfill
selection policy.

## Outstanding researcher decisions

1. **Synthetic discrepancy (metadata-only configuration expressions).** Decide whether
   `Ignore(c => c.ScratchNote)`-style EF Core metadata-only expressions belong in G0. The
   current approved definition includes them. Excluding them is a methodological change
   requiring approval and a protocol-change-log entry plus a new fingerprint. See
   `docs/synthetic-extraction-audit.md`.
2. **Local Windows pilot execution — completed 2026-12-28.** Fresh post-fix run
   `20261228_122615` (pilot of record) completed build, extraction, graph construction,
   Leiden partitioning, reproducibility replay, inventory generation and pilot
   verification on the researcher machine; see "Verified pilot observation" above and
   `PROGRESS.md`.
3. **Manual review.** Complete review of the 9 selected pilot files from run
   `20261228_122615` and record active review durations (see
   `docs/how-to-complete-pilot-review.md`); Group 2 has only 1 available file (see above).
4. **Jellyfin cell count `k`.** Confirm the nonempty independent sampling cell count before
   finalizing the independent sample cap. Do not assume `k = 4`; Jellyfin is not inspected in
   Stage 5.
5. **Protocol freeze.** After the above, complete `protocol/protocol-freeze-checklist.md` and
   approve the protocol explicitly. Do not freeze automatically.

## Boundaries honoured

- Stage 6 not started.
- Todo and Jellyfin not analyzed.
- No formal research experiments executed.
- No research evidence fabricated.
- No human manual review completed.
- Approved mathematical formulas unchanged.
- Protocol not approved or frozen automatically.
