# Graph construction (Stage 3)

Stage 3 consumes Stage 2 extractor outputs and builds the five approved graph configurations.
The C# extractor owns source analysis; Python owns only the mathematical model. No dense
N×N matrix is ever built: Jaccard similarities use an inverted entity→classes index, and all
layers are sparse edge maps.

## Run

From the repository root:

```bash
python -m analysis.build_graphs --input artifacts/dev/efcore --output artifacts/dev/graphs --case efcore
```

- `--input` must contain `manifest.json`, `classes.jsonl`, `calls.jsonl`, `accesses-E.csv`,
  `accesses-T.csv`, `writers-E.csv`, `writers-T.csv`. Missing/malformed/inconsistent input
  fails fast (exit code 2) with a precise message; `W_i ⊆ A_i` violations are rejected.
  The extractor `manifest.json` is validated: a corrupted manifest, a recorded
  `productionClasses` count disagreeing with `classes.jsonl`, `Counts.compileErrors > 0`,
  or Notes containing `incompleteBuild` all reject the input — graphs are never built
  from an incomplete extraction (Stage 4 review fix; regression tests in
  `test_graph_construction.py::TestErrorsAndProtection`).
- `--output` must be empty or nonexistent — existing evidence is never overwritten (exit 2).
- Exit code 1 means outputs were written but an invariant failed.

## Layers and configurations

| Output | Meaning |
|---|---|
| `nodes.csv` | every eligible class (incl. isolated) with G0 degree/strength/component |
| `structural-raw.csv` | raw distinct call-site counts `c_ij` (positive edges only) |
| `access-raw.csv` / `writes-raw.csv` | Rule T raw Jaccard similarities `p_ij`, `q_ij` |
| `rule-E/access-raw.csv`, `rule-E/writes-raw.csv` | Rule E raw layers |
| `S.csv`, `P.csv`, `Q.csv` | normalized layers (Rule T identifiers) |
| `G0.csv` … `G4.csv` | the five configurations (Rule T) |
| `rule-E/P.csv`, `rule-E/Q.csv`, `rule-E/G1.csv`, `rule-E/G2.csv` | Rule E replay |
| `edge-differences.csv` | per-pair signed differences at 1e-13 / 1e-12 / 1e-11 classifications |
| `writer-connectivity.csv` | Rule T writer classes with G0 connectivity |
| `entity-connectivity.csv` | Rule T entity groups A/B/C/D |
| `graph-summary.json` | availability, totals, contrasts, identity check, invariants, groups |
| `graph-manifest.json` | input/output SHA-256 hashes, tool and Python versions (no timestamps) |

Unavailable layers/configurations are header-only CSVs recorded as unavailable in the summary —
weights are never redistributed.

## Determinism

Rows are sorted ordinally; floats are written with `repr()` (unrounded, round-trip exact);
reruns on identical inputs are byte-identical (verified by test). The manifest lists every
output hash except its own (a file cannot contain its own hash).

## Sparse equivalence

`jaccard_pairs` is tested against a brute-force O(N²) reference in
`analysis/tests/test_graph_construction.py::TestLayers.test_sparse_jaccard_matches_brute_force`.
