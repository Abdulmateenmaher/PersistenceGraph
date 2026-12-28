# Manual Validation & Workload Calculation (Table C9)

## Pilot File Groups (Mutually Exclusive, Precedence Order)
1. **Group 1**: Production files containing relevant `DbContext` references.
2. **Group 2**: Other repository or service files (not already in Group 1).
3. **Group 3**: All remaining eligible production files.

Paths are sorted in strict ordinal order. Up to **4 files per group** (maximum **12 total**) are selected without duplication.

## Generated Blank Package
`analysis/prepare_pilot_review.py` produces:
- `pilot-file-inventory.csv`
- `pilot-selected-files.csv`
- `pilot-review-form.csv` (strictly blank)
- `pilot-timing-form.csv` (strictly blank)
- `pilot-annotation-guide.md`
- `pilot-review-instructions.md`
- `pilot-sampling-manifest.json`

## Workload Formula
- `m` = median nonzero active review duration (minutes) per completed pilot file
- `B` = available manual review budget in minutes (default: `900`)
- `k` = number of nonempty independent Jellyfin sampling cells
- `cap = min(15, floor(B / (k * m)))`

Zero durations are ignored when computing `m`. Missing durations are reported as pending. Negative durations are rejected. A cap below `1` is flagged as `REQUIRES_WORKLOAD_REVIEW`.
