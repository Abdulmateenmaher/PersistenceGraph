# Stage 8 execution plan (gated — do not execute yet)

Formal empirical execution stays **disabled**. This plan describes the only
authorized path from today's state to the 140 formal attempts, so a future
session can implement the missing adapter without redesigning evidence flow.
Nothing here authorizes acquisition, builds, sampling or scoring of Todo or
Jellyfin today.

## Gate prerequisites (all required, in order)

1. **Stage 5 human validation completed by the researcher** — pilot review
   finished (files 3–9), forms validated, timing limitations recorded,
   AI-assistance disclosure finalized, workload decision taken (D4 input).
   The paused timer/annotations are resumed only on explicit researcher
   instruction.
2. **Decisions D1–D7 resolved and recorded** in
   `docs/stage5-researcher-decisions.md`, including the matching policy (D7),
   percentile interpolation convention and reviewer presentation seed.
3. **Protocol approved and frozen (D5)** — status leaves DRAFT, approval
   record bound, fingerprint recomputed and recorded; D6 version-string
   discrepancy reconciled. The fingerprint must then match the value the
   scoring gate expects.
4. **Separate formal authorization** — freeze alone does not authorize
   execution; the researcher issues explicit authorization for Stage 8.
5. **Trusted evidence adapters** — a future, separately reviewed adapter must
   check (2)–(4) plus source revisions and snapshot hashes before enabling
   scoring. Today's code deliberately has **no enabling switch**; building
   the adapter is future authorized work, reviewed like this audit.

## Formal case prerequisites (per case: Todo `A`, Jellyfin `B`)

- Source pinned to the Table C4 commits; provenance, licence and dependency
  locks archived outside Git.
- Build scope verified with the pinned .NET SDK (10.0.x); compiled-document
  evidence sidecar generated (Stage 6 `stage6_evidence` path).
- Eligibility frame frozen: production classes, EF-eligible files, handlers
  for the Todo census; keyword/prediction classification for Jellyfin cells.
- Known development examples inventoried and excluded from independent
  samples (recorded in the sampling manifest).

## Execution sequence

1. **Freeze inputs** — extraction outputs + compiled evidence hashed;
   predictions locked (`review_lock.seal`) before any annotation.
2. **Draw independent evidence** — Todo census or Jellyfin four-cell sample
   per approved caps (D4); selection manifest archived with inclusion
   probabilities; blinded reviewer packages generated.
3. **Human annotation** — independent review, second review where required by
   the protocol, separate adjudication records; timers and disclosures kept
   per Stage 5/6 workflow. No synthetic substitution.
4. **Freeze references** — architectural module labels locked against stable
   class identities (ambiguous/unassigned preserved); G0 connectivity groups
   frozen per rule. Labels never enter graph construction or tuning.
5. **Dry-run ledger check** — `experiment_plan` validates all 140 run IDs
   (Table C11 format, e.g. `A01-SG0-01`): per case, shared G0 + Rule T
   G1–G4 + Rule E G1/G2, × seeds 1–10 = 70 per case.
6. **Execute attempts** — extraction → layers → Leiden per run ID. Failures
   and unavailable configurations stay in the ledger with reasons; retries
   use new attempt numbers (`-02`, …) and the first successful attempt per
   (case, seed, rule, graph) is the scored one.
7. **Score** (authorized adapter only) — site matching under the approved D7
   policy, design-weighted estimates, writer/pair/set recovery, fixed and
   rebuilt comparisons, robustness, 1,000-shuffle controls on primary
   partitions (G0/G1/G2), paired descriptive statistics.
8. **Verify** — `validate` every evidence package; fresh-process replay must
   reproduce hash trees byte-identically (modulo volatile metadata fields
   excluded by design). Discrepancies stop reporting until reconciled.
9. **Collect** — stage summary (JSON + Markdown + CSV views mirroring the
   Stage 7 schemas) handed to Stage 9 with run-ID traceability.

## Evidence directory structure (outside Git)

```
<research-artifacts>/stage8/
  <case>-<source-revision>/
    inputs/            locked extraction, frame, sample, annotations, labels
      lock.json
    runs/<run-id>/     per-attempt outputs (graphs, partitions, diagnostics)
    scoring/           matched audits, estimates, recovery, controls
    evaluation-manifest.json   SHA-256 index (stage7 schema)
    stage8-summary.json / .md
```

Originals (annotations, locks) and derived results stay in separate trees,
as in the Stage 7 synthetic package (`inputs/` vs hashed payloads).

## Output schemas

Reuse the Stage 7 contract (see [stage7-metrics.md](stage7-metrics.md)):
`category-accuracy.csv`, `file-level-accuracy.csv`, `weighted-estimates.csv`,
`writer-recovery.csv`, `writer-pair-recovery.csv`, `writer-set-recovery.csv`,
`reviewer-agreement.csv`, `architectural-validity.csv`,
`fixed-partition-rescoring.csv`, `rebuilt-comparison.csv`,
`robustness-summary.csv`, `randomized-comparison.csv`,
`matched-seed-statistics.csv`, `evaluation-diagnostics.jsonl`,
`evaluation-manifest.json`, plus the formal ledger columns from
`experiment_plan.PLAN_COLUMNS` (run_id, case_code, seed, rule, graph,
attempt, status, …). Undefined metrics keep `status`/`reason` fields.

## Failure recovery

- Overwrite/linking refusal is absolute: reruns write to fresh directories.
- A crashed attempt leaves its directory untouched; resume = new attempt
  number into a new directory, ledger updated, never edited in place.
- Corrupt or partial packages fail `validate` and block scoring for that run
  until regenerated from locked inputs.
- Replay mismatch = stop, diagnose, re-issue; never patch hashes forward.

## Thesis table mapping (Appendix C)

| Thesis material | Source outputs |
|---|---|
| Experimental configurations (C1) | `experiment_plan.CONFIGURATION_MATRIX`, protocol Leiden config |
| Extraction categories/rules (C6) | Extractor inventories (Read/WriteA/WriteB/Unsupported/Unresolved) |
| Sampling design & inclusion (C9) | Sampling manifests, `weighted-estimates.csv` strata |
| Run ledger (C11) | Formal ledger (140 run IDs, honest statuses) |
| Accuracy results (RQ2) | category/file accuracy + weighted estimates |
| Boundary trade-offs (RQ1) | crossing rates, writer/reader separation, fixed vs rebuilt contrasts |
| Robustness (RQ3) | size controls, pair frequencies, omissions, stability, label agreement |

Exact table numbering follows the accepted proposal; this mapping is by
topic to avoid inventing assignments.

## Explicit non-goals until the gate opens

No acquisition or builds of Todo/Jellyfin, no sample draws, no annotation,
no Leiden runs on real cases, no empirical claims. Synthetic engineering
(compatibility, scale, failure rehearsal) may continue meanwhile.
