# Research traceability matrix

Proposal-to-implementation mapping for Stages 1–7, audited 29 December 2026.
The proposal (`Abdulmatin_Maher_MSCS_Proposal_v3_Final.pdf`, SHA-256
`683fdafa…93cd`, 49 pages) is the scientific authority; section and table
references below were recorded during the Stage 6/7 audits and re-spot-checked
against the attached PDF in this audit. Metric definitions live in
[stage7-metrics.md](stage7-metrics.md); this matrix maps them to code and
evidence instead of repeating the mathematics.

Status key: **IMPLEMENTED_AND_TESTED** · **BLOCKED_BY_PROTOCOL** (code exists,
formal use gated) · **PENDING_RESEARCHER** (decision D1–D7 or equivalent) ·
**DEFERRED** (later stage).

## Research questions

- **RQ1 — boundary trade-offs:** how persistence-aware weighting changes
  architectural boundaries (writer separation vs structural crossing).
- **RQ2 — extraction accuracy:** how accurately Rules E/T recover reads and
  writes, measured against independent human annotation.
- **RQ3 — robustness:** whether conclusions survive seed variation,
  community-size controls, evidence substitution and independent labels.

## Matrix

| Req | Proposal source | Calculation / behaviour | Implementation (file : symbol) | Automated tests | Status | Limitation / decision dependency |
|---|---|---|---|---|---|---|
| 1.1 | §4.8, App. B | Structural extraction: production classes, direct call sites, stable identities | `src/PersistenceGraph.Extractor` (Roslyn), `src/PersistenceGraph.Cli` | C# Extractor tests (45); `test_partition_pipeline.TestDotnetEndToEnd` (SDK 10) | IMPLEMENTED_AND_TESTED | D1 metadata-only references pending |
| 1.2 | §4.8, Table C6 | EF Core reads, explicit writes (cat. A), tracked modifications (cat. B episode), unsupported/unresolved inventories | `src/PersistenceGraph.Extractor`, `analysis/persistence_graph/stage6_evidence.py` (`span_coordinates`, compiled evidence) | C# Extractor tests; `test_stage6_evidence` | IMPLEMENTED_AND_TESTED | D2 Attach/AttachRange pending |
| 2.1 | §4.8 | Independent layer normalization; zero-total layer ⇒ unavailable, never redistributed | `layers.py`: `normalize`, `combine` | `test_graph_construction` (10 invariants), `test_stage7_validity` | IMPLEMENTED_AND_TESTED | — |
| 2.2 | §4.8, Table C1 | G0=S; G1=.5S+.5P; G2=.5S+.25P+.25Q; G3=.75S+.125P+.125Q; G4=.25S+.375P+.375Q; E-G1/E-G2; G2−G1=.25(Q−P) within 1e-12 | `layers.py`: `build_layers`; tolerances in `robustness.graph_checks` | `test_graph_construction`, `Validity.test_graph_identity` | IMPLEMENTED_AND_TESTED | — |
| 2.3 | §4.9 | Leiden: undirected, modularity, resolution 1.0, beta 0.01, singleton start, seeds 1–10, deterministic | `leiden.py`: `partition_edges`; seed range validated in `protocol.py` | `test_leiden`, `test_membership` | IMPLEMENTED_AND_TESTED | — |
| 3.1 | §4.8, Table C9 | Todo handler census; Jellyfin four-cell stratified draw (keyword × prediction), known examples excluded | `formal_sampling.py`: `draw_jellyfin_sample`, `build_todo_census`, `classify_cells` | `test_formal_sampling`, `test_stage6_evidence` | IMPLEMENTED_AND_TESTED (infra) | D3, D4 pending; formal draw BLOCKED_BY_PROTOCOL |
| 3.2 | App. C | Blinded reviewer packages, evidence locks, no leakage of predictions/labels into review | `reviewer_package.py`, `review_lock.py`: `seal`, `verify_lock`, `scan_for_leakage` | `test_reviewer_package`, `test_review_lock` | IMPLEMENTED_AND_TESTED (infra) | Human execution DEFERRED |
| 4.1 | §4.8 | One-to-one full-span matching (file+span+owner+context+type); duplicates/ambiguity preserved, never auto-TP | `accuracy.py`: `match`, `POLICY="synthetic-full-span-v1"`, `Site` | `test_stage7_accuracy`, `test_stage7_failure_modes` | IMPLEMENTED_AND_TESTED (synthetic policy) | D7 pending — formal policy unapproved by design |
| 4.2 | §4.8 | Precision/recall/F1 per family (Read, WriteA, WriteB, Writes, Supported…), micro/macro, file-level; numerator/denominator/status/reason always retained | `accuracy.py`: `scores`, `micro`, `rate` | `test_stage7_accuracy` (Fixture A: 3/1/2 → .75/.60/⅔) | IMPLEMENTED_AND_TESTED | — |
| 4.3 | §4.8, Table C9 | Design-weighted totals: Σw·TP/FP/FN, w=N/n per cell; ratios from estimated totals; unavailable without full coverage | `sampling_estimates.py`: `check_draw`, `estimate`, `census` | `test_stage7_accuracy` (Fixture C: 52/16/22), failure_modes | IMPLEMENTED_AND_TESTED | D3/D4; no variance estimation (none approved) |
| 4.4 | §4.8 | Writer identity = class + (context, mapped type); distinct sets per entity | `writer_recovery.py`: `recovery` | `test_stage7_accuracy` (Fixture B) | IMPLEMENTED_AND_TESTED | Complete-scope entities only for exact claims |
| 4.5 | §4.8 | Unordered writer pairs per entity (entity-scoped); pair precision/recall/F1 | `writer_recovery.py`: `recovery` (combinatorial counts) | Fixture B (pairs 1/2/2 → all ⅓) | IMPLEMENTED_AND_TESTED | No population pair estimation from inclusion weights (needs joint π — not approved) |
| 4.6 | §4.8 | Exact writer-set recovery on fully reviewed entities; empty≠recovered unless completeness proven | `writer_recovery.py` statuses complete/partial/unreviewed/unresolved | `test_stage7_accuracy`, `Pipeline.test_accounting` | IMPLEMENTED_AND_TESTED | — |
| 4.7 | §4.8 | Inter-reviewer agreement on shared units; immutable primary/independent/adjudicated records | `accuracy.py`: `agreement` | `test_stage7_accuracy` | IMPLEMENTED_AND_TESTED (infra) | Needs real second review (data) |
| 5.1 | §4.9 | Fixed-partition rescoring: memberships/sizes/hash frozen, alternative evidence only | `rescoring.py`: `Partition`, `rescore`, `splits`, `split_rate`, `difference` | `test_stage7_validity` (Fixture D), failure_modes (stale hash) | IMPLEMENTED_AND_TESTED | — |
| 5.2 | §4.9 | Rebuilt E-vs-T comparisons at matched seeds; common vs own denominators separated | `rescoring.py`: `rebuilt`; `stage7_evaluation.evaluate` | `Pipeline` (40 rebuilt rows) | IMPLEMENTED_AND_TESTED | — |
| 6.1 | §4.9 | Community shape: count, sizes, largest share, singletons, collapsed status (community metrics ≠ call-site metrics) | `community_diagnostics.py`: `compute_partition_diagnostics`; `membership.py` | `test_community_diagnostics`, `test_membership` | IMPLEMENTED_AND_TESTED | — |
| 6.2 | §4.9 | Structural crossing **call sites** / all resolved sites; writer & reader separation with frozen G0 groups | `community_diagnostics`, `connectivity_report.py`: `frozen_groups`, `build_connectivity_report` | `Pipeline.test_leakage_and_denominators` | IMPLEMENTED_AND_TESTED | Groups frozen by rule before scoring |
| 6.3 | §4.9 | Independent architectural labels: validated vs class ids, ambiguous/missing preserved, outside graph construction | `reference_labels.py`: `load_labels`, `validate_labels`, `separation_mixing`, `lock_labels` | `test_reference_labels` | IMPLEMENTED_AND_TESTED (infra) | Labels themselves DEFERRED (human task) |
| 6.4 | §4.9 | Size-preserving randomization: 1,000 shuffles/primary partition, exact size multiset, seed 1,000,000+10,000a+100g+s | `randomization.py`: `shuffle_seed`, `run_size_control`, `partition_controls`, `APPROVED_SHUFFLES=1000` | `test_randomization`, `Validity.test_control` | IMPLEMENTED_AND_TESTED | Percentile interpolation = declared synthetic choice, formal approval pending |
| 6.5 | §4.9 | Robustness: weight-perturbation identities, pair frequencies, direction reversals, one-entity omissions | `robustness.py`: `graph_checks`, `stability`, `frequencies`, `omissions` (in `rescoring.py`), `summarize`, `controls` | `test_stage7_validity` | IMPLEMENTED_AND_TESTED | — |
| 6.6 | §4.9 | Paired descriptive statistics only: matched seeds, per-case unit of analysis, no significance tests, no pseudoreplication | `paired_statistics.py`: `paired_contrasts`, `per_config_summary`, `UNIT_OF_ANALYSIS` | `test_paired_statistics` | IMPLEMENTED_AND_TESTED | — |
| 7.1 | §4.8–4.9, App. C | Circular-evaluation controls: optimization vs structural vs independent vs randomized vs accuracy measurements kept distinct | `stage7_evaluation.py` separation of concerns; docs warnings | `Pipeline.test_leakage_and_denominators` | IMPLEMENTED_AND_TESTED | Residual human-factor bias → protocol (see audit) |
| 7.2 | App. C (C11) | Versioned evidence packages: hashed manifests, canonical encoding, fresh-process replay byte-identical | `stage7_reporting.py`, `stage7_inputs.py` (encode/digest), `analysis/stage7.py` (`run`, `validate`) | `test_stage7_integration` incl. replay + rehash-attack test | IMPLEMENTED_AND_TESTED | — |
| 7.3 | §4.9 | Formal execution gate: protocol DRAFT/approvals/human validation missing ⇒ refusal, no bypass flag | `stage6_cases.formal_execution_gate`; `stage7.py`: `readiness`, formal mode | `test_stage7_integration` (formal refusal), `test_stage6_integration` | BLOCKED_BY_PROTOCOL (by design) | D5 + authorization + trusted snapshots |
| 7.4 | App. C (C11) | 140-attempt formal ledger (2 cases × 70: shared G0, T G1–G4, E G1/G2 × 10 seeds), run IDs, retry numbering | `experiment_plan.py`: `CONFIGURATION_MATRIX`, `formal_run_id` (dry-run plan only) | `test_experiment_plan` | BLOCKED_BY_PROTOCOL | Execution is Stage 8; see stage8 plan |
| 8.1 | §4.9 | Thesis interpretation and tables | — | — | DEFERRED | Stage 9 |

## Cross-cutting requirements

| Requirement | Implementation | Tests | Status |
|---|---|---|---|
| Protocol integrity (fingerprint, Leiden seed list, draft status) | `protocol.py`: `validate_protocol`, `compute_protocol_fingerprint`; `analysis/verify_protocol.py` | CI `python` job step; `test_protocol` | IMPLEMENTED_AND_TESTED |
| Deterministic serialization (sorted keys, UTF-8, no NaN/Infinity, undefined≠0) | `stage7_inputs.encode`, `accuracy.rate` | Replay byte-identity; failure_modes | IMPLEMENTED_AND_TESTED |
| Overwrite/link/protected-path refusal | `stage7.py`: `isolated`, `validate` | `Contracts.test_protected_destinations`, `test_overwrite_and_tampering` | IMPLEMENTED_AND_TESTED |
| PowerShell wrappers (PS 5.1 + 7, exit codes, output checks) | `scripts/Complete-Stage5/6/7.ps1` | `test_powershell_*` (static everywhere; runtime on Windows/CI) | IMPLEMENTED_AND_TESTED |
| Performance bounds at formal scale | `analysis/benchmark_synthetic.py` | [synthetic-performance-report.md](synthetic-performance-report.md) | MEASURED (synthetic) |
| CI on push/PR | `.github/workflows/ci.yml` | Full run green 2026-12-29 (7 jobs incl. PS 5.1+7, .NET 10) | IMPLEMENTED_AND_TESTED |

## Known gaps carried forward

1. Formal empirical scorer/adapter intentionally **absent** (no enabling switch) — Stage 8 future authorized work.
2. Percentile interpolation and reviewer presentation seed are explicit synthetic
   choices in code, **pending researcher approval** for formal use.
3. Linux .NET build/test unverified (CI runs .NET on Windows only).
4. D1–D7 all **PENDING_RESEARCHER**; protocol **DRAFT**; Stage 5 human
   validation **DEFERRED**. None of these are code defects.
