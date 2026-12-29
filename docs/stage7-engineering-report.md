# Stage 7 engineering audit

## Traceability and starting gaps at e882873

The accepted 49-page proposal (SHA-256 `683fdafae9ab109e3e673133debb3efaf220abbf23389c789686f99a3fbf93cd`), sections 4.8–4.9 and Appendix C govern these calculations. Page references below use printed page numbers. A–E refer to additional synthetic acceptance fixtures in the Stage 7 request. Each row identifies the starting gap after inspecting the integrated branch.

|ID / RQ|Research source|Inputs → required outputs|Existing implementation|Gap / implementation target|Acceptance test|Remaining dependency|Status|
|---|---|---|---|---|---|---|---|
|7.1 RQ2|19,21 C6|locked sites + predictions → matches, confusion, support and coverage by rule, family and file|pilot reconciliation uses line tolerance|accuracy, one-to-one full keys|A,E|D2,D7|planned|
|7.2 RQ2|19,21 C9|draw + file counts → weighted site totals and ratios, separate census|formal_sampling|sampling_estimates, validate coverage|C,E|D3,D4|planned|
|7.3 RQ2|21 + fixture B|review + class/context/type → distinct writers, entity-specific pairs, complete sets|writer extraction|writer_recovery, completeness and rule deltas|B,E|complete scope|planned|
|7.4 RQ2|19|independent decisions + common units → overlap and disagreement audit|reviewer_package, review_lock|accuracy, separate adjudication|agreement tests|independent second review|planned|
|7.5 RQ1,2|20–22|membership + inventories → fixed and rebuilt split contrasts|membership, community_diagnostics|rescoring with fingerprints and common sets|D,E|locked inventories|planned|
|7.6 RQ1,3|19–22 C1|graphs + calls + writers → connectivity, pair frequencies, direction, omission|layers, graph_compare, connectivity_report|robustness, integrate and verify|E, pipeline|D1,D2|planned|
|7.7 RQ1,3|19–22|labels + membership → module rates, size controls and matched effects|reference_labels, randomization, paired_statistics|integrate with exclusions and explicit interpolation|pipeline|locked labels, interpolation|planned|
|7.8 all|19–22 C11, engineering request|versioned inputs → hashed reports and replay|stage6_evidence, draft gate|Stage 7 CLI, validation, PowerShell|integration|D1–D7, approval|planned|
|8 all|C11|real cases → formal ledger|dry plan|outside this stage|refusal|approval and validation|BLOCKED_BY_PROTOCOL|
|9 all|section 4.9|empirical evidence → thesis interpretation|none required here|outside this stage|none|Stage 8|DEFERRED|
