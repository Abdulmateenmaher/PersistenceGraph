# Stage 5 Final Report — PersistenceGraph

**Research title:** *A Persistence-Aware Weighted Graph Framework for Microservice
Boundary Identification in .NET Monolithic Applications*

**Scope of this document:** completion of the remaining, technically automatable
Stage 5 engineering work (Stage 5D follow-up and the Stage 5-final phases). This
document separates **engineering** from **research validation** and never conflates
them. It contains no fabricated research evidence, human annotations or timings.

---

## 1. Research purpose

The framework extracts structural and EF Core persistence relationships from a .NET
monolith, builds weighted layers (`S`, `P`, `Q`), normalizes them into configurations
`G0`–`G4`, and partitions the graphs with Leiden to study microservice boundary
identification. Stage 5 is a **development and feasibility pilot** on a pinned
MyMeetings checkout; it is explicitly **not** a formal experimental evaluation.

## 2. Pilot case and pinned version

| Item | Value |
|---|---|
| Pilot case | MyMeetings (`kgrzybek/modular-monolith-with-ddd`) |
| Pinned commit | `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8` |
| Build project | `src/API/CompanyName.MyMeetings.API/CompanyName.MyMeetings.API.csproj` |
| Official pilot run ID | `20261228_122615` |
| Role | development_and_feasibility_pilot (not for formal evaluation) |

## 3. Execution environment

This engineering session ran in a Linux sandbox (no .NET SDK, no Windows artifacts).
Python verification used CPython 3.11.2 with pinned `igraph==0.11.9` (C library
0.10.16) in an isolated venv outside the repository. The protocol record must still be
produced on the researcher's Windows environment (CPython 3.12, .NET 10 SDK) — see
`docs/stage5-local-completion-guide.md`. C# could not be compiled or tested in this
session; no C# source was modified.

## 4. Internal gap assessment (Phase A)

**Completed functionality (already present and reused):**

- Roslyn structural extraction (Stage 1), EF Core persistence extraction (Stage 2),
  weighted graph construction with invariants (Stage 3), Leiden partitioning (Stage 4).
- Pilot pipeline orchestration, acquisition/build verification, extraction, graphs,
  partitioning, fresh-process reproducibility replay.
- Pilot diagnostics (Stage 5B), writer-inventory reconstruction, header-based CSV parsing.
- Deterministic pilot inventory generation (Stage 5C), sampling, blank review package.
- Table C9 workload calculator, protocol validation and fingerprinting.

**Missing functionality discovered and implemented in this session:**

1. **Manual review form validator** — no component validated `pilot-review-form.csv`
   (required files represented, multiple rows per file, unknown IDs, contradictory
   decisions, negative files, evidence per category, uncertainty preservation).
2. **Timing form validator** — only a minimal duration parse existed; missing exactly-one
   row per file, timestamp validation, pause validation, active-duration consistency,
   operation-count and negative-indicator cross-checks, zero-duration handling.
3. **Validation modes** — no `StructureOnly` / `Completed` mode separation.
4. **Review timer** — no timer script or state machine (start/pause/resume/finish/recovery).
5. **Guided local review workflow** — no single beginner-friendly entry point.
6. **Reconciliation** — no mechanism to compare completed human annotations with
   automated extraction evidence.
7. **Stage 5 readiness checker** — no consolidated completion checker or report.
8. **`Validate-PilotReviewCsvs.ps1`** — missing wrapper.
9. **Disclosure template** — no reproducible AI-assistance / repeat-review disclosure.

**Defects corrected:**

- `scripts/verify-manual-review.ps1` claimed to validate the forms but only ran the
  workload calculator on the timing CSV. It now delegates to the real validator.
- The validator's identity check did not report a group mismatch when the path also
  mismatched (early return). Fixed to check path and group independently.

**Inconsistent documentation:**

- `research-protocol.json` records `protocol_version: 0.5.0-draft` while the change log
  and `AGENTS.md` describe the applied correction as `0.5.1-draft`. The SHA-256
  fingerprint (`72df430c…`) is the authoritative protocol identity and is unchanged.
  The version-label discrepancy is recorded for the researcher; the protocol JSON was
  **not** modified, so the fingerprint and all reproducibility claims are preserved.

**Research integrity / reproducibility risks:**

- The manual review of record must be a genuine, timed, repeat human review. No original
  observations or durations exist; none were reconstructed or fabricated.
- Reconciliation matching criteria are not fully specified by the protocol; consequential
  metrics are gated behind explicit researcher approval.

**Remaining human decisions:** G0 metadata-only expressions, Attach correction approval,
Group 2 observation, Jellyfin cell count `k`, protocol approval and freeze.

## 5. Extraction results (researcher-reported, not reproduced here)

The following are the **historical, researcher-verified** results for the official pilot
run `20261228_122615`. They were **not** reproduced in this sandbox (no .NET SDK, no
Windows artifacts) and are reported as historical evidence only.

- Production classes: 875; structural call sites: 2632; 0 compile errors.
- 4 contexts, 20 entities, 36 operations (19 reads / 17 WriteA / 0 WriteB).
- Rule E / Rule T writer relationships: 16 / 16.
- Mathematical invariants: 10/10 passed.
- Leiden: 70 runs = 30 success / 40 unavailable / 0 failure (zero-total Q layer).
- Within-run fresh-process replay passed; cross-run comparison against
  `20261228_122712` passed (11/11 SHA-256 hashes identical).

## 6. Graph availability

With zero shared-write relationships the raw `Q` layer has zero total weight, so `G2`,
`G3`, `G4` and the `E-G2` replay are marked **unavailable**. Weights were **not**
redistributed to force these variants to run.

## 7. Reproducibility evidence

- Protocol fingerprint: `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
  (0.5.1-draft Attach correction; `python -m analysis.verify_protocol` → `valid: true`).
- Fresh-process replay and cross-run byte-identity are researcher-reported for
  `20261228_122615` / `20261228_122712`.

## 8. Sampling design

Strict precedence `Group 1 > Group 2 > Group 3`, stable ordinal path order, up to four
files per group, maximum twelve, no duplicates, no cross-group backfill, no randomness.
For the pilot of record: 826 eligible files; available 32/1/793; selected 4/1/4 = **9
files** (Group 2 shortfall is a dataset characteristic, not a defect — see
`docs/protocol-readiness.md`).

## 9. Human review status

The nine selected files have not yet been reviewed with recorded timings in this
engineering session. The original review was not timed and its observations were not
recorded; preliminary AI-assisted observations were previously viewed. A documented
**repeat human review** is required and must not be described as blind. The guided
workflow (`scripts/Complete-Stage5.ps1 -Mode Guided`) supports this without any AI
classification of the source files.

## 10. Workload status

The k-independent timing statistics can be computed once timings exist. The final sample
cap remains **pending** the Jellyfin nonempty cell count `k` (a Stage 6, data-dependent
quantity; `k` is not assumed to be 4). Hypothetical sensitivity calculations for
`k = 1..4` are provided separately and clearly labelled as hypothetical.

## 11. Known limitations

- Tracked-write (Category B) detection is single-method CFG scope (see
  `docs/tracked-write-limitations.md`).
- The pilot is a small, deterministically selected feasibility sample; it does not
  support broad extractor-accuracy claims.
- The web environment could not access the local Windows pilot artifacts; all
  artifact-dependent checks are reported as `PENDING_LOCAL_EXECUTION`.

## 12. Prior AI exposure

The researcher previously read all nine selected source files and previously viewed
AI-assisted file-specific observations. This is disclosed in the disclosure template
(`docs/stage5-review-disclosure-template.md`) and must accompany the recorded review.

## 13. Unresolved methodological questions

- Whether metadata-only EF Core configuration expressions (e.g. `Ignore(c => c.ScratchNote)`)
  belong in `G0` (see `docs/synthetic-extraction-audit.md`).
- Indirect saves through abstractions that raise unresolved methodological questions are
  documented and preserved for researcher adjudication; extractor semantics were not
  silently changed.

## 14. Threats to validity

- Prior familiarity and AI exposure may influence review speed and decisions.
- The repeat review is not blind.
- Supervisor acceptance of the workload interpretation remains a researcher responsibility.
- C# was not compiled in this session; C# correctness relies on the researcher's green run.

## 15. Stage 5 readiness

See `stage5-readiness.md` (generated by `scripts/Complete-Stage5.ps1 -Mode Readiness`).
Engineering readiness is complete; human-validation and protocol readiness remain pending
researcher actions. Stage 5 is **not** reported as fully complete while required research
evidence or approvals are missing.

## 16. Remaining human responsibilities

1. Complete the timed manual review of the 9 selected files (guided workflow).
2. Record the AI-assistance / repeat-review disclosure.
3. Decide the G0 metadata-only question.
4. Approve the 0.5.1-draft Attach correction.
5. Review the Group 2 observation.
6. Determine the Jellyfin nonempty cell count `k` (Stage 6 dependency).
7. Run reconciliation after the review is validated and preserved.
8. Explicitly approve and freeze the protocol.

## 17. Boundaries honoured

No Stage 6 execution; no Todo/Jellyfin analysis; no formal 140 experimental runs; no
fabricated evidence or human labels; no changes to approved mathematical formulas,
normalization, partitioning or sampling; no protocol approval or freeze; no modification
of previously merged branches.
