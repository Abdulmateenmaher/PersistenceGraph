# Thesis results export guide

Stage 8 provides a reusable export layer for thesis tables, figures and
machine-readable evidence. Today it is verified **only on the frozen fictional
fixture**; every file carries
`SYNTHETIC DEMONSTRATION OUTPUT -- not formal research results`, and the JSON
sets `"synthetic": true`. **No empirical results exist in this repository.**

## Generating an export (synthetic rehearsal)

```powershell
$dest = Join-Path $env:TEMP ("pg8-" + [guid]::NewGuid().ToString("N"))
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage8.ps1 `
    -Mode SyntheticTest -OutputDir "$dest\package"
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\Complete-Stage8.ps1 `
    -Mode Report -InputDir "$dest\package" -OutputDir "$dest\thesis" -ArchiveDir "$dest\archive"
```

Linux equivalent: `python -m analysis.stage8 report --input <package>
--output <thesis> --archive <archive>`.

`Report` first validates the input package and requires status `COMPLETE`. It
writes into a fresh directory and emits `thesis-export-manifest.json` with the
SHA-256 of every exported file; `--archive` additionally copies the entire
validated package into a separate read-only archive tree.

## Table families (CSV, JSON, Markdown)

| CSV file | Contents | Proposal topic |
|---|---|---|
| `dataset-characteristics.csv` | Fictional fixture class, call-site, entity, file, label and decision counts | Dataset description |
| `structural-dependencies.csv` | Unordered class pairs, raw call-site counts, normalized S weights | Structural baseline G0 |
| `persistence-operations.csv` | Predicted operation sites with file, owner, span, context, entity and family | Extraction inventory |
| `writer-relationships.csv` | Per-entity writer TP/FP/FN, precision/recall/F1 and completeness status | Writer recovery |
| `graph-configurations.csv` | Seven approved formulas and identity deviation (`≤ 1e-12`) | Configurations (C1) |
| `community-statistics.csv` | Per case/config: attempt counts, split/largest-share/singleton descriptive stats | Community shape |
| `crossing-call-rates.csv` | Structural crossing call-site rates (n, median, mean, range, SD) | Boundary trade-offs (RQ1) |
| `writer-separation.csv` | Writer split and reader separation rates; marked optimization-related | Boundary trade-offs (RQ1) |
| `independent-architectural-evaluation.csv` | Separation/mixing on unambiguous independently labelled pairs | Independent labels |
| `randomized-comparisons.csv` | 1,000-shuffle observed, mean, difference, 2.5th/97.5th percentiles, MCSE, seed | Size controls (RQ3) |
| `accuracy-measurements.csv` | Per-rule/category TP/FP/FN, precision/recall/F1, design-weighted estimates, file-level agreement | Extraction accuracy (RQ2) |
| `robustness-analysis.csv` | Weight-perturbation reversals, omissions and graph identity checks | Robustness (RQ3) |
| `statistical-summaries.csv` | Per-config and paired-contrast descriptive summaries (no inferential tests) | Paired descriptive statistics |
| `reproducibility-evidence.csv` | Framework commit, code hash, fixture/ledger/graph hashes, protocol fingerprint, runtime | Reproducibility |

`thesis-results.json` contains all 14 tables plus metadata and per-table notes;
`thesis-results.md` is a banner-labelled human-readable index with previews and
complete CSV references. Undefined rates remain `null` with machine-readable
reasons; never substitute `0`.

## Publication-quality charts (vector SVG)

| Chart | Content |
|---|---|
| `charts/config-median-rates.svg` | Grouped bars: median crossing rate, writer split rate and largest community share by configuration |
| `charts/paired-contrast-medians.svg` | Median paired differences with observed min–max whiskers for `G1-G0`, `G2-G1`, `G2-G0` (explicitly not confidence intervals) |
| `charts/size-control-differences.svg` | Observed minus shuffle-mean writer split rate per primary partition |

SVG is deterministic, resolution-independent and requires no plotting library
beyond the locked `analysis/requirements.lock.txt`. Every chart carries the
synthetic banner in its title area and uses accessible colors, gridlines,
labelled axes and legends. The charts can be converted to PDF/PNG for a thesis
with any standard vector tool without regenerating data.

## Scientific presentation rules

1. Label every synthetic figure and table as a **synthetic engineering
   demonstration**, never as Todo/Jellyfin/pilot findings.
2. Keep writer separation labelled *optimization-related*: because Q optimizes
   shared-writer co-location, separation alone cannot show architectural
   improvement.
3. Report structural crossing call sites, independent architectural labels,
   size controls and extraction accuracy as **separate** evidence streams.
4. State the unit of analysis: the case (one application revision); seeds are
   matched repetitions, not independent systems.
5. State that descriptive statistics only are computed — no p-values,
   significance tests or confidence intervals.
6. State the percentile interpolation convention and matching policy actually
   approved in the frozen protocol; today both are declared synthetic choices
   with approval pending.
7. Preserve run-ID traceability from Table C11 formal IDs back to locked input,
   annotation and label hashes.

## Programmatic export API

```python
from analysis.persistence_graph.stage8_export import (
    THESIS_TABLES, build_tables, build_charts, export_thesis_bundle, validate_export)
```

`export_thesis_bundle(summary, ident, snapshot, output_dir, package_manifest)`
is called by `stage8 report`; `validate_export(output_dir, ident)` verifies the
export manifest hashes without modifying files.
