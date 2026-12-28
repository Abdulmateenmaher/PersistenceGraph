# Synthetic Extraction Audit — 79 vs 82 Call Sites

Stage 5C investigation of the synthetic-execution discrepancy between two local
runs. This document records the evidence available from code review, the
interpretation, a recommendation, and the remaining researcher decisions. It
**does not** change the approved scientific definition and **does not** claim
independent reproduction of the researcher's local runs (the `artifacts/manual/`
outputs are git-ignored and were not present in this checkout).

## 1. Observed discrepancy (researcher-reported)

| Metric | First run `20261228_082541` | Second run `20261228_094613` | Change |
|---|---|---|---|
| Structural call sites (`calls.jsonl`) | 79 | 82 | +3 |
| Structural edges (G0 positive pairs) | 16 | 17 | +1 |
| Persistence graph edges | 28 | 29 | +1 |
| Unresolved external targets (`unresolved.jsonl`) | 86 | 87 | +1 |

The earlier comparison (`scripts/compare-synthetic-runs.ps1`) identified the
three added sites only by sequential identifier: `site-0080`, `site-0081`,
`site-0082`. Sequential identifiers are **not** a reliable comparison basis:
they are assigned by deterministic ordering and can shift when any earlier site
changes. This audit therefore compares **stable source evidence** instead.

## 2. Stable evidence fields used for comparison

Each `calls.jsonl` record carries the following stable fields (see
`CallSiteRecord.cs` and `CallSiteWalker.cs`):

- `File` — relative source file
- `Span` — source span (`start-end` character offsets)
- `Caller` — calling production class
- `Target` — resolved target production class
- `Method` — member name (for property accesses this is the property name)
- `CallKind` — `invoke`, `propget`, `propset`, `ctor`, …
- `Dispatch` — static / instance / virtual dispatch kind
- `Line` — source line

The pinned repository revision is read from `manifest.json` (`Commit`). The
enhanced `scripts/compare-synthetic-runs.ps1` compares on the key
`File|Span|Caller|Target|Method|CallKind|Dispatch` (site id excluded) and also
prints the full stable evidence for any site-id-only delta.

## 3. Candidate operations under investigation

The discrepancy is consistent with three EF Core **model-configuration /
non-persistent property** expressions that the Stage 4 fluent-`Ignore` /
`[NotMapped]` fix introduced into the synthetic fixture
(`Customer.ScratchNote`, `Customer.TransientLabel`; see PROGRESS.md Stage 4):

1. `customer.ScratchNote = <value>` — ordinary property **assignment**.
2. `customer.TransientLabel = <value>` — ordinary property **assignment**.
3. `Ignore(c => c.ScratchNote)` — a **fluent metadata configuration expression**.

## 4. How the extractor classifies each (code-review evidence)

`CallSiteWalker` records **property accesses** as structural call sites, not only
method invocations (`RecordPropertyAccess` → `CallKind` `propget`/`propset`;
`VisitInvocation` → `invoke`). A property access resolves its target to the
property's containing type (`Customer`), so it becomes a resolved structural
edge when `Customer` is an eligible production class.

| Operation | Extractor classification | Call site(s) produced | Mapped persistence operation? |
|---|---|---|---|
| `customer.ScratchNote = v` | Property write → `propset` site (Caller = enclosing class, Target = `Customer`) | 1 resolved structural site | **No** — `ScratchNote` is fluent-ignored (not mapped), so it never supports a Category B write (Stage 4 fix). It is a non-persistent structural relationship. |
| `customer.TransientLabel = v` | Property write → `propset` site | 1 resolved structural site | **No** — `TransientLabel` is `[NotMapped]`. Non-persistent structural relationship. |
| `Ignore(c => c.ScratchNote)` | `Ignore` **invocation** on `EntityTypeBuilder` (external EF Core type → unresolved `externalTarget`) **plus** the lambda body `c.ScratchNote` → `propget` site (Target = `Customer`) | 1 unresolved site + 1 resolved structural site | **No** — this is a metadata-only expression tree used to configure the EF Core model. It is not a read or write of a mapped entity. |

This classification accounts for the observed deltas:

- **+3 structural call sites**: two `propset` sites (the two assignments) and one
  `propget` site (the `Ignore` lambda body). The `Ignore` invocation itself is
  unresolved and does not count as a positive structural edge.
- **+1 structural edge / +1 persistence graph edge**: the `propget`/`propset`
  sites on `Customer` add a resolved `Caller → Customer` edge.
- **+1 unresolved external target**: the `Ignore(...)` invocation target
  (`EntityTypeBuilder`) is an external type and is recorded as unresolved.

> This is a **code-level explanation derived from the extractor's documented
> behaviour and the Stage 4 fixture changes**. It has **not** been confirmed
> against the actual MyMeetings source or the two local run artifacts, which were
> unavailable in this environment. The exact three added sites must be confirmed
> locally with the command in §6.

## 5. Ordinary property access vs. metadata-only expression trees

- **Ordinary property access** (`customer.ScratchNote = v`) is a source-level
  accessor invocation (a property setter). It is a genuine structural
  relationship between the caller and the property's containing type. It is
  **not** a mapped persistence operation because the property is not mapped.
- **Metadata-only configuration expressions** (`Ignore(c => c.ScratchNote)`,
  `HasProperty(...)`, `Property(...)`, etc.) are expression trees consumed by
  EF Core's model builder. Their invocation targets are typically **external**
  (EF Core types) and their lambda bodies reference entity properties purely to
  name them for configuration. They are **not** persistence operations and their
  invocation edges are usually unresolved.

The two are distinguishable in `calls.jsonl` by `CallKind` and by whether the
target resolves to a production class or to an external type (`unresolved.jsonl`
reason `externalTarget`).

## 6. Recommendation

**Preserve the existing scientific definition.** Under the approved structural
dependency definition, G0 is the graph of direct structural call sites, and
property accesses and builder invocations are structural call sites. The three
operations above are therefore currently part of G0 by construction.

- The two property **assignments** are legitimate structural relationships
  (non-persistent). No change is warranted.
- The `Ignore(...)` **metadata-only expression** is the only item that is
  arguably not a genuine runtime structural dependency. Including it adds one
  resolved `propget` edge and one unresolved external target.

**Recommendation:** keep the current definition (include all structural call
sites) for protocol consistency and reproducibility, and record the
`Ignore(...)`-style metadata-only expressions as a **known structural-layer
approximation** in `docs/known-limitations.md`. Excluding metadata-only
configuration expressions from G0 would be a **methodological change** that
alters G0 edge counts and would require explicit researcher approval before the
protocol is frozen. Do not make that change unilaterally.

**Remaining decisions for the researcher:**

1. Confirm locally that the three added sites are exactly the `ScratchNote` /
   `TransientLabel` assignments and the `Ignore(c => c.ScratchNote)` expression
   (run the command in §7).
2. Decide whether metadata-only EF Core configuration expressions should be
   excluded from G0. If yes, this is a methodological change requiring approval
   and a re-run of the synthetic pipeline; document it in
   `protocol/protocol-change-log.md` and recompute the protocol fingerprint.
3. If the decision is to keep the current definition, no protocol change is
   needed and the fingerprint is unchanged.

## 7. Local evidence-collection command

Run from the repository root on the researcher machine (with the two run
directories present under `artifacts/manual/`):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\compare-synthetic-runs.ps1 `
    -FirstRunDir "artifacts\manual\20261228_082541" `
    -SecondRunDir "artifacts\manual\20261228_094613"
```

This prints the repository revision, the stable-evidence delta (site ids
excluded), the site-id-only delta for reference, and the full stable evidence
(`File`, `Span`, `Caller`, `Target`, `Method`, `CallKind`, `Dispatch`, `Line`)
for every site-id-only difference. Add `-BySiteId` to reproduce the original
site-id-only diff.
