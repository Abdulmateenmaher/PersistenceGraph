# Experiment execution checklist (gated)

This checklist is the **only** authorized route from the current engineering
checkpoint to real Todo/Jellyfin execution. Every item must be completed in
order by the researcher or an explicitly authorized session. Today every
formal item is unchecked; do not run formal attempts.

## Phase A — Protect and complete Stage 5 human validation

- [ ] Record a read-only SHA-256 baseline of the protected review directory
      ([procedure](human-validation-resume-procedure.md)).
- [ ] Verify the current original protected state by read-only inspection;
      confirm any historically reported File 3 active duration (7m10s) has no
      unmeasured gap.
- [ ] Explicitly confirm resumption; run `Complete-Stage5.ps1 -Mode Guided`.
- [ ] Complete annotations for files 3–9 yourself; no automated classification,
      prefilled forms, fabricated observations or invented durations.
- [ ] Finalize the AI-assistance / repeat-review disclosure.
- [ ] Validate forms (`StructureOnly`, then `Completed`).
- [ ] Calculate workload median `m` and budget decision (D4 input).
- [ ] Approve D7 matching rules and run `reconcile-pilot-review.ps1` with
      `-LineTolerance 0 -ApproveMatchingRules`; manual multiline investigation only.
- [ ] Generate `stage5-readiness.json` / `.md` and confirm no pending local work.

## Phase B — Resolve researcher decisions and freeze the protocol

- [ ] D1 — metadata-only structural references in G0.
- [ ] D2 — `Attach`/`AttachRange` 0.5.1-draft correction approval.
- [ ] D3 — Group 2 single eligible file accepted as dataset characteristic.
- [ ] D4 — workload rule approved; observe Jellyfin nonempty cell count `k`
      only during authorized extraction (never assume `k = 4`).
- [ ] D6 — protocol version string vs fingerprint reconciliation.
- [ ] D7 — pilot and formal site matching policies approved.
- [ ] Percentile interpolation convention approved.
- [ ] Reviewer presentation seed recorded before package generation.
- [ ] D5 — complete `protocol/protocol-freeze-checklist.md`, approve and freeze;
      recompute and record the successor fingerprint everywhere.

## Phase C — Separate Stage 8 authorization and trusted adapter

- [ ] Issue a separate written Stage 8 authorization bound to the frozen
      protocol fingerprint (distinct from D5 freeze).
- [ ] Commission and independently review the trusted evidence/scoring adapter
      (currently `TRUSTED_ADAPTERS = ()`). It must verify D1–D7, human
      validation, freeze, authorization, source revisions and snapshot hashes
      before enabling scoring.
- [ ] Verify `python -m analysis.stage8 formal` still refuses until all of the
      above are wired into the reviewed adapter.

## Phase D — Formal case prerequisites (per case A=Todo, B=Jellyfin)

- [ ] Supply/review repository provenance, licence and dependency locks; archive
      outside Git.
- [ ] Verify clean checkout at the Table C4 commit
      (A `daf46a6d250f85cf27e0489229f05cd3ccdde891`,
      B `17c3d43ebed013d8f4463dcc45dd5fa616d9f9ab`).
- [ ] Pin .NET SDK 10.0.x; run the Appendix C replay sequence
      (`dotnet --info`, `git rev-parse HEAD`, `restore`, two Release builds with
      `OpenApiGenerateDocuments=false`) and archive logs/compiled-document sidecar.
- [ ] Freeze the eligibility frame; inventory and exclude known prior exposures.
- [ ] Build compilation manifest (`stage8_cases.build_compilation_manifest`),
      confirming `RECORDED_CLEAN` and zero error lines.

## Phase E — Execution sequence (only after A–D)

- [ ] Freeze inputs and seal predictions with `review_lock.seal` before any annotation.
- [ ] Draw Todo census / Jellyfin four-cell sample using the approved cap from
      observed `m` and `k`; archive inclusion probabilities.
- [ ] Generate blinded reviewer packages with the approved presentation seed;
      verify no leakage (`review_lock.scan_for_leakage`).
- [ ] Human annotation (and second review where required); preserve separate
      immutable primary, independent and adjudicated records and real timers.
- [ ] Freeze independent architectural reference labels against stable class
      identities; never let labels enter graph construction or tuning.
- [ ] Validate the 140-attempt dry-run plan (Table C11 IDs `A01-SG0-01` …
      `B10-EG2-01`).
- [ ] Execute attempts extraction → layers → Leiden per run ID in fresh
      directories; keep failures/unavailable in the ledger; retries get new
      attempt numbers (`-02`, …), first success wins.
- [ ] Score via the reviewed adapter only: site matching under approved policy,
      design-weighted estimates, writer/pair/set recovery, fixed vs rebuilt
      comparisons, robustness, 1,000-shuffle controls on G0/G1/G2, paired
      descriptive statistics.
- [ ] `validate` every evidence package and fresh-process `replay`; stop on any
      mismatch. Never patch hashes forward.
- [ ] Export thesis-ready CSV/JSON/Markdown/chart views with `synthetic: false`
      and no synthetic banner; maintain run-ID traceability to Stage 9.

## Non-destructive rules that always apply

- Never overwrite evidence or modify an original annotation, timer or lock.
- Never substitute synthetic values for human evidence.
- Never compute inferential significance tests, p-values or confidence intervals.
- Never treat writer separation as evidence of architectural improvement (the Q
  layer optimizes it).
