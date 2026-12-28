# Research Decisions & Open Discrepancies

## 1. Synthetic Structural Call Sites: 79 vs 82 (OPEN — RESEARCHER REVIEW REQUIRED)

Previously reported historical Windows runs showed:
- Earlier run: 79 structural sites, 16 structural edges, 28 persistence graph edges, 86 unresolved external targets.
- Latest run: 82 structural sites, 17 structural edges, 29 persistence graph edges, 87 unresolved external targets.

**Current environment status**: The historical artifact directories (`artifacts/manual/20261228_082541/`, `artifacts/manual/20261228_094613/`) are excluded by `.gitignore` and are not present in this checkout. Therefore, the exact site-level diff could not be independently verified here.

**Action provided**: Use `scripts\compare-synthetic-runs.ps1` locally on Windows to list every added/removed `siteid` between the two runs.

**Preliminary hypotheses to verify locally**:
- `customer.ScratchNote` assignment
- `customer.TransientLabel` assignment
- `Ignore(c => c.ScratchNote)` EF Core model-configuration expression

**Scientific decision needed**: Confirm whether EF Core model-configuration property expressions should be counted as structural call sites under the approved protocol.
