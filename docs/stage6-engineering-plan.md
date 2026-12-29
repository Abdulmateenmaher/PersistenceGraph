# Stage 6 Engineering Plan

Status: **implemented as engineering infrastructure in this change** (see
`docs/stage6-engineering-report.md`). Formal research execution remains
blocked while the protocol is `DRAFT — RESEARCHER REVIEW REQUIRED` and
decisions D1–D7 are pending. Nothing in this plan authorises acquiring,
building, extracting or analysing the real Todo or Jellyfin systems.

## Synchronisation note (verified 2026-12-29)

The previous local session reported commit `1488ead` with seven local commits
including an initial Stage 6 plan, an isolated reviewer file-list generator
with four tests, and a Windows timer correction. **That commit is not present
in the connected repository** (`git cat-file -t 1488ead` fails; HEAD is the
PR #14 merge `6451f01`), and no Stage 6 plan/generator files exist on `main`.
The pilot reviewer generator (`analysis/persistence_graph/pilot_review.py`,
Stage 5) and the Stage 5 timer (`pilot_timer.py`) are present and were reused.
This plan and the Stage 6 reviewer package were therefore authored fresh in
this session; if the local `1488ead` commits still exist on the researcher's
machine they should be compared before merging, not silently overwritten.

## Scope (engineering only)

| Area | Deliverable |
|---|---|
| Formal cases | Case configuration (Proposal Table C4 commits, build projects), repository/commit verification, project discovery, file eligibility, compilation manifests from existing logs, output protection, formal-execution gate |
| Jellyfin sampling | Four-cell frame (keyword × prediction), known-example exclusion, `random.Random(13013)` Fisher–Yates draw without replacement, Table C9 cap from explicitly supplied median/budget, analyst manifest |
| Todo census | All eligible request handlers; known examples tagged separately |
| Reviewer package | Blinded forms/instructions, opaque IDs, copied sources under opaque IDs, analyst mapping kept outside; leakage scanner |
| Architectural evaluation | Reference-label import/validation/coverage; separation + mixing (approved metrics only) |
| Graph comparison | Added/removed/changed edges, signed/abs differences, identical-P/Q, empty layers, unavailable configs, identity deviation |
| Connectivity | Writer/entity diagnostics, groups A–D, component distribution, indirect-dispatch diagnostics (never edges) |
| Community diagnostics | Size vector/distribution, largest/singleton shares, collapsed flag, crossing call-site rate, split rates (all/connectivity subsets), reader separation |
| Randomization | Size-preserving Fisher–Yates shuffles, seed `1000000+10000a+100g+s`, observed-vs-shuffle summaries with percentiles/MCSE |
| Statistics | Matched-seed paired contrasts per case, median/mean/range, increase/tie/decrease counts, membership change; no significance tests, no pseudoreplication |
| Orchestration | 140-attempt dry-run plan (Table C11 IDs), validation, safe-resume calculation, DRAFT blocking with no bypass |
| Reporting | JSON/CSV/Markdown bundles, run manifests with hashes/fingerprint/environment, blank C11 templates, synthetic banner |
| CLI / PowerShell | `python -m analysis.stage6` subcommands; `scripts/Complete-Stage6.ps1` modes Preflight/Plan/SyntheticTest/Validate/Readiness |

## Explicitly out of scope / prohibited here

- Resuming or altering the deferred Stage 5 human review (File 3 remains
  paused; no timings or annotations are fabricated or regenerated).
- Approving D1–D7, freezing the protocol, or changing its fingerprint.
- Acquiring/building/extracting Todo or Jellyfin; executing any of the 140
  formal partition attempts; producing real thesis results.
- Inventing the pilot median `m`, the Jellyfin cell count `k`, architectural
  labels, statistical tests, or repository URLs for the formal cases.
- Modifying graph equations, normalization, or unavailable-layer handling.

## Verification

96 new Python tests (89 component + 7 PowerShell-static) with hand-derived
expected values; full suite 377 tests OK (2 skipped: .NET end-to-end and
PowerShell parse, both unavailable in the authoring sandbox). Windows
verification commands: `docs/stage6-local-verification.md`.
