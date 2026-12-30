# Final engineering audit — pre-experiment readiness

Independent audit of Stages 1–7 engineering, 29 December 2026. Scope: code,
tests, evidence flow and validity controls. Out of scope (by researcher
decision): Stage 5 human validation (DEFERRED), decisions D1–D7 (PENDING),
protocol freeze, and any formal Todo/Jellyfin execution. Compliance mapping
is in [research-traceability-matrix.md](research-traceability-matrix.md);
measurements in [synthetic-performance-report.md](synthetic-performance-report.md).

## Verdict

The framework is **ready to support authorized Stage 8 preparation** and
**correctly refuses formal execution today**. No confirmed defect affecting
scientific outputs remains open. Two portability defects were found and fixed
during this audit cycle; both are test-harness issues, not methodology changes.

## Confirmed defects (fixed)

| ID | Severity | Defect | Fix | Evidence |
|---|---|---|---|---|
| F1 | Medium (portability) | `analysis/stage7.py` called `Path.is_junction()` directly; absent before Python 3.12, so the Stage 7 CLI crashed on Python 3.11/Linux (PR #18) | `getattr(..., "is_junction", lambda: False)` at both sites, matching Stage 6 modules | Integration suite green on 3.11 + 3.12 |
| F2 | Medium (CI reliability) | .NET-dependent Python tests gated on *presence* of any `dotnet`; on machines/CI images with an older default SDK they would **fail** building net10.0 projects instead of skipping | Version-aware SDK-10 gate (`_dotnet10`, `_sdk10_present`) in `test_stage6_evidence.py`, reused by `test_partition_pipeline.py` | 3 new parser tests; e2e still runs under SDK 10 on the researcher machine |
| F3 | Low (docs) | `STAGE7_HANDOVER.md` missing while four documents linked to it; one stale pre-push clause after PR #18 merged | Handover created (PR #18), stale clause corrected in this PR | Link check by inspection |
| F4 | Medium (CI hermeticity) | Extraction-to-partition e2e test relied on obj/ assets from a developer machine; clean CI checkout → 45 compile errors, extraction empty | Test restores the fixture project before extracting (mirrors `record_replay`) | All 4 Python CI jobs green; sole failure fixed |
| F5 | Medium (CI portability) | PowerShell CI job invoked `& Complete-Stage7.ps1` directly; runner execution policy blocks it before any output | Invoke via child `powershell/pwsh -ExecutionPolicy Bypass -File` (as the runtime workflow tests already did) | Both-host Stage 7 wrapper job green |

No other defects were confirmed. Failure-mode probes (invalid JSON evidence,
missing payload/lock files, missing directories, stale rescoring hashes,
empty sampling frames, out-of-draw observations, unapproved matching
policies) all behave as designed — see `test_stage7_failure_modes.py` (9 tests).

## Research validity audit

**Circular evaluation (RQ1).** The Q layer optimizes shared-writer
co-location, so writer separation alone can never serve as evidence of
architectural improvement — and the code/docs treat it that way. Structural
crossing is counted in resolved call sites (unaffected by Q); architectural
agreement uses independently locked labels that never enter graph
construction (`build_layers` consumes extraction inputs only); size controls
separate community-size effects; extraction accuracy is scored against
independent annotation, not graph output. Writer-separation rates are
labelled optimization-related in every report. Residual risk is human, not
computational: the same researcher frames cases and later reads partitions.
Blinding, presentation shuffling and locks (Stage 6) mitigate but cannot
eliminate confirmation bias — a protocol limitation to carry into the thesis
threats-to-validity section, not a code defect.

**Prediction leakage.** Matching keys are full-span (file+span+owner+context+
mapped type) with one-to-one assignment; predictions are never decisions;
duplicate IDs/files outside scope raise. Reviewer packages are generated
without predictions and sealed (`review_lock.scan_for_leakage`). Stage 7
identity binds code hash + protocol fingerprint + fixture hash, and
`validate` rejects any byte-level tampering, including rehashed summaries
(regression-tested).

**Sampling bias.** Four-cell design with per-cell weights w=N/n; census cells
weight 1; known examples excluded and reported. `estimate()` refuses
population totals when any nonempty cell is unsampled or nonresponding
(`unavailable` + reason) — conservative by design. Ratio estimates are not
claimed unbiased, and no variance/CI is computed for weighted totals because
none is approved. Joint inclusion probabilities for writer *pairs* are not
assumed; pair recovery is reported only on the reviewed population.

**Denominators.** Every rate carries numerator, denominator, status and
reason; undefined values are `null` with a machine-readable reason, never 0.
Site counts, edge counts, writer counts, pair counts and entity counts are
kept in separate fields and never substituted (Fixture E + leakage tests).

**Pseudoreplication.** Unit of analysis is the case (one application
revision); seeds are matched repetitions. `UNIT_OF_ANALYSIS` is explicit in
code, contrasts pair only successful same-seed attempts, and a codebase-wide
scan confirms **no significance tests, p-values or confidence intervals are
computed anywhere**. Permutations describe allocation variability only.

**Size-preserving randomization.** Shuffles permute the membership vector, so
the community-size multiset is preserved by construction and re-verified per
shuffle; seeds follow 1,000,000 + 10,000a + 100g + s with validated ranges;
g∈{0,1,2} (G0/G1/G2), s∈1..10.

**Reproducibility.** Canonical JSON encoding, SHA-256 hash trees, membership
fingerprints, and fresh-process replay byte-identity verified on Windows
(Python 3.12) and Linux (Python 3.11) — including under `PYTHONHASHSEED=random`.

## Limitations requiring researcher decisions (not defects)

1. **D1–D7 pending** — metadata-only references, Attach/AttachRange, Group 2
   observation, Jellyfin nonempty cells/workload, protocol approval/freeze,
   version-string discrepancy (fingerprint is authoritative), reconciliation
   policy. Code requires explicit synthetic policies and refuses formal
   scoring meanwhile; no defaults were silently chosen.
2. **Percentile interpolation** — implemented as a declared synthetic choice
   (`rank = p·(n−1)` linear); formal use needs approval.
3. **Reviewer presentation seed** — unapproved; infrastructure supports it.
4. **Nonresponse rule** — any nonresponse makes the whole weighted estimate
   unavailable. Cell-level reweighting alternatives would be a methodology
   change requiring proposal amendment.
5. **Label independence** — architectural reference labels do not yet exist
   for Todo/Jellyfin; creating them is deferred human work.

## Performance summary

See [synthetic-performance-report.md](synthetic-performance-report.md).
Headlines: Leiden partitioning is negligible (≤0.02 s at 3,000 nodes);
graph construction scales with entity-sharing pair counts (0.94 s at 2,000
classes under dense synthetic sharing); the full synthetic Stage 7 pipeline
takes 2.8 s and ~11 MiB traced Python memory. Formal-scale cost is dominated
by 1,000-shuffle control recomputation and extrapolates to minutes, not hours.

## CI status

`.github/workflows/ci.yml` adds four jobs (Python 3.11/3.12 × Ubuntu/Windows
with locked deps + protocol verification + full suite; .NET 10 Release
build/test on Windows; Stage 7 wrapper under PowerShell 5.1 **and** 7;
hygiene guards) with `contents: read` permissions. The first full run was
**green on all seven jobs** (29 December 2026, after two CI-only fixes that
the local runs could not reveal: the extraction-to-partition test now
restores the EF Core fixture in clean checkouts — without restore the
extractor reported 45 compile errors — and the PowerShell job invokes the
wrapper via `-ExecutionPolicy Bypass -File`, since runner policy blocks
direct `& script.ps1` invocation). Failures publish their tails as
annotations because this sandbox cannot download Actions logs/artifacts
(blob-storage egress), which remains a local-diagnostic limitation only.

## Remaining Windows verification

1. ✅ First green CI run for the `dotnet` and `powershell` jobs (closes the
   Stage 6/7 handover gap "Linux .NET unverified" by documenting Windows CI;
   Linux .NET itself remains unevaluated and is not needed by the workflow).
2. One local Windows pass of both test suites at the merged HEAD (manifest
   hashes change with HEAD by design; compare fresh directories only).
3. ✅ Runtime PowerShell tests inside the Python-Windows CI job executed
   green in the same run.

## Bottom line

Engineering: **READY** (Windows CI pass complete). Research execution:
**BLOCKED_BY_PROTOCOL** until human validation completes and D1–D7 are
resolved by the researcher. See [pre-experiment-readiness.md](pre-experiment-readiness.md)
and [stage8-execution-plan.md](stage8-execution-plan.md).
