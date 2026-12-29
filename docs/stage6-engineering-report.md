# Stage 6 Engineering Report

*Engineering completion only. No formal research was executed, no Todo or
Jellyfin system was acquired or analysed, the protocol remains
`DRAFT — RESEARCHER REVIEW REQUIRED` (fingerprint unchanged), and the deferred
Stage 5 human review was not touched.*

## 0. Repository synchronisation audit (verified at session start)

- Connected repository HEAD: `6451f01` (merge of PR #14) on `main`; this work
  is on the session branch `arena/39d460f7-persistencegraph` branched from it.
- **Commit `1488ead` is absent** (`git cat-file -t 1488ead` → invalid object;
  not in `git log --all` nor in the remote commit list). Its reported contents
  were checked individually:
  - Stage 6 engineering plan: **missing** (no `docs/*stage6*` on `main`).
    Created fresh here as `docs/stage6-engineering-plan.md`.
  - Isolated reviewer file-list generator (+ 4 tests): **missing**. The
    Stage 5 pilot generator (`pilot_review.py`) exists and was reused as the
    model; the formal blinded package is new (`reviewer_package.py`).
  - Windows timer correction: the Stage 5 timer (`pilot_timer.py` +
    `Start-PilotReviewTimer.ps1`, incl. the recorded case-sensitivity fixes)
    **is present**; no separate post-`1488ead` timer file exists to import.
- Nothing was reconstructed silently or overwritten: every Stage 6 file here
  is new. **Researcher action:** if the seven local `1488ead` commits still
  exist on the Windows clone, diff them against this branch before merging;
  the plan/reviewer-generator overlap should be reconciled manually.

## 1. Implemented components (all new code is Python; C# unchanged)

New modules under `analysis/persistence_graph/`:

- `stage6_cases.py` — formal-case configs (Table C4 commits `daf46a6d…`/
  `17c3d43e…`, Appendix-C build projects, `OpenApiGenerateDocuments=false`),
  commit verification on existing checkouts, project discovery, file-level
  eligibility mirroring `protocol/source-exclusions.json`, stable file IDs,
  compilation manifests from existing build logs, output-directory protection,
  and the formal-execution gate (blocked while DRAFT/unapproved, no bypass).
  Repository URLs are **not guessed** — the config field must be supplied by
  the researcher at acquisition.
- `formal_sampling.py` — Jellyfin four-cell frame (case-insensitive
  `DbContext/DbSet/SaveChanges/EntityFrameworkCore`/mapped-set-name keyword
  search × frozen-rule prediction), known-example exclusion, single
  `random.Random(13013)` Fisher–Yates over ordinal paths in cell order
  C1→C4, draw without replacement, inclusion probabilities `n/N`, observed
  `k`, Table C9 cap via the existing `workload.calculate_workload` from an
  explicitly supplied median (never invented), analyst manifest; Todo census
  (all eligible handlers, known examples tagged separately).
- `reviewer_package.py` — blinded package: opaque `REV-###` IDs in analyst
  presentation order, blank annotation/timing forms (no group/cell/keyword/
  prediction columns), generic instructions, optional source copies under
  opaque IDs, reviewer-safe manifest; analyst mapping written only outside
  the reviewer directory; token leakage scanner (copied sources excluded).
- `reference_labels.py` — label import (CSV/JSON), duplicate/conflict/
  unknown/ambiguous handling, coverage `labelled/|V|`, and the proposal's
  separation/mixing pair rates with counts and unavailable denominators.
- `graph_compare.py` — added/removed/changed edge counts, signed and absolute
  differences, identical-graph and identical-P/Q detection, empty-layer and
  unavailable-configuration reporting (mean/max undefined on an empty union,
  per proposal), `G2−G1 = 0.25(Q−P)` identity deviation per rule.
- `connectivity_report.py` — per-writer degree/strength/component/isolation,
  all-entity rows with groups A–D, writer-pair G0 reachability, component
  size distribution, indirect mediator/`ISender.Send` diagnostics that never
  become edges; deterministic CSV/JSON writers.
- `community_diagnostics.py` — size vector/distribution, largest size/share,
  singleton count/share, collapsed flag, crossing **call-site** rate (site
  counts, not edge counts), split rates overall and for subsets B/C/D, reader
  separation rate; unavailable/failed attempts preserved with reasons.
- `randomization.py` — size-preserving Fisher–Yates shuffles, seed formula
  `1000000+10000a+100g+s`, observed/shuffle-mean/difference, type-7 2.5/97.5
  percentiles, MCSE `sd/√n`, unavailable counts; default 1000 shuffles
  (tests pass smaller explicit counts).
- `paired_statistics.py` — per-case matched-seed contrasts (G1−G0, G2−G1,
  G2−G0) with counts, median/mean/min/max, increase/tie/decrease, percentage
  points for rates, membership-change fraction; case is the unit of
  analysis; **no significance tests** (descriptive methodology).
- `experiment_plan.py` — 140-attempt dry-run plan (2 cases × 7 configs × 10
  seeds) with Table C11 run IDs (`A01-SG0-01` … `B10-EG2-01`), validation,
  safe-resume over a ledger (first success wins), blank result fields.
- `stage6_reporting.py` — environment/manifest builders (versions, source
  commit, fingerprint, config/seeds, hashes, runtimes, availability),
  blank C11 templates, JSON/Markdown bundles with synthetic banner.
- `stage6_readiness.py` — readiness report separating engineering PASS/FAIL
  from BLOCKED_BY_PROTOCOL / PENDING_RESEARCHER / DEFERRED /
  PENDING_LOCAL_EXECUTION; `formal_execution_authorized` always false here.

Entry points: `python -m analysis.stage6` (`preflight`, `plan`,
`synthetic-test`, `validate-labels`, `sample-jellyfin`, `reviewer-package`,
`readiness`, `gate-check`) and `scripts/Complete-Stage6.ps1`
(`Preflight/Plan/SyntheticTest/Validate/Readiness`, pure ASCII, argument-array
quoting, `$LASTEXITCODE` checks, output-existence verification).

### Reused without modification

Stage 3 layers/normalization/configurations (`layers.py`), contrasts and
identity (`differences.py`), invariants (`verify.py`), connectivity core
(`connectivity.py`), canonical membership stats (`membership.py`), Leiden
(`leiden.py`, igraph 0.11.9), Table C9 workload (`workload.py`), protocol
validation/fingerprint (`protocol.py` — `protocol/*.json` untouched), Stage 5
pilot sampling/timer/validation patterns. No C# file changed.

## 2. Mathematical verification (hand-derived fixtures)

- Graph identity: crafted inconsistent G1/G2/P/Q maps give deviation exactly
  `0.5` on the constructed pair; consistent maps give `0` (`test_graph_compare`).
- Contrast arithmetic: `{(0,1):.50,(0,2):.25}` vs `{(0,1):.25,(1,2):.25}` →
  1 added, 1 removed, 1 changed, Σ|Δ|=0.75, mean=max=0.25.
- Diagnostics fixture `[0,0,1,1]`, sites 3/2/1 → crossing `1/6`; split `1/3`;
  reader separation `1/2`; collapsed/singleton/zero-denominator edges exact.
- Separation/mixing fixture → separation `1.0` (1/1), mixing `0.5` (1/2);
  missing categories `None`.
- Randomization: `[0,0,1,1]` apart-indicator over the 6 size-2 assignments is
  together 2 / apart 4; percentile fixture `[0,0,0,1]` → p97.5 `0.925`,
  sd `0.5`, MCSE `0.25`; every shuffle preserves the size vector (asserted in
  code and tests); seed formula `A,g2,s1 → 1010201`.
- Sampling: stdlib `Random(13013).shuffle` reference reproduces every cell
  order; proposal worked example `B=900,k=4,m=20 → cap 11` reproduced through
  the existing workload calculator.
- Statistics: matched-seed diff `−0.2` (−20 pp) with seed-2 correctly unmatched
  (unavailable G1); membership change `4/6`.

## 3. Synthetic end-to-end result (labelled demonstration, not research)

4-class hand fixture (sites 5/5/1), Leiden seed 1 via igraph:
G0/G1/G2 all split `0.0`, crossing `1/11 ≈ 0.0909`, largest share `0.5`,
sizes `[2,2]`. Size control on G2 split (25 seeded shuffles, seed `1010201`):
observed `0.0`, shuffle mean `0.56` — presented only to prove the pipeline
runs; shuffled allocations of 2+2 with two writer pairs split often, which is
the expected null behaviour. Reproduce:
`python -m analysis.stage6 synthetic-test --output artifacts/stage6/synthetic`.

## 4. Automated tests (actually executed in the authoring sandbox)

- Baseline before changes: `Ran 281 tests OK (skipped=1)` (dotnet e2e).
- After Stage 6: **`Ran 377 tests OK (skipped=2)`** — 96 new tests
  (89 component/CLI + 7 PowerShell-static); skips are the dotnet end-to-end
  test and the live-PowerShell parse test, both unavailable here.
- `verify_protocol`: valid, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` unchanged.
- C# build/test: **not executed** (no SDK in sandbox) — pending Windows
  verification (`docs/stage6-local-verification.md`). No C# was changed.

## 5. Requirements traceability

| Requirement | Implementation | Tests | Status | Evidence |
|---|---|---|---|---|
| Case config, commit verification, eligibility, compilation manifest | `stage6_cases.py` | `test_stage6_cases` (11) | IMPLEMENTED_AND_TESTED (sandbox); Windows git/build pending | Table C4 defaults; gate fingerprint equality |
| Jellyfin 4-cell sampling,(Random 13013), Table C9 cap, known-example exclusion | `formal_sampling.py` + `workload.py` reuse | `test_formal_sampling` (13) | IMPLEMENTED_AND_TESTED | stdlib-shuffle reference; worked example cap 11 |
| Todo census | `formal_sampling.build_todo_census` | in `test_formal_sampling` | IMPLEMENTED_AND_TESTED | ordinal handlers; known subset separate |
| Blinded reviewer package, leakage prevention | `reviewer_package.py` | `test_reviewer_package` (6) | IMPLEMENTED_AND_TESTED | blank forms; scanner clean; planted leak detected |
| Independent labels + separation/mixing | `reference_labels.py` | `test_reference_labels` (7) | IMPLEMENTED_AND_TESTED | hand pairs 1/1, 1/2; coverage 0.6 |
| Graph comparison + identity | `graph_compare.py` on `differences.py` | `test_graph_compare` (7) | IMPLEMENTED_AND_TESTED | deviation 0.5 fixture; empty-union None |
| Connectivity/writer diagnostics + indirect dispatch | `connectivity_report.py` on `connectivity.py` | `test_connectivity_report` (7) | IMPLEMENTED_AND_TESTED | groups A–D; degree unchanged by mediator diag |
| Community diagnostics (crossing sites, splits, subsets, reader sep.) | `community_diagnostics.py` | `test_community_diagnostics` (8) | IMPLEMENTED_AND_TESTED | 1/6, 1/3, 1/2 hand rates |
| Size-preserving randomization | `randomization.py` | `test_randomization` (8) | IMPLEMENTED_AND_TESTED | 2/6 vs 4/6 enumeration; percentiles |
| Paired statistics (descriptive) | `paired_statistics.py` | `test_paired_statistics` (6) | IMPLEMENTED_AND_TESTED | −20 pp; 4/6 membership change; no p-values |
| 140 dry-run plan, resume, DRAFT blocking | `experiment_plan.py` | `test_experiment_plan` (6+) | IMPLEMENTED_AND_TESTED | 140 rows `A01-SG0-01`…; gate raises |
| Reporting/manifests/templates | `stage6_reporting.py` | `test_stage6_reporting` (part) | IMPLEMENTED_AND_TESTED | banner; blank C11; unavailable≠0 |
| Readiness + CLI + PowerShell | `stage6_readiness.py`, `analysis/stage6.py`, `Complete-Stage6.ps1` | `test_stage6_reporting`, `test_powershell_stage6_script` (7) | IMPLEMENTED_PENDING_VERIFICATION (live pwsh) | static tests pass; runtime pending Windows |
| Formal Todo/Jellyfin execution (140 runs) | — | gate tests | BLOCKED_BY_PROTOCOL | DRAFT + approval false; no bypass exists |
| Decisions D1–D7 | — | readiness tests | PENDING_RESEARCHER | listed in readiness with no defaults applied |
| Stage 5 human validation completion | Stage 5 workflow (unchanged) | — | DEFERRED | File 3 pause preserved; untouched |

## 6. Safeguards verified

Protocol JSON untouched (fingerprint identical); no formal execution path
(`gate-check` exits 0 *because* execution is blocked); no invented median/`k`/
labels (pending statuses tested); reviewer materials leak-scanned; overwrite
protection on every writer; synthetic outputs banner-labelled; seeds never
pooled across cases; no credentials/private artifacts added (synthetic
fixtures only).

## 7. Limitations / pending

- Live PowerShell 5.1/7 execution and `dotnet build/test` — Windows machine
  (exact commands in `docs/stage6-local-verification.md`).
- Repository URLs for Todo/Jellyfin must be recorded by the researcher in the
  case config at acquisition (proposal extract carries none).
- `1488ead` local commits, if they still exist, need a manual diff (see §0).
- Formal sampling needs the acquired Jellyfin frame (observed `k`) and the
  genuine pilot median `m` from completed Stage 5 timings.
