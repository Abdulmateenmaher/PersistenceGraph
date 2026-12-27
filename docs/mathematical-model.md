# Mathematical model (formula → code)

The model is fixed by the accepted proposal (Sections 4.4–4.9, Appendices A/B, Tables C1/C3/C5–C8).
This page maps every formula to its implementation in `analysis/persistence_graph/`.

## Nodes and pairs

Eligible production classes are the nodes (isolated classes included). For every unordered pair
of distinct classes `i < j` (ordinal order of class identifiers) the three raw layers are:

| Quantity | Definition | Code |
|---|---|---|
| `c_ij` | number of **distinct** direct call sites between i and j in both directions (self-calls excluded; repeated SiteId records counted once) | `layers.structural_raw_pairs` |
| `p_ij = J(A_i, A_j)` | Jaccard similarity of accessed-entity sets | `layers.jaccard_pairs` (inverted index) |
| `q_ij = J(W_i, W_j)` | Jaccard similarity of written-entity sets | `layers.jaccard_pairs` |
| `J(X,Y) = \|X∩Y\| / \|X∪Y\|` | with `J(∅,∅) = 0` (handled implicitly: empty intersections store no edge) | `layers.jaccard_pairs` |

## Normalization

Each layer is normalized independently by its pair total: `N(x)_ij = x_ij / T(x)`,
`T(x) = Σ_{i<j} x_ij`. Totals are named `S = N(c)`, `P = N(p)`, `Q = N(q)`.

- A zero-total layer is **unavailable** (never divide by zero, never redistribute weight):
  `layers.normalize` returns `None`; any configuration needing it is unavailable too.
- Unavailable layers/configurations still produce a header-only CSV and are recorded in
  `graph-summary.json`.

## Configurations (Rule T primary)

| Graph | Formula | Code |
|---|---|---|
| G0 | `S` | `layers.build_layers` (`g0`) |
| G1 | `0.50·S + 0.50·P` | `layers.build_layers` (`g1_t`) |
| G2 | `0.50·S + 0.25·P + 0.25·Q` | `layers.build_layers` (`g2_t`) |
| G3 | `0.75·S + 0.125·P + 0.125·Q` | `layers.build_layers` (`g3_t`) |
| G4 | `0.25·S + 0.375·P + 0.375·Q` | `layers.build_layers` (`g4_t`) |

Rule E replays G1 and G2 with `P_E`, `Q_E` (G0 is shared): `g1_e`, `g2_e`.
Weighted sums are computed by `layers.combine`; it returns `None` if any required layer is
unavailable.

## Edge differences

Contrasts `G1−G0`, `G2−G1`, `G2−G0` are computed over the union of positive edges (absent = 0)
by `differences.contrast`. Each pair is classified
increased/decreased/unchanged at tolerances 1e-13, 1e-12 (primary), 1e-11
(`differences.classify`). Counts, Σ|diff|, mean and max are reported. The identity

```
G2 − G1 = 0.25·(Q − P)
```

is verified on every run (`differences.identity_max_deviation`, reported in
`graph-summary.json` as `identityCheckG2MinusG1`).

## Invariants (verified every run)

`verify.verify_invariants` checks, with numeric detail:

1. every available normalized layer sums to 1 (tolerance 1e-9);
2. every available configuration sums to 1;
3. all weights non-negative;
4. `W_i ⊆ A_i` for every class under both rules (also enforced at input load);
5. positive Q ⇒ positive P (support inclusion);
6. G1/G2 identical support per rule;
7. `P = Q ⇒ G1 = G2` (vacuous when P ≠ Q, stated explicitly);
8. tracked writes adding no new accessed entities ⇒ E/T G1 identical (vacuous otherwise);
9. no self-edges;
10. every eligible class present as a node.

## Connectivity (from G0, before clustering)

`connectivity.compute_connectivity` uses the support of G0: degree, strength (weighted degree),
components (deterministic id = lowest class identifier), isolated classes, and entity groups over
Rule T writers with ≥ 2 writers:

- **A**: multi-writer entities; **B**: writers in one component; **C**: writers spanning
  components (B and C partition A); **D**: has an isolated writer (overlapping diagnostic,
  never added to totals).

## Worked acceptance example

X and Y write Order; Z only reads Order; all access only Order; only call X→Z:

```
S = (0, 1, 0)        over pairs (XY, XZ, YZ)
P = (1/3, 1/3, 1/3)  Q = (1, 0, 0)
G1 = (1/6, 2/3, 1/6) G2 = (1/3, 7/12, 1/12)   Σ|G2−G1| = 1/3
```

Asserted exactly in `analysis/tests/test_graph_construction.py::TestMathAcceptance`.
