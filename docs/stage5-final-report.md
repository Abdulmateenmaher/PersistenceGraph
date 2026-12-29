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

Windows verification on 29 December 2026 used Windows PowerShell 5.1.26100.9818, Git 2.56.0.windows.2, Python 3.12.10, igraph 0.11.9 and .NET SDK 10.0.402. A separate local branch from `6451f01` used the existing analysis environment. The original repository was read-only in this session. The local copy retained the run identifier and source provenance. All 79 original files were copied byte-for-byte before generating any new reports.

Release compilation succeeded with 12 NU1900 warnings and no errors. The NuGet vulnerability feed was unreachable. VSTest failed to connect to both test hosts. Direct in-process execution through the installed xUnit runner passed all 19 core and 44 extractor tests. Python discovery passed 291 tests, including three Windows PowerShell runtime tests. See `docs/testing.md` for scope and limitations.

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

## 5. Archived evidence checked on Windows

The pinned source checkout was clean. The acquisition record and Release build summary match the expected commit. The archived build log reports zero warnings and errors with NuGet audit disabled. Preflight verified the twelve required artifacts. The following values were checked in stored outputs without repeating extraction, graph construction, clustering or selection.

- Production classes: 875; structural call sites: 2632; 0 compile errors.
- 4 contexts, 20 entities, 36 operations (19 reads / 17 WriteA / 0 WriteB).
- Rule E / Rule T writer relationships: 16 / 16.
- Mathematical invariants: 10/10 passed.
- Leiden: 70 runs = 30 success / 40 unavailable / 0 failure (zero-total Q layer).
- The primary and fresh-process membership files have equal SHA-256 digests.
- The checklist repository example contains three sites. Explicit writes at lines 23 and 54 support one writer relationship per rule. The read at line 28 does not contribute to writer deduplication.
- The archived synthetic EF Core fixture from `20261228_094613` reports 17 classes, 82 structural sites, 87 unresolved sites, three contexts and eight entities. Its 68 operations comprise 36 reads, 26 WriteA, one WriteB, four unresolved and one unsupported. Rules E and T have five and six writers respectively. All ten invariant records passed, all 70 ledger rows succeeded and membership replay hashes match.

## 6. Graph availability

With zero shared-write relationships the raw `Q` layer has zero total weight, so `G2`,
`G3`, `G4` and the `E-G2` replay are marked **unavailable**. Weights were **not**
redistributed to force these variants to run.

## 7. Reproducibility evidence

- Protocol fingerprint: `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
  (0.5.1-draft Attach correction; `python -m analysis.verify_protocol` → `valid: true`).
- Comparing run `20261228_122615` with `20261228_122712` by relative path reproduced 42 matching SHA-256 digests across 44 files. These include 14 extraction files, 23 graph files and five partition files. The two differing files are `run-ledger.csv` and `partition-diagnostics.jsonl`, which differ only in duration values for 62 of 70 rows each. This audit uses a broader set than the earlier 11-file comparison.
- The ten graph checks are recorded as passed. Conditional checks explicitly skipped calculations requiring unavailable layers. This does not establish numerical evaluation of the Q-dependent identity on MyMeetings.

## 8. Sampling design

Strict precedence `Group 1 > Group 2 > Group 3`, stable ordinal path order, up to four
files per group, maximum twelve, no duplicates, no cross-group backfill, no randomness.
For the pilot of record: 826 eligible files; available 32/1/793; selected 4/1/4 = **9
files**. The stored classification flags and the first four ordinal paths per group reproduce these counts and all nine selected identities. The researcher accepted this distribution under D3.

## 9. Human review status

The nine selected files have not yet been reviewed with recorded timings in this
engineering session. The original review was not timed and its observations were not
recorded; preliminary AI-assisted observations were previously viewed. A documented
**repeat human review** is required and must not be described as blind. The guided
workflow (`scripts/Complete-Stage5.ps1 -Mode Guided`) supports this without any AI
classification of the source files.

## 10. Workload status

At the readiness checkpoint, zero of nine files had a recorded decision or timing. The forms have nine missing durations, zero nonzero observations and zero measured zeros. Positive and negative totals, operation counts, total active minutes, minimum, maximum, mean and nonzero median `m` are unobserved. Reconciliation and accuracy metrics remain unavailable pending valid annotations, preservation and comparison under the approved D7 rule.

Table C9 specifies `min(15, floor(900 / (k * m)))` per nonempty cell and at most 60 files in total. The median excludes measured zeros. The observed number of nonempty cells depends on Stage 6. Even hypothetical numerical caps require measured `m`.

## 11. Known limitations

- Tracked-write (Category B) detection is single-method CFG scope (see
  `docs/tracked-write-limitations.md`).
- The pilot is a small, deterministically selected feasibility sample; it does not
  support broad extractor-accuracy claims.
- The exact accepted v3 proposal was unavailable for direct comparison. Confirm any disputed wording before freezing the protocol.

## 12. Prior AI exposure

The researcher previously read all nine selected source files and previously viewed
AI-assisted file-specific observations. This is disclosed in the disclosure template
(`docs/stage5-review-disclosure-template.md`) and must accompany the recorded review.

## 13. Methodological scope

- Metadata-only EF Core configuration expressions (e.g. `Ignore(c => c.ScratchNote)`)
  count as static references in `G0` under D1 (see `docs/synthetic-extraction-audit.md`).
- Indirect saves through abstractions that raise unresolved methodological questions are
  documented and preserved for researcher adjudication; extractor semantics were not
  silently changed.

## 14. Threats to validity

- Prior familiarity and AI exposure may influence review speed and decisions.
- The repeat review is not blind.
- Supervisor acceptance of the workload interpretation remains a researcher responsibility.
- Repeat timing may underestimate first-time effort. Its use for budgeting requires a documented determination.

## 15. Stage 5 readiness

See `stage5-readiness.md` (generated by `scripts/Complete-Stage5.ps1 -Mode Readiness`).
Engineering readiness is complete; human-validation and protocol readiness remain pending
researcher actions. Stage 5 is **not** reported as fully complete while required research
evidence or approvals are missing.

## 16. Researcher decisions and remaining validation

The researcher accepted the D1 through D7 recommendations on 29 December 2026. This retains static metadata references, the Attach correction and the nine-file selection. The budget rule remains in place with observed k deferred. The draft and existing fingerprint remain unchanged. Reconciliation uses exact one-to-one matches by file, category and line, with nearby multiline cases examined manually. The detailed record appears in `stage5-researcher-decisions.md`.

The outstanding steps are to complete and validate the timed repeat review, confirm the disclosure and any workload restrictions, preserve the original records, calculate workload, reconcile and investigate discrepancies. Record any required supervisor determination before submitting a separate freeze proposal. Stage 6 remains unauthorized.

## 17. Boundaries honoured

No Stage 6 execution; no Todo/Jellyfin analysis; no formal 140 experimental runs; no
fabricated evidence or human labels; no changes to approved mathematical formulas,
normalization, partitioning or sampling; no protocol approval or freeze; no modification
of previously merged branches.
