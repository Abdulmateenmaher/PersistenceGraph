# Framework architecture

Beginner-friendly map of the PersistenceGraph codebase and how the stages fit
together. The C# layer reads source code; the Python layer builds and
partitions weighted graphs and computes research metrics; PowerShell wrappers
provide safe one-command workflows on Windows.

## Scientific chain

```
C# source (Roslyn + MSBuildWorkspace + EF Core symbols)
  -> Stage 1/2 extraction (classes.jsonl, calls.jsonl, operations.jsonl, ...)
  -> Stage 3 graph construction (S, P, Q layers -> G0..G4, Rule E replays)
  -> Stage 4 Leiden partitioning (seeds 1-10, deterministic)
  -> Stage 5 pilot human validation (DEFERRED, protected)
  -> Stage 6/7 evaluation, validity controls, synthetic replay
  -> Stage 8 synthetic orchestration, ledger/resume, thesis-ready export
  -> Stage 9 thesis interpretation (not started)
```

Formal execution (real Todo/Jellyfin runs) is **not part of this chain yet**:
Stage 8 contains synthetic rehearsal infrastructure only and refuses formal
work through a closed gate.

## Directory layout

| Path | Responsibility |
|---|---|
| `src/PersistenceGraph.Core` | Stable identities (`ClassId`, `EntityId`, `SiteId`, `ContextId`), call-site and manifest records |
| `src/PersistenceGraph.Extractor` | Roslyn production-class scan, direct call-site walker, EF Core context/entity discovery, semantic reads, Category A/B writes, unresolved/unsupported inventories |
| `src/PersistenceGraph.Cli` | `extract` command writing the canonical JSONL/JSON exports |
| `protocol/*.json` | Machine-readable mathematical constants, Leiden settings, sampling/evaluation policies, case manifest; fingerprinted by `analysis/persistence_graph/protocol.py` (never edited by agents) |
| `analysis/persistence_graph/` | Python scientific core (see below) |
| `analysis/stage6.py`, `analysis/stage7.py`, `analysis/stage8.py` | Command-line entry points for Stages 6–8 |
| `scripts/Complete-Stage5.ps1` … `Complete-Stage8.ps1` | Windows PowerShell safe-mode wrappers |
| `tests/Fixtures`, `tests/PersistenceGraph.*.Tests` | C# fixture projects and xUnit tests |
| `analysis/tests` | Python regression suite (unittest) |
| `docs/` | Architecture, metric definitions, execution guides, readiness and decision registers |

## Python scientific core (`analysis/persistence_graph/`)

| Area | Modules |
|---|---|
| Inputs and mathematical model | `inputs.py`, `layers.py`, `differences.py`, `connectivity.py`, `connectivity_report.py` |
| Partitioning and membership | `leiden.py`, `membership.py`, `community_diagnostics.py` |
| Protocol and case infrastructure | `protocol.py`, `stage6_cases.py`, `stage6_evidence.py`, `stage6_readiness.py`, `stage6_reporting.py` |
| Sampling, blinding and labels | `formal_sampling.py`, `sampling_estimates.py`, `reviewer_package.py`, `review_lock.py`, `reference_labels.py`, `workload.py` |
| Pilot review and timing | `pilot_review.py`, `pilot_review_validation.py`, `pilot_timer.py`, `pilot_inventory.py`, `pilot_diagnostics.py`, `reconciliation.py`, `stage5_readiness.py` |
| Stage 6 diagnostics and planning | `experiment_plan.py`, `graph_compare.py`, `randomization.py`, `paired_statistics.py`, `stage6_reporting.py` |
| Stage 7 scoring | `accuracy.py`, `writer_recovery.py`, `rescoring.py`, `robustness.py`, `stage7_inputs.py`, `stage7_evaluation.py`, `stage7_reporting.py` |
| Stage 8 engineering | `stage8_cases.py`, `stage8_pipeline.py`, `stage8_ledger.py`, `stage8_orchestration.py`, `stage8_statistics.py`, `stage8_export.py`, `stage8_archive.py`, `stage8_readiness.py` |

### Stage 8 component flow (synthetic only)

```
identity() + stage8_formal_gate()      (closed gate checked first)
  -> Stage8Snapshot seal()             (inputs/snapshot.json + plan.json + lock.json)
  -> synthetic_extraction()            (validates fixture, site and label inventories)
  -> synthetic_graphs()                (build_layers + graph_checks; identity <= 1e-12)
  -> execute_attempt() per plan row    (partition_edges, Partition hash, diagnostics,
                                        1,000-shuffle controls on primary configurations)
  -> resume_state() / aggregate()      (first-success-wins ledger; descriptive stats)
  -> evaluation-manifest.json          (SHA-256 tree + canonical encoding)
  -> validate / replay / report / archive
```

The formal adapters (`FormalStageAdapter`, `formal()`) refuse unconditionally:
there is no enabling switch, no `--force`, and no formal mode in any CLI or
PowerShell `ValidateSet`.

## Preserved scientific invariants

- Independent normalization of `S`, `P`, `Q` over unordered class pairs;
  zero-total layers become unavailable, never silently redistributed.
- `G0 = S`; `G1 = 0.50S + 0.50P`; `G2 = 0.50S + 0.25P + 0.25Q`;
  `G3 = 0.75S + 0.125P + 0.125Q`; `G4 = 0.25S + 0.375P + 0.375Q`;
  Rule E replay for `G1`/`G2`.
- Identity `G2 - G1 = 0.25(Q - P)` verified within `1e-12` (Rule T and E).
- Leiden: undirected, modularity, resolution `1.0`, beta `0.01`,
  `n_iterations=-1`, singleton start, seeds `1–10`, canonical membership.
- Unit of analysis is the **case** (one application revision); seeds are matched
  repetitions. Descriptive statistics only — no significance tests, p-values or
  confidence intervals.
- Every rate carries numerator, denominator, status and reason; undefined is
  `null` with a reason, never `0`.
- Writes, call sites, writers, writer pairs, entities and communities are
  distinct quantities and are never substituted for one another.

## Reproducibility and safety design

- Canonical JSON encoding (sorted keys, UTF-8, `allow_nan=False`), SHA-256 hash
  trees, `review_lock.seal` input locks and membership fingerprints.
- Create-only writes (`xb`), fresh isolated output directories, refusal of
  repository/protected paths and linked aliases.
- Safe resume is a pure function over an immutable ledger: first success wins,
  failed/unavailable attempts remain open with a new attempt number, prior
  evidence is never edited.
- Stage 8 `resume` reproduces a byte-identical full package from an interrupted
  one; `replay` reproduces it in a fresh process with `PYTHONHASHSEED=random`.

See [thesis results export guide](thesis-results-export-guide.md) and
[Stage 8 engineering report](stage8-engineering-report.md).
