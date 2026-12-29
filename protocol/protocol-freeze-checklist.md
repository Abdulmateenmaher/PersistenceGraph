# Protocol Freeze Checklist

Status: **DRAFT — RESEARCHER REVIEW REQUIRED**
Fingerprint: `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` (0.5.1-draft)

> The protocol is **not** approved and **not** frozen automatically. Each item below must
> be resolved by the researcher. No tool or agent marks the protocol frozen or signs off.

## Technical verification

- [ ] Review 79 vs 82 synthetic structural call site difference (EF Core fluent configuration expressions). Decision required (see `docs/stage5-researcher-decisions.md` D1).
- [ ] Run `scripts\setup-pilot.ps1` on Windows and verify exact commit `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`.
- [ ] Run `scripts\build-pilot.ps1` and confirm clean Release build logs.
- [ ] Run `scripts\run-pilot.ps1` and verify extraction, graph, and Leiden outputs.
- [ ] Verify `MeetingMemberCommentLikeRepository.cs` (two explicit write sites and one read, one writer relationship per rule).

## Human review

**DEFERRED.** All D1 through D7 decisions are pending. Retain existing evidence and wait for explicit resumption.

- [ ] Complete the timed manual review of the selected pilot files using
  `scripts\Complete-Stage5.ps1 -Mode Guided` (or the timer + forms manually).
- [ ] Validate the forms in `Completed` mode: `scripts\Validate-PilotReviewCsvs.ps1 -Mode Completed`.
- [ ] Record the AI-assistance / repeat-review disclosure
  (`docs/stage5-review-disclosure-template.md`) with the review.
- [ ] Run `scripts\calculate-pilot-workload.ps1` with actual timing data (k-independent statistics).
- [ ] Approve the matching rule and tolerance before any comparison (D7).
- [ ] Run reconciliation after the review is validated and preserved:
  `scripts\reconcile-pilot-review.ps1` with an explicitly approved tolerance.

## Workload and sampling

- [ ] Resolve D4 by documenting whether to approve the rule now and defer observed k to Stage 6. No value can be assumed.
- [ ] Review the Group 2 observation (exactly one eligible Group 2 file). Decision required (D3).
- [ ] Approve the 0.5.1-draft `Attach`/`AttachRange` correction. Decision required (D2).

## Protocol finalization

- [ ] Run `scripts\verify-protocol.ps1` (or `python -m analysis.verify_protocol`) and record the SHA-256 fingerprint.
- [ ] Run `scripts\Complete-Stage5.ps1 -Mode Readiness` and review `stage5-readiness.md`.
- [ ] Resolve the protocol version-label discrepancy (D6) if the researcher wishes the
  `protocol_version` string to match the change log (note: this changes the fingerprint).
- [ ] Confirm whether repeat timing is acceptable for workload planning and record any required supervisor determination.
- [ ] Researcher signs off and explicitly approves the freeze before Stage 6 begins.
