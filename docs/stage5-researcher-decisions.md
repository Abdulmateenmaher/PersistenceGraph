# Stage 5 Researcher Decisions

**D1 through D7 are PENDING. Human validation is DEFERRED.**

This document records each **researcher-only** decision, with the supporting
evidence, a recommendation, and the consequences of each choice. These decisions are
**not** made automatically by any tool or agent. Each requires explicit researcher
approval before the protocol can be frozen.

---

## D1. G0 metadata-only structural references

**Question.** Do EF Core metadata-only configuration expressions such as
`Ignore(c => c.ScratchNote)` count as structural call sites in the `S` layer (`G0`)?

**Evidence.**
- The synthetic extraction discrepancy (79 vs 82 structural sites; 16 vs 17 pairs;
  28 vs 29 combined pairs) is explained at the code-review level by property-access
  sites (`customer.ScratchNote` / `customer.TransientLabel`) and the
  `Ignore(c => c.ScratchNote)` metadata-only expression (1 unresolved `externalTarget`
  invoke + 1 resolved `propget`). See `docs/synthetic-extraction-audit.md`.
- The current extractor records metadata-only expressions as structural references; the
  implementation includes them in `G0`. Confirm the intended scope with the researcher.

**Options.**
- **A. Keep the current definition** (metadata-only expressions stay in `G0`).
- **B. Exclude metadata-only expressions** from `G0`.

**Recommendation.** Option A — preserve the current definition. Proposal section 4.6 covers accessor calls but leaves metadata-only expression trees open to interpretation. Changing the current implementation is a methodological change
that would require a protocol-change-log entry and a new fingerprint. The choice must
**not** be driven by favorable empirical results.

**Consequences.**
- Option A: no protocol change; fingerprint `72df430c…` unchanged.
- Option B: a methodological change; requires a new fingerprint and updated docs/tests.

**Current status**  `PENDING_RESEARCHER`

---

## D2. Attach / AttachRange correction approval

**Question.** Approve the 0.5.1-draft correction that removes `Attach`/`AttachRange`
from `explicit_writes` (Proposal Table C6: "Attach or AttachRange alone supplies no
write").

**Evidence.**
- `protocol/extraction-signatures.json` now records the `attach_note` and no longer lists
  `Attach`/`AttachRange` as explicit writes.
- The extractor already treats `Attach` alone as a non-write
  (`tests/Fixtures/EfCore/EfCore.App/OrderWriter.cs`).
- The correction is documented in `protocol/protocol-change-log.md`; the annotation guide
  and `docs/how-to-complete-pilot-review.md` were corrected to match.
- Fingerprint updated to `72df430c…` (was `47c5eb00…`).

**Recommendation.** Approve. The correction aligns the protocol, extractor, fixtures,
tests and documentation with the approved proposal.

**Consequences.** No extractor semantics change; only the machine-readable protocol
signature and documentation are aligned.

**Current status**  `PENDING_RESEARCHER`

---

## D3. Group 2 observation (single eligible file)

**Question.** Confirm that exactly one eligible production file in Group 2 is a legitimate
dataset characteristic rather than a classification defect.

**Evidence.**
- Applying the approved Repository/Service classification rule exactly yields **one**
  eligible Group 2 file (available G1/G2/G3 = 32/1/793; selected 4/1/4 = 9 files) for the
  pilot of record `20261228_122615`.
- MyMeetings uses command handlers + Dapper queries rather than repository classes, which
  is consistent with a single repository/service file. Recorded in
  `docs/protocol-readiness.md`.

**Recommendation.** Accept as a dataset characteristic. Do **not** alter the sampling
distribution to obtain twelve files.

**Consequences.** No methodology change; the shortfall is recorded explicitly.

**Current status**  `PENDING_RESEARCHER`

---

## D4. Jellyfin nonempty sampling cell count `k`

**Question.** Determine the number of nonempty independent Jellyfin sampling cells `k`
used by the Table C9 workload formula `cap = min(15, floor(B / (k * m)))`.

**Evidence.**
- `k` depends on formal Jellyfin extraction predictions, which are **out of scope for
  Stage 5** (`protocol/case-manifest.json`: formal cases are `LOCKED_OUT_OF_SCOPE_FOR_STAGE_5`).
- `k` cannot be computed from any existing, authorized Stage 5 inventory; it is a
  **data-dependent quantity** determined during Stage 6.

**Recommendation.** Review the rule separately from its future inputs. Table C9 calls for actual available minutes, a usable pilot median and observed nonempty cells. Defer the observed count to authorized evaluation. Do not assume
`k = 4`. Provide explicitly labelled hypothetical sensitivity calculations for
`k = 1..4`, separated from actual results.

**Consequences.** The k-independent timing statistics (median, count, min/max, total
minutes) are computable immediately; the final cap remains pending `k`.

**Current status**  `PENDING_RESEARCHER`

---

## D5. Protocol approval and freeze

**Question.** Should the draft remain in effect pending completion of validation?

**Evidence.**
- `protocol/research-protocol.json` status is `DRAFT — RESEARCHER REVIEW REQUIRED`;
  `researcher_approval.approved` is `false`.
- `protocol/protocol-freeze-checklist.md` lists the required verification steps.
- The protocol fingerprint is `72df430c…` and validates.

**Recommendation.** The researcher must resolve D1 through D4, D6 and D7 and complete the freeze checklist before explicitly approving the protocol. **No automatic approval or freeze** is performed by any tool.

**Consequences.** Freezing is a researcher action; Stage 6 begins only after it.

**Current status**  `PENDING_RESEARCHER`

---

## D6. Protocol version-label discrepancy (documentation only)

**Question.** `research-protocol.json` records `protocol_version: 0.5.0-draft`, while the
change log and `AGENTS.md` describe the applied Attach correction as `0.5.1-draft`.

**Evidence.** The SHA-256 fingerprint `72df430c…` is the authoritative identity and is
consistent everywhere. The `protocol_version` string was not bumped when the
`extraction-signatures.json` correction was applied.

**Recommendation.** Treat the fingerprint as authoritative. If the researcher wishes the
version string to match the change log, that is a metadata-only edit — but it **changes
the fingerprint** and would require updating every recorded fingerprint reference. To
preserve reproducibility, this session did **not** modify the protocol JSON. The
researcher may either (a) accept the fingerprint as the identity and leave the string, or
(b) bump the string and regenerate/re-record the fingerprint everywhere.

**Current status**  `PENDING_RESEARCHER`

---

## D7. Reconciliation matching rules approval

**Question.** Approve the matching rule used to compare completed human annotations with
automated extraction evidence.

**Evidence.** The pilot comparator uses selected path, family and line with a configurable tolerance. D7 concerns the pilot only. Section 4.9 of the accepted proposal (page 21) requires formal site agreement on file, span, class, context, entity and operation. The pilot comparator cannot establish formal site accuracy.

**Implementation audit.** Previously, greedy matching could consume an exact candidate on an earlier nearby row, match without line evidence and settle ties by input order. The corrected comparator reserves exact pairs across the file, rejects duplicate automated IDs, leaves missing lines unmatched and stops on competing candidates. The CLI requires explicit approval before comparing. An archive inside the output directory previously caused the report writer to reject its own output. The archive now sits beside the reports.

**Recommendation.** Use a zero-line tolerance for the primary comparison. Investigate unmatched rows within three lines only when source inspection can establish that both references concern the same multiline statement. Preserve all original records and document any adjudication separately. The configurable three-line comparison is an alternative that may pair unrelated adjacent calls. It cannot infer statement identity.

**Current status**  `PENDING_RESEARCHER`

## Decision register for 29 December 2026

All seven decisions are pending under the latest researcher instruction. The earlier decision record is preserved for historical traceability and no longer authorizes any action. The options below remain recommendations. The protocol remains draft.

| Decision | Evidence | Recommendation | Alternative | Research consequence | Approval |
|---|---|---|---|---|---|
| D1 Static references | Comparing caller, target, file, member and kind across two synthetic runs found two property setters and one configuration getter. | Retain metadata in G0 and describe it as static coupling. | Exclude configuration expressions by a documented rule. | Exclusion changes the structural baseline and requires renewed verification. | Researcher |
| D2 Attach | Both method names are absent from WriteAMethods and protocol explicit writes. The AttachOnly fixture passed. | Accept the correction. | Defer for proposal verification. | Neither API alone establishes a write. | Researcher |
| D3 Sample | The inventory flags reproduce 32, 1 and 793 eligible files. Ordinal selection gives 4, 1 and 4. | Keep nine without backfill. | Audit eligibility again if contrary evidence appears. | Group 2 has only one observation. | Researcher |
| D4 Budget | Table C9 provides 900 minutes and limits of 15 per cell and 60 total. | Approve the rule now and observe k during authorized Stage 6 extraction. | Defer approval. | The observed cap remains pending. | Researcher |
| D5 Freeze | Human validation is incomplete and approval is false. | Retain the draft until all gates are documented. | Obtain an additional independent review if required. | Stage 6 remains blocked. | Researcher and any required supervisor approval |
| D6 Version | The seven-JSON hash identifies 0.5.0-draft metadata with the 0.5.1-draft correction. | Keep the hash and document both labels. | Authorize a version bump and record a successor hash. | Preserve earlier hashes and their run associations. | Researcher |
| D7 Matching | Exact matches, competing candidates, duplicate IDs and absent lines have regression coverage. | Match unique file, category and line exactly. Investigate nearby multiline cases manually. | Approve a three-line tolerance for unique pairs. | Wider tolerance can increase incidental matches. | Researcher before comparison |
