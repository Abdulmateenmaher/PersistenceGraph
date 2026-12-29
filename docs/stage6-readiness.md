# Stage 6 Readiness (summary)

Engineering readiness and research readiness are different claims. Stage 6
**engineering components are implemented and sandbox-tested**; formal
research execution is **not authorised** and no formal results exist.

## Current state

- Protocol: `DRAFT — RESEARCHER REVIEW REQUIRED`, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`
  (unchanged by Stage 6; verified by `analysis/verify_protocol.py` and the
  `preflight`/`gate-check` CLI modes).
- Formal execution gate: **blocked** (DRAFT status + `researcher_approval`
  false). The 140-attempt plan exists only as a dry run
  (`scripts/Complete-Stage6.ps1 -Mode Plan`); `execute_formal_plan` raises
  `FormalExecutionBlocked` and has no bypass.
- Researcher decisions D1–D7: all still `PENDING_RESEARCHER`
  (`docs/stage5-researcher-decisions.md`). In particular D4 (`k`) is computed
  from the acquired Jellyfin frame at sampling time — never assumed — and the
  pilot median `m` must be supplied from genuine Stage 5 timings.
- Stage 5 human validation: **deferred and preserved**. File 3 stays paused
  (7m10s); Stage 6 does not resume, reset, regenerate or score it.
- Windows verification: **pending** (no .NET/PowerShell in the authoring
  sandbox). Exact commands: `docs/stage6-local-verification.md`.

## Generate the live readiness report

```powershell
powershell -ExecutionPolicy Bypass -File scripts\Complete-Stage6.ps1 -Mode Readiness -OutputDir "artifacts\stage6"
# or: python -m analysis.stage6 readiness --output artifacts/stage6/readiness
```

The report separates PASS/FAIL engineering checks from
BLOCKED_BY_PROTOCOL / PENDING_RESEARCHER / DEFERRED / PENDING_LOCAL_EXECUTION
items, and always records `formal_execution_authorized: false` while the
protocol is DRAFT.

## What remains before formal experiments

1. Researcher adjudicates D1–D7, then explicitly approves and freezes the
   protocol (D5) — a new fingerprint incident only if protocol JSON changes.
2. Stage 5 human review is completed by the researcher (unchanged workflow).
3. Windows battery in `docs/stage6-local-verification.md` passes locally.
4. Formal sampling inputs exist: acquired Jellyfin frame (hence observed
   `k`), measured pilot median `m`, budget `B`; Todo handler census confirmed.
5. Only then may a separately authorised session acquire/build/extract the
   pinned Todo (`daf46a6d…`) and Jellyfin (`17c3d43e…`) revisions and run the
   140 planned attempts through the Stage 3/4 pipelines.
