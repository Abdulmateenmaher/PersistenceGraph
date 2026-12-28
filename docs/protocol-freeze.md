# Protocol Freeze Preparation

Current status: **`DRAFT — RESEARCHER REVIEW REQUIRED`**

The machine-readable protocol lives under `protocol/`:
- `research-protocol.json`
- `graph-configurations.json`
- `extraction-signatures.json`
- `source-exclusions.json`
- `case-manifest.json`
- `sampling-policy.json`
- `evaluation-policy.json`
- `protocol-change-log.md`
- `protocol-freeze-checklist.md`

Run `python -m analysis.verify_protocol` (or `scripts\verify-protocol.ps1`) to validate that protocol values match the implemented constants in `analysis/persistence_graph/leiden.py` and to compute the deterministic SHA-256 fingerprint.

Current draft fingerprint (computed 2026-12-28):
`72df430c1896634359c1553e06b83d76a4c194db15beaefc188f56a41f4d73e8`

**Changed on 2026-12-28 (0.5.1-draft):** `extraction-signatures.json` no longer
lists `Attach`/`AttachRange` as explicit writes (Proposal Table C6: "Attach or
AttachRange alone supplies no write"); an explicit `attach_note` was added.
This corrected an annotation-documentation/protocol inconsistency; no
extractor semantics changed. See `protocol/protocol-change-log.md`. The
previous fingerprint was `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`.

## Stage 5C verification (2026-12-28)

- The fingerprint generation mechanism (`analysis/persistence_graph/protocol.py` ->
  `compute_protocol_fingerprint`) was verified. It hashes the seven required protocol JSON
  files (`research-protocol.json`, `graph-configurations.json`,
  `extraction-signatures.json`, `source-exclusions.json`, `case-manifest.json`,
  `sampling-policy.json`, `evaluation-policy.json`) with sorted keys.
- `python -m analysis.verify_protocol` reports `valid: true` and reproduces the fingerprint
  `47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`.
- The protocol configuration is **consistent** across structural dependency definitions,
  context/entity identities, read/write extraction rules, supported signatures, graph
  formulas, edge tolerances, Leiden settings, sampling rules, manual-review guidelines, and
  reproducibility procedures. **No configuration value was changed**, so the fingerprint is
  unchanged — it was not altered merely to preserve the old value.
- A generated readiness report is produced alongside the pilot diagnostics
  (`protocol-readiness-checklist.md`) with requirement / status / evidence / outstanding
  action / responsible / blocking classification. See `docs/protocol-readiness.md`.

Do **not** freeze or mark the protocol approved until the researcher completes the checklist in `protocol/protocol-freeze-checklist.md`. Researcher approval is mandatory; the protocol is **not** frozen automatically.
