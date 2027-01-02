# PersistenceGraph | Final execution handover

**Checkpoint 2027-01-02 · Registered locally · 0 of 140 formal attempts started.** R01 explicitly instructed “Stop before acquisition.” Both formal source trees are still absent. Preserve that stop until R01 explicitly lifts it. The handover itself grants no permission. No tests or experiments are needed to read this checkpoint.

## Next action and startup prompt

> Read D:\xps\Documents\Thesis\PersistenceGraph\FINAL_EXECUTION_HANDOVER.md. Verify the frozen rc.2 files, F/S/V/R records and existing registration read-only. Preserve all evidence. Do not rerun tests or register again. If everything matches, ask me only whether to lift the stop and acquire both pinned repositories up to the provenance gate. Do not acquire anything without my explicit instruction.

If R01 already lifts the stop in the new message, honor that scope without asking again. After acquisition, report both actual revisions and the missing evidence paths. Do not populate human decisions.

## Authoritative locations

- Working repository **D:\xps\Documents\Thesis\PersistenceGraph** — feature/stage8-formal-adapter at `dfd806d31413e676f341982515e8a34bf8100c81`. Keep local changes. Earlier handovers, AGENTS status, pending templates and the draft protocol in this tree predate the completed decisions.
- Active tools relative to this repository **review\private\rc2-a1** — workflow.py, prepare.py, publication.py, adapter.bundle, governance.patch and DECISION.md. The later decision sheet and inspection view are in `review\private\rc2-frozen\DECISIONS.md` and `V-inspection.html`.
- Sole registered run root **C:\Users\MOF\Documents\PG8-rc2**. Existing checkout **C:\Users\MOF\Documents\PG8-rc2\framework** on preparation/stage8-rc2-a1. Preserve sibling `registration` logs. No second root, merge, push, reset or re-registration.
- Approved proposal **C:\Users\MOF\Pictures\Abdulmatin_Maher_MSCS_Proposal_v3_Final.pdf**. SHA-256 `ea8deffb752c4de42d556b7c21fbf707a4a920e5a6ccc81c7fe738dacabf875e`.
- Verification base **C:\Users\MOF\Documents\PersistenceGraph-Verification**. Frozen protocol **C:\Users\MOF\Documents\PersistenceGraph-Verification\D5-frozen-1.0.0-rc.2\protocol**. Its parent directory contains `identity.json`, `manifest.json`, `D5.json`, `A1.md`, `A1-decision.json` and `execution\` with Checklist.md, Adapter-specification.md, Authorization-request.md and blank-C11.csv. Use this frozen copy for science and eligibility.
- Frozen rc.2 fingerprint `19c2b000f5eaf30b49ac48c0d79e84e401bb7fd9889102350fc1b7482491500f`. Approved pre-freeze candidate in `approved\protocol` fingerprint `5e5c14bfb78aeafd1fd803b06ede0279210ebe8b4238fa01f5ef4674831172a2`. Preserve original `D5-frozen-1.0.0-rc.1-20270102` under the verification base, fingerprint `d9b63c8ae60ded26416718165a06b1a530d4d8f4e51de8ffa4327a96b4f61321`.

## Completed decisions and adapter identity

Decision directory **C:\Users\MOF\Documents\PersistenceGraph-Verification\Stage8-A1-decisions**. SHA-256 values appear in the read-only block below. Use the actual records over any pending copies.

| Decision | Record | Meaning |
|---|---|---|
| F | freeze.json, identical to frozen D5.json | R01 approved the successor freeze including prospective A1. Freeze alone confers no run permission. Keep formal_execution_authorized false in the frozen identity. |
| S | authorization.json | R01 confirmed formal-study clearance and conditional execution for A and B only. No substitution, external publication or release. No separate institutional attestation was supplied. |
| V | review\review.json, review\bindings.json and review\evidence\ | R01 personally accepted all five checks without exceptions. Existing evidence includes 40 + 11 + 1 fixture checks. Record AI assistance and absence of independent human software review as limitations. |
| R | review\R-request.md and review\registration.json | R01 authorized one direct local child, changing only the empty TRUSTED_ADAPTERS registry to the V digest. Completed. The explicit acquisition stop still applies. |

A1 applies only to rc.2 technical acceptance. Research questions, formulas, case pins, sampling, metrics and human evidence remain unchanged. A1.md SHA-256 `a23a1a6e5bbbb11da2542df99fa8a92c1beb9acebe0117fd0d67f21ecb79fe61`.

- Preserved Candidate 03 `d0cd3db0260f4ae82a9dd07edaaf0fef935c7c7e`. Accepted A1 adapter `0285f9657187ead3dd278ae826aad5b1db85e6ce`, tree `fddd6c1052c44f2f49df3632b3c89f6f073e4f38`.
- Registered child `5cb1b164ce230775960b7ddcce02c6ddc03be650`, tree `eaf20167c0ae4f795302992b172322466b26c077`. Only `analysis/persistence_graph/stage8_cases.py` changed. The V file hash is the trusted registry value.
- External receipt under the verification base in `Stage8-A1-custody-rc2\registration-e281b1f41460758722b55072f0a93b3aecb4863fdc6638fc91da753c80671d9f.json` binds workspace, commit, order, review and both scripts. Preserve the entire custody directory.

## PowerShell 7 | read-only checkpoint

Use the original isolated Windows environment, CPython 3.12.10, igraph 0.11.9, .NET SDK 10.0.402 and Git. Keep credentials out of the execution environment. Run this block first in the same shell as any later authorized command. Stop on a mismatch and preserve the observed state.

~~~powershell
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'D:\xps\Documents\Thesis\PersistenceGraph'
$py = (Resolve-Path -LiteralPath '.\analysis\.venv\Scripts\python.exe').Path
$tools = (Resolve-Path -LiteralPath '.\review\private\rc2-a1').Path
$base = 'C:\Users\MOF\Documents\PersistenceGraph-Verification'
$freeze = Join-Path $base 'D5-frozen-1.0.0-rc.2'
$decisions = Join-Path $base 'Stage8-A1-decisions'
$review = Join-Path $decisions 'review\review.json'
$order = Join-Path $decisions 'review\registration.json'
$run = 'C:\Users\MOF\Documents\PG8-rc2'
$code = Join-Path $run 'framework'
$digest = 'e281b1f41460758722b55072f0a93b3aecb4863fdc6638fc91da753c80671d9f'
$receipt = Join-Path $base "Stage8-A1-custody-rc2\registration-$digest.json"
function Assert-PersistenceGraphDigest($file,$expected) {
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) { throw "Hash mismatch $file" }
}
Assert-PersistenceGraphDigest "$freeze\manifest.json" '359a300343860185b38c444d9567623088a1bba84046786fd29315a729eb7373'
$manifest = Get-Content -Raw -LiteralPath "$freeze\manifest.json" | ConvertFrom-Json -AsHashtable
foreach ($entry in $manifest.GetEnumerator()) {
    Assert-PersistenceGraphDigest (Join-Path $freeze $entry.Key) $entry.Value
}
Assert-PersistenceGraphDigest "$decisions\freeze.json" 'dbe6b02f3865103b79aaa83cf07fde44041a18dcf30ec1876f3dbf1f6161c166'
Assert-PersistenceGraphDigest "$decisions\authorization.json" '6466f1f54c8530ddf4ba2e1ac8f33e0b0922036601163e40381b3c100bf8c089'
Assert-PersistenceGraphDigest $review $digest
Assert-PersistenceGraphDigest $order '76ecba2674ccff82fb9bd8e520feec22cd4ed69a279e80bb541d633361930e7c'
Assert-PersistenceGraphDigest $receipt '33ca090e354d208c348df716e1b8087ae9337498d0067ebf8651ac3b3e1b8628'
Assert-PersistenceGraphDigest "$tools\workflow.py" 'bd9734a451d18b9b9641cf380335b05bbd97fc4e2827f439a050d71cdbe84ed0'
Assert-PersistenceGraphDigest "$tools\publication.py" '4ab2129bc0e79fa885d0699dc003b89b1927c6de97b8de8b3e838abb6f77f560'
Assert-PersistenceGraphDigest "$tools\prepare.py" '9d42e945807b65775472a1bb5a315e7eee70ff0a6c50fdc73412b6080c93b62b'
Assert-PersistenceGraphDigest "$tools\adapter.bundle" '9f20c6373586cb1aedf56cd3235959cfbf63003fd53ced885d1bc3feeefe3065'
$ids = git -C $code rev-parse HEAD 'HEAD^' 'HEAD^{tree}'
if ($LASTEXITCODE -ne 0 -or ($ids -join ' ') -ne '5cb1b164ce230775960b7ddcce02c6ddc03be650 0285f9657187ead3dd278ae826aad5b1db85e6ce eaf20167c0ae4f795302992b172322466b26c077') { throw 'Registration mismatch' }
$changes = git --no-optional-locks -C $code status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $changes) { throw 'Check registered working tree' }
Get-ChildItem -Force -LiteralPath $run
~~~

At this checkpoint expect only framework and registration. If case folders already exist, inspect progression and any worker before resuming. Never start a competing worker. For a separate non-acquiring authority validation if needed, `& $py -I -B "$tools\prepare.py" order` checks the existing decisions using a temporary checkout. It does not issue R. The live controller also checks admission.

## Exact live command | blocked until R01 lifts the stop

The controller acts on **both** cases. The following PowerShell block is the command for acquisition, then the same command for each evidence-driven resume, including extraction, attempts and integrated validation. No phase selector exists. It advances through every ready phase. For acquisition alone require an untouched run root containing only framework and registration, with no inputs staged. Never run this block for a status check.

~~~powershell
& $py -I -B "$tools\workflow.py" --execute --root $run --review $review --order $order
if ($LASTEXITCODE -ne 0) { throw 'Controller stopped. Preserve all logs and inspect the cause.' }
~~~

Read the last message even on exit 0. `Paused for evidence` indicates an incomplete run. Follow the printed paths. No manual clones, operator flags, separate extraction jobs, ad hoc attempt loops, old prep launchers or draft Stage 8 CLI. Never rerun a completed release just to validate it.

| Case | Detached origin and revision | Project under A\src or B\src |
|---|---|---|
| A · CleanArchitecture Todo | https://github.com/jasontaylordev/CleanArchitecture · `daf46a6d250f85cf27e0489229f05cd3ccdde891` | src/Web/Web.csproj |
| B · Jellyfin | https://github.com/jellyfin/jellyfin · `17c3d43ebed013d8f4463dcc45dd5fa616d9f9ab` | Jellyfin.Server/Jellyfin.Server.csproj |

## What unlocks each invocation

All paths below are under the run root. Use each case's own `A\inputs` or `B\inputs`. Consult `review\private\prep-d0cd3db\OPERATIONS.md` only for the human evidence fields and recovery details. Its earlier approval and startup instructions are superseded. Use the rc.2 launcher and frozen checklist if anything differs.

1. **Acquisition → provenance pause.** The launcher verifies admission and acquires both pins. Preserve origin, revision, cleanliness and submodule logs. Check licence, owner and real workflows. Supply `provenance.json` with owner, licence_path, licence, licence_sha256, redistribution and workflow_evidence. Stop on discrepancies. Respect any narrower resume scope.
2. **Build → screening pause.** Resume for restore and two controlled Release builds. Preserve dependency hashes and logs. R01 records `screening.json` with revision, reviewer, date, appendix_c_accounted and exposures (path, who, when, reason). Include Appendix C and prior inspections. For A verify known_handlers with eight Todo paths and one weather path. Account for the four documented Jellyfin classes.
3. **Extraction → coverage pause.** Resume for both Roslyn passes, eligibility checks and prediction locks. If eligibility fails, stop before outcomes and follow the frozen fallback. R01 checks generated `coverage.json` against all exposures and provides `reconciliation.json` with reviewer R01, ISO date, coverage_sha256 and truthful complete flag. Resolve omissions before drawing.
4. **Draw → blinded human review.** Resume for the Todo census and stratified Jellyfin draw. Preserve the four-cell rules, 900-minute basis and separate selection (13013) and presentation (27017) seeds. No substitution or backfill. Give R01 separate copies of `blinded\A` and `blinded\B` only. Return each whole completed copy under its own `inputs\returned`. Only review-form.csv and timing-form.csv may change. R01 records real decisions, negatives, uncertainties, timing, pauses and exposures. No AI classification, prefill or inferred times.
5. **Originals → reference lock.** Resume to lock both returns. R01 uses `evidence-index.json`, original decisions, frame and bulk audit to supply `judgments.json` per the field contract, including exposure reconciliation, adjudications, bulk targets, indirect evidence, possible files and module decisions. The controller derives `supplement.json`. Resolve conflicts before partition access. Supplying complete evidence and resuming can immediately launch the full formal schedule.
6. **References → attempts → score → replay → release.** Under the permitted scope resume with the same command. Frozen `execution\blank-C11.csv` defines 70 slots per case, seeds 1–10 × SG0, TG1, TG2, TG3, TG4, EG1, EG2. G0 is shared. There are 140 initial slots, with no guarantee of 140 successes. Keep unavailable layers, failures and retries distinct. Never redistribute weights. Preserve `G2 − G1 = 0.25(Q − P)` and distinguish zero from missing.
7. **Validation and custody.** The same invocation verifies stage lineage and artifacts, scores, replays in a fresh process and verifies private releases. Check the final `Private releases verified` message, both cases' `release\NNNNN\result`, results.json, C11.csv and attempts.csv against the 140 initial IDs and any additional retry history. Preserve the private thesis derivatives, archives and external custody receipts. Reconcile limitations and privacy before writing results. No external sharing under S.

For interruptions keep all logs, partial directories and receipts. Confirm the worker has stopped before following a printed recover-NNNNN.json request. A terminal failure requires documented retention via `retain-<tip>.json` or justified corrections via `corrections-<tip>.json` as directed. Never overwrite an attempt, discard a failure or silently change a pin.

## Existing writing and evidence

- `C:\Users\MOF\Downloads` contains PersistenceGraph_Thesis_Citation_Draft (2).docx (early chapters), Bakhtar_University_MSCS_Thesis.docx (template), PersistenceGraph_Citation_Evidence_Register (2).md and PersistenceGraph_Cumulative_Reference_Library (1).bib.
- Repository `review\private\prep-d0cd3db` contains Chapters-3-4-D5.docx, Chapters-3-4-D5.pdf, TRACEABILITY.md and layouts\. Preserve these pre-A1 drafts. In a successor describe A1, R01 responsibility and the independent-review limitation, then add only verified formal findings, discussion and conclusions for supervisor review.
- Under the verification base, `Thesis-Chapters-3-4-20270102` contains Chapters-3-and-4.docx, Crossing-by-seed.svg and outputs\pilot-20270102\Pilot-and-workload.xlsx. See also `PersistenceGraph-complete-status-20270102.md`.
- Original rc.1 folder holds Decision-register.json, pilot\, archive\evidence\pilot and archive\evidence\calibration. Keep completed D1–D7, CAL01 and MyMeetings human validation separate from formal outcomes. Do not reopen timers or reclassify pilot files.
- Repository `review\private\final-839e374` holds candidate-03\, work\ and Stage8-review-d0cd3db0260f.zip. Active tools hold `verification\assurance.md` and `verification\fixtures\tests.json`. Existing fixture results establish technical behavior only. Preserve original data and private materials locally.
