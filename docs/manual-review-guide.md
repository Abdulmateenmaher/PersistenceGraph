# Beginner-Friendly Manual Review Guide (Table C9)

## Purpose
This guide explains how to complete `pilot-review-form.csv` and `pilot-timing-form.csv` independently **before** looking at automated PersistenceGraph outputs.

## Where the Forms Come From
The forms are generated in two steps, both deterministic:
1. `scripts\build-pilot-inventory.ps1` produces `inventory\pilot-inventory.json` (the eligible production files and their Table C9 groups) from the pinned MyMeetings checkout and the existing extraction artifacts. It never looks at extractor predictions or writes any human-decision field. See `docs\pilot-inventory.md`.
2. `scripts\prepare-pilot-review.ps1` turns that inventory into the blank review package (inventory CSV, selected files, review form, timing form, annotation guide, instructions, sampling manifest). All human-decision columns are strictly blank.

## Step-by-Step Instructions
1. Open `pilot-selected-files.csv` to see the up to 12 files assigned to you across Groups 1–3.
2. For each file, record `start_time` in `pilot-timing-form.csv`.
3. Read the C# file carefully and record **one row per persistence operation** in `pilot-review-form.csv`:
   - `class_or_record`, `method`, `source_line`, `context`, `mapped_entity`, `operation_family`
   - Mark evidence in `read_evidence`, `explicit_write_evidence`, `tracked_modification_evidence`, `unsupported_operation_evidence`, or `unresolved_evidence`.
4. If the file contains **no** persistence operations, enter `true` in `explicit_negative_file` (do not leave it blank).
5. Record `finish_time`, `paused_minutes`, `active_review_minutes`, and `identified_operations` in `pilot-timing-form.csv`.
6. Run `scripts\verify-manual-review.ps1` to validate your CSVs.

## Hypothetical Worked Example (Synthetic Code — NOT Real Pilot Data)
Suppose `OrderRepository.cs` has:
- Line 18: `_context.Orders.FirstOrDefaultAsync(o => o.Id == id)` → `operation_family = Read`
- Line 25: `_context.Orders.AddAsync(order)` → `operation_family = WriteA` (`explicit_write_evidence`)
- Timing: started `10:00`, finished `10:14`, paused `2` minutes → `active_review_minutes = 12`, `identified_operations = 2`.
