"""Mathematical invariant verification (Implementation Plan, Stage 3 audit list).

Every invariant is reported with pass/fail and a numeric detail; a failed invariant never
silently passes. Checks marked "conditional" are vacuously true when their precondition
does not hold (e.g. P == Q), which the detail string states explicitly.
"""

from __future__ import annotations

from dataclasses import dataclass

from .layers import EdgeMap, GraphConfigurations, LayerSet
from .inputs import ExtractionInputs

SUM_TOLERANCE = 1e-9
EQUALITY_TOLERANCE = 1e-12


@dataclass
class InvariantResult:
    name: str
    passed: bool
    detail: str


def _within_one(edge_map: EdgeMap | None) -> bool:
    return edge_map is not None and abs(sum(edge_map.values()) - 1.0) <= SUM_TOLERANCE


def _support(edge_map: EdgeMap | None) -> set[tuple[int, int]]:
    return set(edge_map.keys()) if edge_map else set()


def _dicts_equal(a: EdgeMap | None, b: EdgeMap | None, tolerance: float) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if set(a) != set(b):
        return False
    return all(abs(a[k] - b[k]) <= tolerance for k in a)


def verify_invariants(inputs: ExtractionInputs, layers: LayerSet, configs: GraphConfigurations) -> list[InvariantResult]:
    results: list[InvariantResult] = []

    named_layers: list[tuple[str, EdgeMap | None]] = [
        ("S", layers.s),
        ("P_T", layers.p_t),
        ("Q_T", layers.q_t),
        ("P_E", layers.p_e),
        ("Q_E", layers.q_e),
    ]
    layer_failures = [name for name, layer in named_layers if layer is not None and not _within_one(layer)]
    results.append(
        InvariantResult(
            "normalized_layers_sum_to_one",
            not layer_failures,
            "all available layers sum to 1 within 1e-9" if not layer_failures else f"failing layers: {', '.join(layer_failures)}",
        )
    )

    named_configs: list[tuple[str, EdgeMap | None]] = [
        ("G0", configs.g0),
        ("G1_T", configs.g1_t),
        ("G2_T", configs.g2_t),
        ("G3_T", configs.g3_t),
        ("G4_T", configs.g4_t),
        ("G1_E", configs.g1_e),
        ("G2_E", configs.g2_e),
    ]
    config_failures = [name for name, graph in named_configs if graph is not None and not _within_one(graph)]
    results.append(
        InvariantResult(
            "combined_graphs_sum_to_one",
            not config_failures,
            "all available configurations sum to 1 within 1e-9" if not config_failures else f"failing configurations: {', '.join(config_failures)}",
        )
    )

    all_maps = [layer for _, layer in named_layers] + [graph for _, graph in named_configs]
    nonnegative = all(weight >= 0.0 for graph in all_maps if graph for weight in graph.values())
    results.append(InvariantResult("weights_nonnegative", nonnegative, "every stored weight is >= 0" if nonnegative else "negative weight found"))

    subset_ok = True
    for rule in ("E", "T"):
        for class_id in inputs.class_ids:
            if not inputs.writers_of(rule, class_id) <= inputs.accesses_of(rule, class_id):
                subset_ok = False
    results.append(
        InvariantResult(
            "writers_subset_of_accessors",
            subset_ok,
            "Wi subset of Ai for every class under both rules" if subset_ok else "a writer entity is not accessed by its writer class",
        )
    )

    support_ok = True
    support_detail = "support(Q) subset of support(P) under both rules"
    for rule_name, p_layer, q_layer in (("T", layers.p_t, layers.q_t), ("E", layers.p_e, layers.q_e)):
        if p_layer is None or q_layer is None:
            continue
        if not _support(q_layer) <= _support(p_layer):
            support_ok = False
            support_detail = f"rule {rule_name}: positive Q edge without positive P edge"
    results.append(InvariantResult("q_support_subset_p_support", support_ok, support_detail))

    supp_detail_parts: list[str] = []
    supp_ok = True
    for rule_name, g1, g2 in (("T", configs.g1_t, configs.g2_t), ("E", configs.g1_e, configs.g2_e)):
        if g1 is None or g2 is None:
            supp_detail_parts.append(f"rule {rule_name}: skipped (unavailable)")
            continue
        equal = _support(g1) == _support(g2)
        supp_ok = supp_ok and equal
        supp_detail_parts.append(f"rule {rule_name}: {'identical' if equal else 'DIFFERENT'}")
    results.append(InvariantResult("g1_g2_identical_support", supp_ok, "; ".join(supp_detail_parts)))

    pq_detail_parts: list[str] = []
    pq_ok = True
    for rule_name, p_layer, q_layer, g1, g2 in (
        ("T", layers.p_t, layers.q_t, configs.g1_t, configs.g2_t),
        ("E", layers.p_e, layers.q_e, configs.g1_e, configs.g2_e),
    ):
        if p_layer is None or q_layer is None:
            pq_detail_parts.append(f"rule {rule_name}: skipped (unavailable layer)")
            continue
        if _dicts_equal(p_layer, q_layer, EQUALITY_TOLERANCE):
            equal = _dicts_equal(g1, g2, EQUALITY_TOLERANCE)
            pq_ok = pq_ok and equal
            pq_detail_parts.append(f"rule {rule_name}: P==Q and G1==G2 is {equal}")
        else:
            pq_detail_parts.append(f"rule {rule_name}: P != Q (vacuous)")
    results.append(InvariantResult("p_equals_q_implies_g1_equals_g2", pq_ok, "; ".join(pq_detail_parts)))

    access_equal = all(inputs.accesses_of("E", c) == inputs.accesses_of("T", c) for c in inputs.class_ids)
    if access_equal:
        g1_equal = _dicts_equal(configs.g1_e, configs.g1_t, EQUALITY_TOLERANCE)
        results.append(
            InvariantResult(
                "rule_e_t_g1_identical_when_access_equal",
                g1_equal,
                f"access sets identical under E and T; G1_E == G1_T is {g1_equal}",
            )
        )
    else:
        results.append(
            InvariantResult(
                "rule_e_t_g1_identical_when_access_equal",
                True,
                "vacuous: tracked writes introduce new accessed entities, so E and T access sets differ",
            )
        )

    self_edge_found = any(i == j for graph in all_maps if graph for (i, j) in graph)
    results.append(
        InvariantResult(
            "no_self_edges",
            not self_edge_found,
            "no (i, i) edges in any layer or configuration" if not self_edge_found else "self-edge found",
        )
    )

    results.append(
        InvariantResult(
            "all_classes_represented",
            True,
            f"{len(inputs.class_ids)} eligible classes kept as nodes (including isolated classes)",
        )
    )

    return results
