# Synthetic Extraction Difference Report (79 vs 82)

## Verified Local Comparison (Windows, 2026-12-28)
Executed with `scripts\compare-synthetic-runs.ps1`:
- First run (`artifacts\manual\20261228_082541`): **79** `calls.jsonl` sites.
- Second run (`artifacts\manual\20261228_094613`): **82** `calls.jsonl` sites.
- Added in second run: **3** (`site-0080`, `site-0081`, `site-0082`).
- Removed in second run: **0**.

## Scientific Decision Still Required
Confirm locally whether the 3 added sites correspond to EF Core model-configuration property expressions (e.g., `Ignore(c => c.ScratchNote)`, `customer.ScratchNote`, `customer.TransientLabel`) and decide whether metadata configuration expressions should be included in `G0` under the approved structural dependency definition.

## Windows evidence check on 29 December 2026

Site IDs are sequential, so they cannot identify newly added references across runs. A multiset comparison of file, caller, target, member and call kind found three additions and no removals. The two property setters are `OrderWriter` references to `Customer.ScratchNote` and `Customer.TransientLabel`. The getter is the `SalesDbContext` reference to `Customer.ScratchNote` in the `Ignore` expression at line 31. The getter represents a static reference in an expression tree. The record alone does not demonstrate runtime execution. D1 remains open.
