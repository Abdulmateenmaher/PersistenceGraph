# Protocol Change Log

| Version | Date | Status | Change |
|---------|------|--------|--------|
| 0.5.0-draft | 2026-12-28 | DRAFT — RESEARCHER REVIEW REQUIRED | Initial machine-readable protocol generated during Stage 5 MyMeetings pilot preparation. |
| 0.5.1-draft | 2026-12-28 | DRAFT — RESEARCHER REVIEW REQUIRED | `extraction-signatures.json`: removed `Attach`/`AttachRange` from `explicit_writes` and added an explicit `attach_note` ("Attach or AttachRange alone supplies no write", Proposal Table C6). This aligns the machine-readable protocol with the approved proposal, the extractor semantics (`tests/Fixtures/EfCore/EfCore.App/OrderWriter.cs` — Attach alone produces no operation), `docs/ef-core-extraction.md`, and the annotation documentation, which had incorrectly listed Attach/AttachRange as explicit writes. No extractor code or research semantics changed. New fingerprint: `72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8` (supersedes `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`). Researcher review required. |
