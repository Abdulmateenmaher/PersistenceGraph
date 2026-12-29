# Stage 7 engineering report

**Synthetic engineering passed. Empirical evaluation remains blocked.** The integrated D-drive checkout of PersistenceGraph was clean at `e882873` on `feature/stage6-complete-engineering`. The new local branch `feature/stage7-metrics-validity-controls` preserves the histories through `a888d2c` and `1488ead` with common ancestor `6451f01`. Neither original main moved. No push, merge into main or protocol edit was made.

The Release build produced zero warnings and errors. All 538 tests passed on Windows with zero failures and skips. Both PowerShell hosts passed all six Stage 7 modes. A separate Python process reproduced all 19 files for one fictional case. The [verification record and exact commands](stage7-local-verification.md), [definitions](stage7-metrics.md), [controls](stage7-validity-controls.md), [prerequisites](stage7-readiness.md) and [handover](../STAGE7_HANDOVER.md) form the supporting record.


## Traceability and starting gaps at e882873

The accepted 49-page proposal (SHA-256 `683fdafae9ab109e3e673133debb3efaf220abbf23389c789686f99a3fbf93cd`), sections 4.8–4.9 and Appendix C govern these calculations. Page references below use printed page numbers. A–E refer to additional synthetic acceptance fixtures in the Stage 7 request. Each row identifies the starting gap after inspecting the integrated branch.

|ID / RQ|Research source|Inputs → required outputs|Existing implementation|Stage 7 implementation|Acceptance test|Remaining dependency|Status|
|---|---|---|---|---|---|---|---|
|7.1 RQ2|19,21 C6|locked sites + predictions → matches, confusion, support and coverage by rule, family and file|pilot reconciliation uses line tolerance|accuracy, one-to-one full keys|Accuracy A,E|D2,D7|IMPLEMENTED_AND_TESTED|
|7.2 RQ2|19,21 C9|draw + file counts → weighted site totals and ratios, separate census|formal_sampling|sampling_estimates, validate coverage|Sampling C,E|D3,D4|IMPLEMENTED_AND_TESTED|
|7.3 RQ2|21 + fixture B|review + class/context/type → distinct writers, entity-specific pairs, complete sets|writer extraction|writer_recovery, completeness and rule deltas|Writers B,E|complete scope|IMPLEMENTED_AND_TESTED|
|7.4 RQ2|19|independent decisions + common units → overlap and disagreement audit|reviewer_package, review_lock|accuracy, separate adjudication|Accuracy.test_agreement|independent second review|IMPLEMENTED_AND_TESTED|
|7.5 RQ1,2|20–22|membership + inventories → fixed and rebuilt split contrasts|membership, community_diagnostics|rescoring with fingerprints and common sets|Fixed D,E|locked inventories|IMPLEMENTED_AND_TESTED|
|7.6 RQ1,3|19–22 C1|graphs + calls + writers → connectivity, pair frequencies, direction, omission|layers, graph_compare, connectivity_report|robustness, integrate and verify|Validity E, Pipeline|D1,D2|IMPLEMENTED_AND_TESTED|
|7.7 RQ1,3|19–22|labels + membership → module rates, size controls and matched effects|reference_labels, randomization, paired_statistics|integrate with exclusions and explicit interpolation|Validity, Pipeline|locked labels, interpolation|IMPLEMENTED_AND_TESTED|
|7.8 all|19–22 C11, engineering request|versioned inputs → hashed reports and replay|stage6_evidence, draft gate|Stage 7 CLI, validation, PowerShell|Contracts, Pipeline, WindowsWorkflow|D1–D7, approval|IMPLEMENTED_AND_TESTED|
|8 all|C11|real cases → formal ledger|dry plan|outside this stage|refusal|approval and validation|BLOCKED_BY_PROTOCOL|
|9 all|section 4.9|empirical evidence → thesis interpretation|none required here|outside this stage|none|Stage 8|DEFERRED|

## Verification by requirement

|Fixture|Independent expectation|Observed|
|---|---|---|
|A|Five references, three matches and one extra prediction|TP/FP/FN = 3/1/2. Precision 0.75, recall 0.60, F1 2/3.|
|B|ABC and ABD share two writers and only pair AB|Writer counts 2/1/1 and unequal sets. Pair counts 1/2/2, precision, recall and F1 all 1/3.|
|C|Two nonempty cells of 100 and 20 files, ten drawn from each|Observed 10/4/3. Estimated 52/16/22. Precision 52/68, recall 52/74, F1 104/142. Two empty cells excluded.|
|D|Groups AB and CD, change inventories only|One entity enters and one leaves. Split rate 1/2 to 1, common entity 0 to 1. Original vector, sizes and hash preserved.|
|E|Undefined, ambiguous, disconnected and degenerate inputs|Missing values remain unavailable, duplicate competition excluded, missing seeds unpaired, collapsed and all-isolated cases distinguished, zero Q blocks dependent graphs and P = Q preserves G1 and G2.|

The integrated ledger uses 12 fictional classes, 10 direct call sites, three mapped entities, 11 sampled files and six unambiguous module assignments. E produced 4/2/3 and T produced 5/2/3 within-rule site counts. The independent design gave 11/3 estimated misses under each rule. Both had one exact set among two eligible entities. The third was partial. These checks demonstrate arithmetic and evidence flow only.

The integrated run retained 70/70 successful attempts and 280 fixed comparisons. Forty rebuild comparisons score the two scopes separately. Thirty primary partitions each used 1,000 shuffles to recompute four rates. The controls preserve sizes and report Monte Carlo error. Matched-seed comparisons retain counts, signed and absolute differences, ranges, medians, directions and missing observations. Weight changes, pair frequencies, direction reversals and one-entity omissions have separate outputs. Neither co-location nor synthetic reference agreement establishes architectural superiority.

## Implementation history and corrections

- `f421b61` introduced `accuracy.py`, `sampling_estimates.py`, `writer_recovery.py` and `test_stage7_accuracy.py`. The pilot comparator remains unchanged. The new matcher initially displayed an already matched reference in its investigation window. The corrected display excludes reserved references and cannot change a score.
- `bba18db` added `rescoring.py`, `robustness.py` and `test_stage7_validity.py`. Separate E rescoring of the shared G0 prevents comparisons against T-only baselines. No extra G0 attempt is counted.
- `2c1922b` added `stage7_inputs.py`, `stage7_evaluation.py`, `stage7_reporting.py`, `analysis/stage7.py`, `scripts/Complete-Stage7.ps1` and `test_stage7_integration.py`. Integration exposed the semicolon delimiter in Stage 6 assignment evidence. Both assignments now import as one episode. A test also verifies rejection of an altered membership after replacing the summary checksum. This commit distinguishes within-rule support from common all-form coverage.
- The documentation checkpoint updates the project README, progress log, implementation roadmap, agent continuity pointer and architecture, testing, reproducibility and limitations guides together with this report and its linked documents. Implementation modules live under `analysis/persistence_graph` and tests under `analysis/tests`. No Stage 1–6 source, research protocol, package dependencies or human data changed.

## Evidence package

`inputs/fixture.json` and `inputs/lock.json` separate original records from results. `evaluation-manifest.json` indexes 18 payload files by SHA-256. `stage7-summary.json` retains full denominators, subgroups, original memberships, paired observations, rule comparisons, omissions and the absent second review. `stage7-summary.md` is the short reader view. `evaluation-diagnostics.jsonl` records matched and excluded sites with evidence IDs. Thirteen UTF-8 CSV views cover site categories, files, weighting, writer relationships, pairs, exact sets, architecture, fixed comparisons, rebuilt comparisons, pair frequency, robustness, controls and matched statistics. Nested evidence and vectors are JSON in escaped CSV cells. Standalone agreement estimates are inappropriate without a second reviewer.

## Remaining boundary

The tests cover the required decision-independent metrics from Table 8, sections 4.8–4.9 and Appendix C plus the requested diagnostic fixtures. No empirical scorer, trust authority, live research runner, coefficient without approval, optional perturbation experiment or thesis conclusion is delivered. Real application compatibility and scalability remain unverified. Stage 5 stays deferred. Both protected trees retain their original files and independent protocol histories. The next safe work is synthetic portability and scale testing. Follow the [readiness sequence](stage7-readiness.md) before proposing Stage 8.
