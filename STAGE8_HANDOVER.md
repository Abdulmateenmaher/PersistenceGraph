# Stage 8 handover · 31 December 2026

Stage 8 engineering is implemented on branch `arena/3228ddf1-persistencegraph`
from `8277c4bcbf4f6fc2ff9ea947454ec0691dbb7a8e`. All work is synthetic and
decision-independent. Protocol status, fingerprint, mathematical definitions
and the protected Stage 5 checkpoint are unchanged. **Formal execution remains
BLOCKED_BY_PROTOCOL.**

## Read first

1. [Agent guide](AGENTS.md), [framework architecture](docs/framework-architecture.md),
   [local execution guide](docs/local-execution-guide.md).
2. [Stage 8 engineering report](docs/stage8-engineering-report.md),
   [research readiness report](docs/research-readiness-report.md),
   [final researcher decision checklist](docs/final-researcher-decision-checklist.md),
   [human-validation resume procedure](docs/human-validation-resume-procedure.md),
   [experiment execution checklist](docs/experiment-execution-checklist.md),
   [thesis results export guide](docs/thesis-results-export-guide.md).
3. Historical: [Stage 7 handover](STAGE7_HANDOVER.md) and
   [pre-experiment readiness](docs/pre-experiment-readiness.md).

## Implemented

- `analysis/persistence_graph/stage8_{cases,pipeline,ledger,orchestration,statistics,export,archive,readiness}.py`
  and `analysis/stage8.py` CLI (preflight, readiness, plan, synthetic-test,
  resume, validate, replay, report, formal).
- `scripts/Complete-Stage8.ps1` (pure ASCII, BOM-less, PS 5.1-safe) with
  Preflight, Readiness, Plan, SyntheticTest, Validate, Replay, Report, Resume.
- 29 new Python regression tests across `test_stage8_cases.py`,
  `test_stage8_pipeline_and_ledger.py`, `test_stage8_integration.py`,
  `test_powershell_stage8_script.py`.
- Consolidated documentation and decision table; no protocol JSON modified.

## Verified (sandbox: CPython 3.11.2, igraph 0.11.9, Linux)

- `python -m unittest discover -s analysis/tests`: **522 tests, OK (skipped=13)**.
- `python -m analysis.verify_protocol`: valid, fingerprint
  `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`.
- Stage 7 synthetic-test 70/70, validate VALID, replay IDENTICAL, formal exit 1.
- Stage 8 synthetic-test 140 attempts / 148 files; validate VALID; replay
  IDENTICAL; `--max-attempts 40` → INTERRUPTED → resume reproduces the
  byte-identical full package without editing the partial original; report
  emits 14 CSV families + JSON + Markdown + 3 vector SVG charts; archive copies
  148 files with source unchanged; `formal` exits 1 with 8 blocking reasons.
- Not run here (no runtimes in sandbox): `dotnet` Release build/test and live
  Windows PowerShell 5.1/7 execution. Run the commands in
  `docs/local-execution-guide.md` on the researcher machine.

## Protected work

Pilot `20261228_122615`, MyMeetings `91c8ef24…`: historically reported in
`STAGE7_HANDOVER.md` as files 1–2 complete, file 3 paused at 7m10s, files 4–9
unstarted, but **unverified in this Linux sandbox** (protected `C:`/`D:` trees
inaccessible). The zero-decisions / nine-missing-durations counts in
`PROGRESS.md` (2026-12-29) describe a separate disposable Windows review copy,
not the original protected review — see
`docs/human-validation-resume-procedure.md`. Do not resume the timer, reset state,
regenerate the sample, prefill forms, classify research files or generate
human durations without explicit researcher confirmation. D1–D7, percentile
interpolation and reviewer presentation seed remain pending; no defaults were
introduced and the protocol was not frozen.

## Next step

Researcher decisions and human validation first; then D5 freeze, separate
Stage 8 authorization and a separately reviewed trusted adapter. Stage 9
interpretation follows authorized empirical verification.
