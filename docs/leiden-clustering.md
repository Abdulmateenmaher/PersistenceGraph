# Leiden clustering (Stage 4)

Stage 4 partitions each weighted graph from Stage 3 into candidate communities
with **one fixed Leiden configuration** — no tuning against outcomes, no other
clustering algorithm. This page is the reference a reader (or examiner) needs to
explain exactly what was run and how to reproduce it.

## Scientific purpose, in plain words

Stage 3 turns source evidence into weighted graphs: classes that call each other,
read the same entities, or write the same entities are linked more strongly.
Stage 4 asks: *if we cut each graph into groups of tightly linked classes, where
do the cuts fall — and do they move when shared writes get extra weight?* Leiden
community detection (Traag, van Eck & Waltman, 2019) finds groups whose internal
links are dense relative to links leaving the group. The formal comparison
(G1−G0, G2−G1, G2−G0) is Stage 7 work; Stage 4 only guarantees that every
partition is complete, reproducible, and honestly recorded — including failures
and unavailable graphs.

## Approved configuration (Proposal Section 4.10)

| Setting | Value |
|---|---|
| Language / library | CPython 3.12, python-igraph 0.11.9 (C library 0.10.16) |
| Graph | undirected, one vertex per eligible class in ordinal class order, positive edges with sorted canonical endpoints, unrounded double weights in attribute `weight` |
| Objective | `modularity` |
| Resolution / beta | 1.0 / 0.01 |
| Iterations | −1 (run to stability) |
| Initial membership | singletons (one community per class, in vertex order) |
| Seeds | 1–10, generator reset before every call |

The exact call (`analysis/persistence_graph/leiden.py::partition_graph`):

```python
import random
import igraph as ig

ig.set_random_number_generator(random.Random(seed))
partition = graph.community_leiden(
    objective_function="modularity", weights="weight",
    resolution=1.0, beta=0.01, n_iterations=-1,
    initial_membership=list(range(graph.vcount())),
)
```

Verified against pinned igraph 0.11.9: all six parameter names above exist with
these meanings (default objective is CPM, so `modularity` must be requested
explicitly). The igraph RNG is process-global: partitioning runs sequentially in
one process and resets the generator before each call. Do not multi-thread it.

### Degenerate graphs (read this before trusting edge cases)

Probed directly against igraph 0.11.9: on a graph with **no edges**,
`community_leiden(objective_function="modularity", n_iterations=-1)` never
terminates, and modularity is NaN (undefined). Stage 4 therefore handles exactly
two degenerate shapes without calling Leiden:

- zero vertices → empty membership;
- vertices but zero edges → singleton membership.

This is not a substitute algorithm: with no edges, no vertex has a neighbouring
community it could move to, so the mandated singleton start is already stable,
and isolated classes remain singletons (Proposal Section 4.6). Modularity is
recorded as empty (undefined) for these shapes. Every graph with at least one
positive edge goes through the igraph call above unchanged. Note that in normal
Stage 3→4 flow an edgeless configuration is recorded **unavailable** in
`graph-summary.json` and is never partitioned at all; the guard matters for
available-but-empty summary records and for direct API use.

## Graph configurations partitioned

Seven configurations (G0 shared by both rules — never duplicated):

| ConfigId | Rule | Graph | Formula | Edge file |
|---|---|---|---|---|
| `G0` | S (shared) | G0 | S | `G0.csv` |
| `T-G1` | T | G1 | 0.50S + 0.50P | `G1.csv` |
| `T-G2` | T | G2 | 0.50S + 0.25P + 0.25Q | `G2.csv` |
| `T-G3` | T | G3 | 0.75S + 0.125P + 0.125Q | `G3.csv` |
| `T-G4` | T | G4 | 0.25S + 0.375P + 0.375Q | `G4.csv` |
| `E-G1` | E | G1 replay | 0.50S + 0.50P_E | `rule-E/G1.csv` |
| `E-G2` | E | G2 replay | 0.50S + 0.25P_E + 0.25Q_E | `rule-E/G2.csv` |

Full synthetic run: 7 configurations × 10 seeds = **70 attempts**. These are
development runs with `dev-<case>-<config>-s<seed>-a<attempt>` identifiers
(e.g. `dev-efcore-T-G2-s03-a01`). They are **not** the formal Tables C11a–C11g
records (`A01-TG1-01` style, 140 attempts over Todo + Jellyfin); the formal runs
belong to Stage 8 and have not been performed.

## Input validation (graph loader)

`analysis/persistence_graph/graph_loader.py` consumes the Stage 3 directory
unchanged and fails fast (CLI exit 2) on: missing `nodes.csv`; duplicate or empty
class ids; an empty node set; unknown class ids, self-loops, or duplicate edges
(detected after endpoint canonicalisation) in any edge file; negative, zero,
NaN or infinite weights; a `graph-manifest.json` that is malformed, lists a
missing file, or whose SHA-256 hashes disagree with the files on disk; a
`graph-summary.json` whose availability flag, positive-pair count, weight sum or
node count disagrees with the files. Summary keys `G1`/`G1_E` (Stage 3) and
`T-G1`/`E-G1` (Stage 4) are both accepted.

A configuration recorded unavailable stays unavailable and produces ledger rows
with status `unavailable` — missing graph data is never read as an empty
partition. Isolated classes (no positive edge in a graph) stay vertices in that
graph and singletons in its partition.

## Canonical membership

Leiden community numbers are arbitrary (the same grouping can come back numbered
differently), so results are canonicalised (`membership.py`): each community's id
is the **lowest ordinal class identifier among its members**. `memberships.csv`
keeps both the original Leiden label and the canonical id. Two partitions are
equivalent iff their canonical vectors agree class by class; pairwise
co-membership differences are counted with contingency tables in O(N) time (no
N×N matrix). A partition with exactly one community is flagged `collapsed`: it
proposes no boundary at all and must never be read as a service structure.

## Run

```bash
python -m analysis.partition_graphs \
  --input artifacts/dev/graphs --output artifacts/dev/partitions \
  --case efcore --seeds 1-10
```

Options: `--graphs G0,T-G2` (subset; aliases `G1`…`G4`, `G1_E`, `G2_E` accepted),
`--seeds 3` / `--seeds 1,4,7` / `--seeds 1-3,7`, `--attempt N` (recorded in run
ids; retries belong in fresh output directories). `--output` must be empty or
nonexistent. Exit codes: 0 = all checks passed (unavailable configurations are
reported, not failures); 1 = outputs written but a partition failed or a
reproducibility check failed; 2 = invalid input/arguments (nothing written).

## Outputs

| File | Contents | Deterministic? |
|---|---|---|
| `memberships.csv` | one row per class per successful run: original + canonical community, sizes, singleton/isolated flags | yes |
| `communities.csv` | one row per community per successful run, with member lists | yes |
| `partition-summary.csv` | one row per successful run: counts, size min/median/max, singleton count, largest share, collapsed flag, modularity, size vector | yes |
| `reproducibility-checks.json` | in-process replay equivalence per run, identical-graph checks, completeness, unavailable list, overall pass flag | yes |
| `run-ledger.csv` | one row per attempt (success/failure/unavailable) incl. duration and input-file hash | no — durations |
| `partition-diagnostics.jsonl` | one JSON record per attempt with the same evidence | no — durations |
| `partition-manifest.json` | tool/seed/Leiden configuration, Python + igraph versions, input hashes, upstream extraction hashes, hashes of the deterministic outputs | yes |

Median community size can end in `.5` (even number of communities). Modularity
is empty where undefined (edgeless/empty shapes). DurationSeconds in the
ledger/diagnostics includes the in-process replay recomputation described in
`docs/reproducibility.md`.

## Defence-ready summary

"Stage 4 takes each Stage 3 weighted graph exactly as exported, builds the same
undirected igraph graph every time — classes in ordinal order, sorted edges,
unrounded weights — and runs Leiden under the proposal's frozen settings
(modularity, resolution 1.0, beta 0.01, to stability, from singletons) with the
RNG reset from seeds 1–10 before every call. Community labels are canonicalised
by their lowest class id so results compare across machines and processes.
Unavailable graphs stay unavailable, isolated classes stay singletons, collapsed
single-community results are flagged, and every attempt — successful or not — is
in the ledger with its input hash."
