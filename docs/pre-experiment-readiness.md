# Pre-experiment readiness

Consolidated position before any formal execution, 29 December 2026.
Companion documents: [traceability matrix](research-traceability-matrix.md),
[final engineering audit](final-engineering-audit.md),
[synthetic performance report](synthetic-performance-report.md),
[Stage 8 execution plan](stage8-execution-plan.md).

## Engineering: READY (pending first Windows CI pass)

| Area | State | Evidence |
|---|---|---|
| Extraction (Rules E/T, compiled evidence) | Ready | C# suites on Windows; synthetic EF Core fixtures |
| Graph model (G0–G4, E replays, identities) | Ready | 10/10 invariants; tolerance 1e-12 checks |
| Leiden partitioning (deterministic, seeds 1–10) | Ready | Reproducibility tests, fresh-process replay |
| Accuracy metrics + matching | Ready | Fixtures A–E; failure-mode tests |
| Design-weighted estimation | Ready | Fixture C; coverage refusals tested |
| Writer/pair/set recovery | Ready | Fixture B; completeness scopes |
| Fixed-partition & rebuilt comparisons | Ready | Fixture D; hash-staleness guard |
| Robustness + size controls (1,000 shuffles) | Ready | Seed formula; size-multiset verification |
| Independent labels infrastructure | Ready | Validation, locking, blinding (Stage 6) |
| Paired descriptive statistics | Ready | No inferential tests by design |
| Evidence packages & replay | Ready | Hash trees; byte-identical replay Win+Linux |
| Formal gate | **Closed by design** | `formal` exits 1 with blocking reasons; no bypass |
| CI (Python ×2 OS, .NET, PowerShell 5.1+7, hygiene) | Added in this PR | First run pending on GitHub (see audit) |
| Performance at formal scale | Adequate (extrapolated) | ≤0.94 s graph build @2,000 classes synthetic; minutes-scale controls |

## Research prerequisites: BLOCKED (researcher actions only)

| Prerequisite | Owner | Blocks |
|---|---|---|
| Complete Stage 5 human validation (resume paused review on instruction) | Researcher | Trusted reference data everywhere |
| Decide D1 (metadata-only refs), D2 (Attach/AttachRange) | Researcher | Extraction rule finality |
| Decide D3 (Group 2 observation), D4 (Jellyfin cells + workload budget) | Researcher | Sampling finality |
| Decide D7 (matching policy, investigation window use) | Researcher | Formal scoring |
| Approve percentile interpolation + reviewer presentation seed | Researcher | Controls & review presentation |
| Reconcile D6 (version string vs fingerprint) | Researcher | Protocol identity hygiene |
| Approve + freeze protocol (D5), recompute fingerprint | Researcher | Any formal run |
| Issue separate Stage 8 authorization; bind trusted records; build reviewed scoring adapter | Researcher + future engineering | Execution |
| Create Todo/Jellyfin frames, labels, annotations (post-freeze) | Researcher + authorized sessions | Stage 8 sequence steps 1–4 |

## Protocol identity (unchanged in this audit)

- Status: `DRAFT — RESEARCHER REVIEW REQUIRED`
- Fingerprint: `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
- Verify anytime: `python -m analysis.verify_protocol` (also a CI step)

## What may safely proceed without human validation

- Windows CI closure for .NET/PowerShell jobs; Linux .NET evaluation if a
  runner with SDK 10 is provisioned.
- Larger synthetic stress fixtures (entity-sharing worst cases) and
  bounded-memory export rehearsals.
- Failure-injection rehearsals on fictional evidence packages.
- Documentation and thesis-outline work that asserts no empirical results.

## Exact verification commands (repository root)

```powershell
# Windows (researcher machine, venv + .NET SDK 10)
dotnet build PersistenceGraph.sln -c Release
dotnet test PersistenceGraph.sln -c Release
.\analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests
.\analysis\.venv\Scripts\python.exe -m analysis.verify_protocol
.\scripts\Complete-Stage7.ps1 -Mode SyntheticTest -OutputDir $env:TEMP\pg7-first
.\scripts\Complete-Stage7.ps1 -Mode Validate -InputDir $env:TEMP\pg7-first
.\scripts\Complete-Stage7.ps1 -Mode Replay -InputDir $env:TEMP\pg7-first -OutputDir $env:TEMP\pg7-second
```

```bash
# Linux (CI-equivalent Python path; no .NET/PowerShell without those runtimes)
python -m pip install -r analysis/requirements.lock.txt
python -m analysis.verify_protocol
python -m unittest discover -s analysis/tests
python -m analysis.benchmark_synthetic
python -m analysis.stage7 synthetic-test --output /tmp/pg7-first
python -m analysis.stage7 validate --input /tmp/pg7-first
python -m analysis.stage7 replay --input /tmp/pg7-first --output /tmp/pg7-second
python -m analysis.stage7 formal   # must exit 1: gate closed
```
