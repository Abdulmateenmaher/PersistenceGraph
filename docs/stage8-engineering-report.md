# Stage 8 engineering report

Scope: complete the decision-independent Stage 8 engineering infrastructure,
the one-command Windows workflow, thesis-ready results export and final
verification on synthetic fixtures. **Formal execution remains disabled.**
Date: 31 December 2026.

## 1. Starting state (verified dynamically)

- Protocol valid, `DRAFT — RESEARCHER REVIEW REQUIRED`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`.
- Baseline Python regression: 493 tests, OK (12 platform-gated skips).
- Baseline Stage 7 `synthetic-test` (70 attempts, 30 controls, 19 files),
  `validate` VALID, `replay` IDENTICAL, `formal` exit 1 with nine blocking
  reasons.
- Stages 6/7 already provide formal case configuration, commit verification,
  compilation manifests, the 140-attempt dry-run plan, site matching,
  design-weighted estimates, writer/pair/set recovery, fixed-partition
  rescoring, robustness, size-preserving controls, paired descriptive
  statistics and hashed evidence packages. These were **reused**, not
  redesigned.

## 2. Confirmed defects in existing Stages 1–7

None. The existing mathematical definitions, regression suites, protocol
fingerprint and Stage 7 evidence flow were verified intact. Two environment
limitations in this sandbox are reported honestly, not disguised as passes:
`dotnet` and `pwsh` are not installed, so C# Release build/tests and live
PowerShell execution could not be run here; CI on the researcher's Windows
machine remains the authority for those hosts (see
[final engineering audit](final-engineering-audit.md)).

Defects encountered while implementing the new Stage 8 modules (all fixed
before final verification): mismatched config/rule key for G0 (`S` vs `T/E`),
Rule E formula lookup, duplicate `entity_groups` keyword, accidental overwrite
of attempt metrics, missing synthetic `run_id`/`case_code`/`graph` keys,
nested-stat flattening and a delayed `json` import. None affected pre-existing
code or research definitions.

**Final engineering review defect (fixed):** `grouped_bar_svg` clipped negative
values to zero-height bars (observed in `size-control-differences.svg`, where
negative observed-minus-shuffle differences were labelled but not drawn). The
renderer now uses a true zero baseline with signed bars and a regression test
(`TestStage8ExportCharts`). A documentation inconsistency was also corrected:
the historical handover state of the protected original Windows review
(`STAGE7_HANDOVER.md`) and the zero-decisions/nine-missing-durations counts of
a separate disposable Windows review copy (`PROGRESS.md`, 2026-12-29) were
conflated; see `docs/human-validation-resume-procedure.md`. The protected
Windows evidence remains inaccessible and unverified in this environment.

## 3. Newly completed Stage 8 components

| Required component | Implementation | Reuse / safeguard |
|---|---|---|
| Formal case configuration | `stage8_cases.load_case_config`, `validate_case_config` | Stage 6 `DEFAULT_FORMAL_CASES` (Todo `daf46a6d…`, Jellyfin `17c3d43e…`), pinned commits unchanged |
| Source commit verification | `stage8_cases.verify_source_commit` | Stage 6 clean-HEAD check; explicit MATCH/MISMATCH/UNAVAILABLE |
| Compilation manifests | `stage8_cases.build_compilation_manifest`, `discover_projects` | Stage 6 build-log hashing and error-line counting; no build executed |
| Formal authorization gate | `stage8_formal_gate`, `load_stage8_authorization`, `assert_stage8_authorized`, `FormalStageAdapter`, `formal()` | 8 blocking reasons; `TRUSTED_ADAPTERS = ()`; no override parameter or environment switch |
| Experiment orchestration | `stage8_orchestration.run_synthetic_test`, `execute_attempt`, `_write_package` | Sealed `inputs/` lock + canonical 140-attempt synthetic package |
| Extraction integration | `stage8_pipeline.Stage8Snapshot`, `synthetic_extraction` | `stage7_inputs.fixture`/`load_fixture` validation of sites, draws, mappings and labels |
| Graph construction integration | `stage8_pipeline.synthetic_graphs` | `layers.build_layers`, `robustness.graph_checks`, identity ≤ `1e-12` for T and E |
| Leiden partition integration | `stage8_pipeline.synthetic_partition` | `leiden.partition_edges`, `rescoring.Partition` fingerprint, approved settings |
| Evaluation / scoring adapter | `stage8_statistics.aggregate`, `stage7_evaluation.extraction` | Synthetic policy `synthetic-full-span-v1`; formal adapter refuses |
| Experiment ledger & safe resume | `stage8_ledger.synthetic_plan`, `resume_state`, `write_ledger_csv`, `stage8_orchestration.resume_package` | `dev-S8-` IDs (never Table C11 IDs), first-success-wins, numbered retries, pure read-only calculation, fresh output |
| Artifact verification | `stage8_orchestration.validate_package`, `isolated`, `_assert_safe_tree` | `review_lock.seal`/`verify_lock`, hash tree, canonical encoding, link/alias refusal, membership hash checks |
| Statistical aggregation | `stage8_statistics.aggregate` | `robustness.summarize`, `paired_statistics.UNIT_OF_ANALYSIS`; descriptive only, no inferential tests |
| Reproducibility verification | `stage8_orchestration.replay_package` | Fresh subprocess with `PYTHONHASHSEED=random`, byte-identity of manifest and hash tree |
| Results export | `stage8_export` | 14 CSV/JSON/Markdown families + 3 publication-quality vector SVG charts |
| Research evidence archiving | `stage8_archive.archive_package`, `validate_archive` | Read-only byte-for-byte copy + archive manifest; originals untouched |
| Readiness | `stage8_readiness.build_readiness` | Engineering readiness separated from research authorization |
| One-command workflow | `scripts/Complete-Stage8.ps1`, `analysis/stage8.py` | 7 required modes + Resume; ASCII BOM-less PS 5.1-safe; output verification |

## 4. Formal gate design (no bypass)

`stage8_formal_gate` combines the Stage 6 gate (Stage 5 human validation
deferred, D1–D7 pending, DRAFT status, approval false) with three Stage 8
checks: explicit authorization record bound to the frozen protocol
fingerprint, a separately reviewed trusted adapter (none exists), and formal
input snapshots/locks/annotations (absent). `formal_execution_allowed` is
hard-coded `False` in this engineering release; even a syntactically valid
authorization JSON cannot open the gate. No `--force`, `-Force`, enable flag
or formal mode exists in `analysis/stage8.py`, `scripts/Complete-Stage8.ps1`
or any Python module.

## 5. Verification summary (sandbox, CPython 3.11.2, igraph 0.11.9, Linux)

- Full suite: **522 tests, OK (skipped=13)** — 493 baseline + 29 new Stage 8
  tests (12 baseline platform skips + 1 PowerShell runtime skip).
- `python -m analysis.verify_protocol` → `valid: true`, fingerprint unchanged.
- Stage 7 `synthetic-test` 70/70, `validate` VALID, `replay` IDENTICAL,
  `formal` exit 1.
- Stage 8:
  - `synthetic-test`: 140 attempts, 148 hashed files, `SYNTHETIC`. The
    manifest binds the framework commit (`git rev-parse HEAD`) and code hash,
    so its value changes with any commit: the sandbox pre-commit run at base
    `8277c4b` produced `185aafbd…`, while a rerun at the committed Stage 8
    HEAD binds that later commit and therefore differs. Compare only runs
    from the same checkout.
  - `validate`: `VALID`; tampering rejected with exit 1.
  - `replay`: `IDENTICAL` under fresh process and `PYTHONHASHSEED=random`.
  - `synthetic-test --max-attempts 40` → `INTERRUPTED` (40 completed, 100
    remaining); `resume` executes 100 into a fresh directory and reproduces
    the exact full-run manifest of that same checkout with no edits to the
    partial original.
  - `report`: 14 CSV + `thesis-results.json` + `thesis-results.md` + 3 SVG
    charts, all banner-labelled; `archive`: 148 files copied and verified,
    source hash tree unchanged.
  - `readiness`: `engineering_ready: true`, `formal_execution_authorized: false`,
    5 PASS, 2 BLOCKED_BY_PROTOCOL, 9 PENDING_RESEARCHER, 1 DEFERRED.
  - `plan`: 140 formal dry-run rows + 140 synthetic rehearsal rows,
    `formal_execution_allowed: false`.
  - `formal`: exit 1 with 8 blocking reasons.

Because identity binds the framework commit and code hash, compare only fresh
directories generated from the same checkout and runtime.

## 6. Remaining work outside engineering scope

Stage 5 human validation (protected checkpoint), D1–D7, percentile
interpolation, reviewer presentation seed, D5 protocol freeze, separate Stage 8
authorization, reviewed trusted adapter, and Todo/Jellyfin frames, labels and
annotations. See [final researcher decision checklist](final-researcher-decision-checklist.md)
and [research readiness report](research-readiness-report.md).
