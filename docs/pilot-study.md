# Stage 5 — MyMeetings Pilot Study

## Purpose
The MyMeetings pilot is a **development and feasibility pilot**, not a formal evaluation application.
Its goals are to:
1. Validate extraction, graph construction, and Leiden partitioning on a real-world .NET codebase.
2. Estimate manual review workload using Table C9.
3. Surface limitations (such as non-EF Core data access via Dapper) before freezing the research protocol.

## Pinned Target
- **Repository**: `https://github.com/kgrzybek/modular-monolith-with-ddd`
- **Commit**: `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`
- **Build project**: `src/API/CompanyName.MyMeetings.API/CompanyName.MyMeetings.API.csproj`

## Required Source Verification Example
- File: `MeetingMemberCommentLikeRepository.cs`
- Preliminary proposal notes reference `AddAsync` (near line 23) and `Remove` (near line 54).
- Expected scientific behaviour: **2 distinct persistence operation sites**, **1 distinct writer relationship** (same class and mapped entity).
- Status: **Pending local Windows pilot execution** (not hard-coded in the extractor).

## Known Pilot Limitation: Dapper Reads
MyMeetings may use EF Core for writes and Dapper for reads. Dapper calls must **not** be classified as EF Core operations and undetected Dapper reads must **not** be interpreted as proof that no read relationship exists.
