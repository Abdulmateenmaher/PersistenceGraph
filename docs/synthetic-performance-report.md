# Synthetic performance report

Engineering measurements on generated fixtures only — **not thesis results**
and not evidence about Todo, Jellyfin or any real system. Reproduce with:

```
python -m analysis.benchmark_synthetic
```

from the repository root (virtual environment with
`analysis/requirements.lock.txt` installed). The script seeds all generation,
writes nothing to the repository, and exports only into a temporary directory.

## Environment (this run, 29 December 2026)

- Linux x86_64 (kernel 6.1.158), 2 CPUs, 3,939 MiB RAM
- Python 3.11.2 · python-igraph 0.11.9 (C library 0.10.16)
- Times are medians of repeated in-process runs; memory is `tracemalloc`
  peak (Python allocations only — igraph's C allocations are excluded, so
  treat memory figures as lower bounds for the Python layer).

## Measurements

| Component | Time | Detail |
|---|---|---|
| `build_layers` (200 classes, 1,000 calls) | 0.009 s | S 973 edges, P 1,987, Q 399 |
| `build_layers` (800 classes, 4,000 calls) | 0.111 s | S 3,968, P 32,026, Q 7,621 |
| `build_layers` (2,000 classes, 10,000 calls) | 0.936 s | S 9,978, P 193,087, Q 47,273 |
| Leiden `partition_edges` (200 nodes, 600 edges) | 0.002 s | 14 communities |
| Leiden `partition_edges` (1,000 nodes, 3,000 edges) | 0.006 s | 23 communities |
| Leiden `partition_edges` (3,000 nodes, 9,000 edges) | 0.019 s | 44 communities |
| `accuracy.match` (2,000 refs / ~1,900 preds, 40 files) | 0.020 s | micro Writes TP=1,200 |
| `writer_recovery.recovery` (same fixture) | 0.001 s | 12 entities scored |
| `sampling_estimates.estimate` (1,600-file frame, cap 15/cell) | 0.007 s | 60 drawn files |
| `run_size_control` (n=120, 1,000 shuffles, 1 metric) | 0.054 s | observed 0.717 vs mean 0.742 |
| `rescoring.rescore` (900 classes, 40 entities) | 0.007 s | hash verified |
| Stage 7 `synthetic-test` end-to-end | 2.839 s | 70 attempts, 19 files, 1,625,673 bytes, peak 10.9 MiB traced |

## Interpretation (engineering only)

- **Leiden is not the bottleneck.** Sparse weighted partitioning is ~20 ms
  even at 3,000 nodes; the 140 formal attempts are computationally trivial.
- **Graph construction dominates scaling risk.** `jaccard_pairs` enumerates
  class pairs through an inverted index, so cost grows with
  Σ_entities k_e² (k_e = classes touching entity e), not with class count
  alone. Under the benchmark's dense sharing (40 entities for 2,000 classes)
  P alone reaches 193k edges in ~0.9 s. Real cases have far more entities
  than classes-per-entity, but a single widely-shared entity (e.g. a common
  audit/logging type) is the worst case to watch. Sparse output dictionaries
  are used throughout; no dense N×N matrices are built.
- **Randomized controls dominate end-to-end time.** The 12-class fixture's
  2.8 s is mostly 30 primary partitions × 1,000 shuffles × 4 metric
  recomputations. Cost per shuffle-metric grows roughly linearly with node
  count (plus writer-pair counts). Extrapolating the n=120 control
  (54 µs/shuffle-metric) to formal scale — 60 primary partitions × 1,000
  shuffles × 4 metrics over ~10³ classes — gives an order-of-minutes total.
  This is an extrapolation, not a measurement; re-run the benchmark on the
  execution machine before committing to a Stage 8 schedule.
- **Exports are linear and modest.** The full evidence package is 19 files /
  1.6 MB for the fixture; summaries embed memberships and ledgers as JSON, so
  size grows linearly with classes × attempts. No streaming writer exists —
  at formal scale (140 attempts) expect tens of MB, held in memory as Python
  objects before hashing. Acceptable for the planned cases; revisit only if
  a future case exceeds ~10⁵ classes.

## Caveats

- Single machine, single core-count, warm caches; absolute numbers will vary.
- Synthetic sharing patterns are deliberately denser than realistic EF Core
  usage for the layer benchmark (stress, not simulation).
- `tracemalloc` peak excludes igraph C memory and interpreter overhead.
