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
`47c5eb002726f7e256fcb81aae23262fda4021aac55f5e8899d69320b745be18`

Do **not** freeze or mark the protocol approved until the researcher completes the checklist in `protocol/protocol-freeze-checklist.md`.
