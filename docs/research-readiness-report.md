# Research readiness report

Consolidated position at the end of Stage 8 engineering, 31 December 2026.
Companions: [final decision checklist](final-researcher-decision-checklist.md),
[experiment execution checklist](experiment-execution-checklist.md),
[Stage 8 engineering report](stage8-engineering-report.md),
[human-validation resume procedure](human-validation-resume-procedure.md).

## Two separate verdicts

| Dimension | Verdict | Basis |
|---|---|---|
| Engineering (Stages 1–8) | **READY for synthetic verification and authorized preparation** | 522 Python tests OK (13 platform-gated skips); Stage 8 synthetic pipeline, safe resume, replay, export and archive verified; Windows CI previously green for .NET 10 and PowerShell 5.1/7 |
| Formal empirical execution (Todo/Jellyfin) | **BLOCKED_BY_PROTOCOL** | Stage 5 human validation deferred; D1–D7 pending; DRAFT protocol; no separate authorization; no reviewed trusted adapter; no real frames, labels or annotations |

## Protocol identity (unchanged by all Stage 8 work)

- Status: `DRAFT — RESEARCHER REVIEW REQUIRED`
- Fingerprint: `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
- `researcher_approval.approved`: `false`
- Verify: `python -m analysis.verify_protocol`

## Protected human-validation checkpoint (untouched)

- Pilot run `20261228_122615`, MyMeetings commit `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`.
- **Historical handover record (`STAGE7_HANDOVER.md`)**: files 1–2 complete,
  File 3 paused at 7m10s, files 4–9 unstarted. **Unverified in this
  environment** — protected `C:`/`D:` trees are inaccessible.
- **Separate disposable Windows review copy** (`PROGRESS.md`, 2026-12-29):
  nine selected IDs, 0 recorded decisions, 9 missing durations, first Guided
  prompt reached with timing off. These counts describe the test copy, **not**
  the original protected review; they must not be merged with the handover
  state above.
- No agent session resumed the timer, classified files or generated durations.
- The researcher must run the read-only baseline inspection locally to verify
  the current original state before any resumption.

## Engineering coverage

| Component | State | Evidence |
|---|---|---|
| C# Roslyn/EF Core extraction (Rules E/T, compiled evidence) | Ready | C# xUnit suites; prior Windows CI green; `dotnet` unavailable in this sandbox |
| Graph construction (S/P/Q, G0–G4, identity ≤ 1e-12) | Ready | 10/10 invariants; Stage 8 checks T and E identities |
| Leiden partitioning (seeds 1–10, deterministic) | Ready | Membership fingerprints; fresh-process replay |
| Stage 5 pilot tooling, timer, form validation, reconciliation | Ready (human work deferred) | Protected checkpoint preserved |
| Stage 6 formal-case config, commit verification, compilation manifests, dry-run plan | Ready | Pinned Table C4 commits; 140-attempt Table C11 plan |
| Stage 7 accuracy, estimates, writer recovery, rescoring, robustness, controls | Ready | Fixtures A–E; failure-mode tests |
| Stage 8 orchestration, ledger, safe resume, artifact verification, replay, export, archive | Ready (synthetic) | 140 attempts; byte-identical resume/replay; 14 table families + 3 SVG charts |
| Formal authorization gate | **Closed by design** | `stage8 formal` exits 1 with 8 blocking reasons; no bypass |
| Thesis-ready export | Ready (synthetic demonstration) | All outputs banner-labelled; no empirical claims |

## Blocking prerequisites (researcher-owned, in order)

1. Complete protected Stage 5 human validation with explicit resumption
   confirmation, valid durations, disclosure, form validation, workload and D7
   reconciliation.
2. Resolve all decisions in the [final decision checklist](final-researcher-decision-checklist.md):
   D1–D4, D6, D7, percentile interpolation and reviewer presentation seed.
3. Freeze the protocol (D5), recompute and record the successor fingerprint.
4. Issue separate Stage 8 formal authorization and have a trusted evidence /
   scoring adapter independently reviewed.
5. Create Todo/Jellyfin frames, blinded reviewer packages, human annotations and
   independent architectural labels under the frozen protocol.

## Safe work still possible without human validation

- Windows execution of `Complete-Stage8.ps1` (all 7 safe modes + Resume),
  Release C# build/test and live PowerShell 5.1/7 checks.
- Larger synthetic stress fixtures and bounded-memory export rehearsals.
- Failure-injection rehearsals on fictional evidence packages.
- Thesis outline and table-layout work that asserts no empirical results.

No result in any Stage 8 file is a Todo, Jellyfin or MyMeetings empirical
finding.
