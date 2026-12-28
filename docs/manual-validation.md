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

## Form validation

`analysis/validate_pilot_review.py` (wrapper `scripts/Validate-PilotReviewCsvs.ps1`) validates
the review and timing forms **read-only** against `pilot-selected-files.csv`, in two modes:

- **`StructureOnly`** — validates package integrity (required files, headers, selected
  identities, structural consistency); blank human fields are allowed.
- **`Completed`** — requires genuine annotations, category-appropriate evidence and measured
  timings. An incomplete form can never receive a completed-review status.

The review validator requires every selected file to be represented, permits multiple
operation rows per file, rejects unknown file IDs, inconsistent paths/groups, duplicate
operation annotations, contradictory positive/negative decisions, and missing evidence. It
preserves valid `Unsupported` and `Unresolved` labels. The timing validator requires exactly
one timing row per selected file, rejects duplicates, validates timestamps, rejects negative
durations, checks active-duration consistency with permitted rounding, and cross-checks
`identified_operations` and `negative_file_indicator` against the annotations. Zero
durations are allowed but ignored for the median.

## Workload Formula
- `m` = median nonzero active review duration (minutes) per completed pilot file
- `B` = available manual review budget in minutes (default: `900`)
- `k` = number of nonempty independent Jellyfin sampling cells
- `cap = min(15, floor(B / (k * m)))`

Zero durations are ignored when computing `m`. Missing durations are reported as pending. Negative durations are rejected. A cap below `1` is flagged as `REQUIRES_WORKLOAD_REVIEW`.

## Stage 5C verification and instructions

- The three mutually exclusive groups, deterministic ordinal ordering, at-most-four-per-group
  selection (max 12), no duplicates, group precedence, and strictly blank forms are verified by
  `analysis/tests/test_pilot_review.py`.
- Full researcher instructions (where to find selected files, how to open source, how to
  identify reads / explicit writes / tracked modifications / unsupported operations, how to
  record ambiguous cases and negative files, how to record active review times, how to validate
  the forms, and how to calculate the workload) are in
  **`docs/how-to-complete-pilot-review.md`**.
- Workload boundary cases (incomplete reviews, `k != 4`, cap exactly 1, cap below 1, negative
  budget/cells, non-finite durations, pauses excluded from the median) are covered by
  `analysis/tests/test_workload.py`.
- The final evaluation sample size remains **pending** until the Jellyfin nonempty cell count
  `k` is known; `k` is not assumed to be 4, and Jellyfin is not inspected during Stage 5.
- Manual review forms are never prefilled and no human validation results are fabricated.
