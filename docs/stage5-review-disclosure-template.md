# Stage 5 Manual Review — AI-Assistance & Repeat-Review Disclosure (Template)

> Copy this file to the manual-review directory as
> `pilot-review-disclosure.md` and complete the fields in **italics**. Do **not** invent a
> date, signature, approval or supervisor response. Leave any field you cannot truthfully
> complete blank and note it as pending.

## Run

- **Pilot run ID:** _20261228_122615_
- **Pilot case:** MyMeetings (`kgrzybek/modular-monolith-with-ddd`)
- **Pinned commit:** `91c8ef24b4cb6ef558c95d8267fa07d68c7059f8`
- **Manual review package:** _path to the `manual-review` directory_

## Disclosure of prior exposure (must be truthful)

The following facts are recorded so the review can be interpreted correctly. They are
disclosed honestly and are **not** a claim of blindness.

1. **Prior reading.** The researcher previously read all nine selected source files
   before this recorded review.
   - Confirmed: _yes / no_
2. **Original review was not timed.** No original review durations were measured.
   - Confirmed: _yes_
3. **Original annotations were not recorded.** No original review observations were
   recorded in the forms.
   - Confirmed: _yes_
4. **Preliminary AI-assisted observations were previously viewed.** AI-assisted,
   file-specific observations were reviewed before this recorded review.
   - Confirmed: _yes / no_
5. **This is a repeat human review.** The annotations and timings recorded in
   `pilot-review-form.csv` and `pilot-timing-form.csv` were produced by a repeat human
   review, not the original review.
   - Confirmed: _yes_
6. **Prior familiarity may influence review speed and decisions.** Because the files
   were read before, review speed and decisions may differ from a first-time review.
   - Confirmed: _yes_
7. **The recorded review must not be described as blind.** Due to prior familiarity and
   AI exposure, this review is **not** a blind review.
   - Confirmed: _yes_

## Human annotations

- All operation annotations, evidence and uncertainties in `pilot-review-form.csv` were
  entered by the human researcher. No automated extractor prediction was used to populate
  any annotation. Confirmed: _yes_
- All timings in `pilot-timing-form.csv` were measured by the timer during this recorded
  review. No duration was fabricated. Confirmed: _yes_

## Workload interpretation

- Supervisor acceptance of the workload interpretation (the Table C9 sampling cap and its
  use) remains a **researcher responsibility** and is **not** claimed here.
- The Jellyfin nonempty cell count `k` is not assumed; the final sample cap is pending
  `k` (a Stage 6, data-dependent quantity).

## Independent reviewer option (if required by the supervisor)

If the supervisor requires a genuinely independent (less-exposed) review, an independent
reviewer may complete a **fresh blank package** generated from the same deterministic
sampling manifest:

1. Regenerate a blank package from the existing inventory (do not reuse the completed
   forms): `scripts\prepare-pilot-review.ps1 -InventoryJson <inventory>\pilot-inventory.json -OutputDir <new-blank-dir>`.
2. The independent reviewer completes the new blank forms with their own observations and
   timings, without access to the prior review or AI-assisted observations.
3. Validate and reconcile the independent package separately; keep both disclosures.

This option is provided separately and must not overwrite the original review or its
disclosure.

## Signature / approval

- **Reviewer name:** _(optional)_
- **Date of recorded review:** _(fill in the actual date; do not backdate)_
- **Supervisor acceptance of workload interpretation:** _pending / obtained on (date)_
  — *only fill in if actually obtained; otherwise leave as pending.*

> No approval, signature or date is fabricated by any tool. This template records only
> what the researcher truthfully provides.

## Active timing and assistance record

Document which tasks were assisted, such as opening files, operating the timer, transcription and formatting checks. Record breaks and troubleshooting separately from active review. If an interruption cannot be measured, describe the gap and obtain a decision before using that timing. Retain the original disclosure privately. Record whether the supervisor accepts repeat timings for budgeting or requests independent timing. Leave any unanswered determination pending.
