# Stage 7 handover · 29 December 2026

Stage 7 engineering is implemented, merged to `main` as PR #17 (`82b8eb9`), and independently re-verified on Linux. This session worked on branch `arena/47888f7f-persistencegraph` from `82b8eb9` and added one portability fix, one static PowerShell contract test and this handover; that work was merged to `main` as PR #18 (merge commit `ed8be79`). A later final-audit session (`arena/f70ce6d0-persistencegraph`) added CI workflows, synthetic benchmarks, failure-mode tests and the pre-experiment audit documents listed in [docs/pre-experiment-readiness.md](docs/pre-experiment-readiness.md). The D: research checkout line (`feature/stage7-metrics-validity-controls` from the verified `e882873` integration) remains authoritative for the Windows machine. Do not pull `origin/main` over either local history.

## Read first

1. [Agent guide](AGENTS.md), [current progress](PROGRESS.md) and [Stage 7 readiness](docs/stage7-readiness.md).
2. [Traceability and engineering report](docs/stage7-engineering-report.md), [metric definitions](docs/stage7-metrics.md), [validity controls](docs/stage7-validity-controls.md) and [local verification](docs/stage7-local-verification.md).
3. [Stage 6 handover](STAGE6_HANDOVER.md) is historical. The accepted proposal PDF SHA-256 is `683fdafae9ab109e3e673133debb3efaf220abbf23389c789686f99a3fbf93cd` (49 pages, sections 4.8–4.9 and Appendix C govern Stage 7).

## Completed and verified

Stage 7 reuses the Stage 5/6 locks, sampling, diagnostics and statistics, and adds: one-to-one full-key operation matching with micro/macro and file-level accuracy (`accuracy.py`); design-weighted N/n estimates with explicit undefined reasons (`sampling_estimates.py`); distinct writer, unordered writer-pair and exact writer-set recovery with completeness scopes (`writer_recovery.py`); fixed-partition rescoring with membership fingerprints (`rescoring.py`); robustness, pair-frequency and size-preserving randomized controls (`robustness.py`); the closed synthetic evaluator, hashed evidence package and replay validator (`stage7_inputs.py`, `stage7_evaluation.py`, `stage7_reporting.py`, `analysis/stage7.py`); and the six-mode PowerShell wrapper (`scripts/Complete-Stage7.ps1`, no formal mode exists in its `ValidateSet`).

Windows (prior session, at code commit `2c1922b`): Release build clean, 64 C# + 474 Python = 538 tests passed, all six modes on PowerShell 5.1 and 7, fresh-process replay byte-identical. Linux (this session, Python 3.11.2, igraph 0.11.9 / C 0.10.16): 469 passed, 12 skipped (platform-gated .NET/PowerShell tests), 0 failed. `synthetic-test` produced 70/70 attempts, 30 controlled partitions and 19 files; `validate` returned VALID; `replay` under a fresh process with `PYTHONHASHSEED=random` returned IDENTICAL with all 19 files byte-identical. Acceptance fixtures A–E hold: A gives TP/FP/FN 3/1/2 with P 0.75, R 0.60, F1 2/3; B gives writer 2/1/1 and pair 1/2/2; C gives estimated 52/16/22; D preserves the partition hash under rescoring; E keeps undefined values explicitly unavailable.

One defect was found and fixed here: `analysis/stage7.py` called `Path.is_junction()` directly, which does not exist before Python 3.12. Both sites now use the Stage 6 `getattr(..., "is_junction", lambda: False)` convention; Windows behaviour is unchanged. Because identity binds code hashes, manifest values change with any code commit — always compare two fresh directories from the same checkout and runtime, never against a recorded hash from another commit.

## Protected work

The pilot run `20261228_122615` stays pinned at `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`: files 1–2 complete, file 3 paused at 7m10s, files 4–9 unstarted. This Linux session cannot access the D:/C: protected trees and did not touch them; the repository protocol was verified instead: `DRAFT — RESEARCHER REVIEW REQUIRED`, fingerprint `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`, unchanged. Do not resume the review, reset the timer, regenerate the sample or inspect deferred files. D1–D7, the reviewer presentation seed and the percentile interpolation convention remain pending researcher decisions; no defaults were introduced for them.

The formal gate was re-verified closed: `python -m analysis.stage7 formal` exits 1 with nine blocking reasons and there is no bypass or force flag. Synthetic execution accepts only the built-in fictional fixture in isolated directories outside the repository.

## Next independent development

Safe without human validation: verify the .NET SDK build/tests on Linux (not yet done — no SDK in this sandbox), larger generated stress fixtures, bounded-memory export tests, and rehearsal of missing/inconsistent evidence with fictional records. Stage 8 formal execution stays blocked until human validation completes and the researcher resolves D1–D7, freezes the protocol and separately authorizes formal work. Stage 9 interpretation follows any authorized empirical verification.

```powershell
git status -sb
git log --first-parent -5 --oneline
.\analysis\.venv\Scripts\python.exe -m analysis.verify_protocol
.\analysis\.venv\Scripts\python.exe -m unittest discover -s analysis/tests
.\scripts\Complete-Stage7.ps1 -Mode Preflight
.\scripts\Complete-Stage7.ps1 -Mode SyntheticTest -OutputDir $env:TEMP\pg7-first
.\scripts\Complete-Stage7.ps1 -Mode Validate -InputDir $env:TEMP\pg7-first
.\scripts\Complete-Stage7.ps1 -Mode Replay -InputDir $env:TEMP\pg7-first -OutputDir $env:TEMP\pg7-second
```

On Linux the equivalent module entry is `python -m analysis.stage7 <mode>` with lowercase hyphenated modes (`synthetic-test`); `--output` must be a new isolated directory outside the repository.
