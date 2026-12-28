# Protocol Freeze Checklist

Status: **DRAFT — RESEARCHER REVIEW REQUIRED**

- [ ] Review 79 vs 82 synthetic structural call site difference (EF Core fluent configuration expressions).
- [ ] Run `scripts\setup-pilot.ps1` on Windows and verify exact commit `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`.
- [ ] Run `scripts\build-pilot.ps1` and confirm clean Release build logs.
- [ ] Run `scripts\run-pilot.ps1` and verify extraction, graph, and Leiden outputs.
- [ ] Verify `MeetingMemberCommentLikeRepository.cs` (expected: 2 operation sites, 1 distinct writer relationship).
- [ ] Complete manual review of up to 12 pilot files in `pilot-review-form.csv` and `pilot-timing-form.csv`.
- [ ] Run `scripts\calculate-pilot-workload.ps1` with actual timing data.
- [ ] Run `scripts\verify-protocol.ps1` and record the protocol SHA-256 fingerprint.
- [ ] Researcher signs off and approves freeze before Stage 6 begins.
