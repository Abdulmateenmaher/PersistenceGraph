"""Graph comparison reporting for Stage 6 (Proposal Sections 4.7-4.8).

Extends the Stage 3 ``differences`` module (which owns the signed contrasts,
the ``G2 - G1 = 0.25*(Q - P)`` identity and tolerance classification) with
Stage 6 reporting semantics:

- added edges  = positive in the target, absent (zero) in the comparator;
- removed edges = absent in the target, positive in the comparator;
- changed edges = union pairs whose |difference| exceeds the tolerance but
  which exist (positive) in both graphs;
- empty-union contrasts report total 0 with mean/max UNDEFINED (None),
  per the proposal ("An empty union has zero total and undefined mean
  and maximum") -- unlike the Stage 3 numeric defaults, reporting here
  never substitutes 0 for an undefined statistic;
- identical P and Q, empty (unavailable) layers and unavailable
  configurations are reported explicitly, never as zeros.

Primary contrasts: G1-G0, G2-G1, G2-G0 under Rule T, replayed under Rule E
for G1/G2. No normalization or weight redistribution happens here.
"""

from __future__ import annotations

import math

from .differences import PRIMARY_TOLERANCE, contrast, identity_max_deviation
from .layers import EdgeMap, GraphConfigurations, LayerSet

PRIMARY_CONTRASTS_T = (("G1-G0", "g1_t", "g0"), ("G2-G1", "g2_t", "g1_t"), ("G2-G0", "g2_t", "g0"))
PRIMARY_CONTRASTS_E = (("G1-G0", "g1_e", "g0"), ("G2-G1", "g2_e", "g1_e"), ("G2-G0", "g2_e", "g0"))


def layers_identical(first: EdgeMap | None, second: EdgeMap | None,
                     tolerance: float = PRIMARY_TOLERANCE) -> bool | None:
    """True/False when both layers are available; None when either is unavailable."""
    if first is None or second is None:
        return None
    if set(first) != set(second):
        return False
    return all(abs(first[p] - second[p]) <= tolerance for p in first)


def _support(edge_map: EdgeMap | None) -> set:
    return set(edge_map) if edge_map else set()


def compare_graphs(name: str, higher: EdgeMap | None, lower: EdgeMap | None,
                   *, tolerance: float = PRIMARY_TOLERANCE) -> dict:
    """Full comparison record for one directed contrast higher - lower."""
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("invalid contrast tolerance")
    for edges in (higher, lower):
        if edges is not None and any(i >= j or i < 0 or not math.isfinite(w) or w <= 0
                                     for (i, j), w in edges.items()):
            raise ValueError("expected positive finite weights on canonical pairs")
    base = contrast(name, higher, lower)
    if higher is None or lower is None:
        missing = [label for label, graph in ((name.split("-")[0], higher), (name.split("-")[-1], lower))
                   if graph is None]
        return {
            "contrast": name, "available": False,
            "unavailable_reason": f"unavailable configuration(s): {', '.join(missing) or 'unknown'}",
            "pairs_compared": 0, "added_edges": None, "removed_edges": None,
            "changed_edges": None, "unchanged_edges": None,
            "increased": None, "decreased": None,
            "total_abs_difference": None, "mean_abs_difference": None,
            "max_abs_difference": None, "signed_sum_difference": None,
            "identical_graphs": None,
            "differences": {}, "absolute_differences": {}, "changed_pairs": None,
            "counts_by_tolerance": None, "exactly_equal": None,
        }
    higher_support, lower_support = _support(higher), _support(lower)
    added = sorted(higher_support - lower_support)
    removed = sorted(lower_support - higher_support)
    both = higher_support & lower_support
    changed_both = [p for p in sorted(both) if abs(higher[p] - lower[p]) > tolerance]
    counts = base.counts_by_tolerance[repr(tolerance)] if repr(tolerance) in base.counts_by_tolerance else None
    if counts is None:  # arbitrary tolerance: classify here
        from .differences import classify
        tally = {"increased": 0, "decreased": 0, "unchanged": 0}
        for diff in base.differences.values():
            tally[classify(diff, tolerance)] += 1
        tally["changed"] = tally["increased"] + tally["decreased"]
        counts = tally
    identical = (higher_support == lower_support
                 and all(abs(higher.get(p, 0.0) - lower.get(p, 0.0)) <= tolerance
                         for p in higher_support | lower_support))
    empty_union = base.pairs_compared == 0
    return {
        "contrast": name, "available": True, "unavailable_reason": None,
        "pairs_compared": base.pairs_compared,
        "added_edges": len(added), "added_edge_pairs": [list(p) for p in added],
        "removed_edges": len(removed), "removed_edge_pairs": [list(p) for p in removed],
        "changed_edges": len(changed_both),
        "changed_pairs": counts["changed"],
        "counts_by_tolerance": base.counts_by_tolerance,
        "exactly_equal": higher == lower,
        "absolute_differences": {f"{i}-{j}": abs(d) for (i, j), d in sorted(base.differences.items())},
        "unchanged_edges": base.pairs_compared - counts["changed"],
        "increased": counts["increased"], "decreased": counts["decreased"],
        "total_abs_difference": base.sum_abs,
        "mean_abs_difference": None if empty_union else base.mean_abs,
        "max_abs_difference": None if empty_union else base.max_abs,
        "signed_sum_difference": sum(base.differences.values()),
        "identical_graphs": identical,
        "differences": {f"{i}-{j}": d for (i, j), d in sorted(base.differences.items())},
    }


def build_comparison_report(layers: LayerSet, configs: GraphConfigurations,
                            *, tolerance: float = PRIMARY_TOLERANCE) -> dict:
    """Comparison report over all primary contrasts for both rules.

    Includes per-rule identity deviation, P==Q status, empty-layer flags and
    G1/G2 support equality (proposal: G1 and G2 must share support)."""
    def config_map(attr: str):
        return getattr(configs, attr)

    contrasts: dict[str, list[dict]] = {}
    for label, spec in (("T", PRIMARY_CONTRASTS_T), ("E", PRIMARY_CONTRASTS_E)):
        contrasts[label] = [compare_graphs(name, config_map(hi), config_map(lo), tolerance=tolerance)
                            for name, hi, lo in spec]

    identity: dict[str, dict] = {}
    for label, g1, g2, p_layer, q_layer in (
        ("T", configs.g1_t, configs.g2_t, layers.p_t, layers.q_t),
        ("E", configs.g1_e, configs.g2_e, layers.p_e, layers.q_e),
    ):
        identity[label] = {
            "identity_max_deviation": identity_max_deviation(g1, g2, p_layer, q_layer),
            "p_equals_q": layers_identical(p_layer, q_layer, tolerance),
            "p_available": p_layer is not None,
            "q_available": q_layer is not None,
            "g1_g2_support_equal": (None if g1 is None or g2 is None
                                    else _support(g1) == _support(g2)),
        }

    layer_status = {
        "S": layers.s is not None, "P_T": layers.p_t is not None, "Q_T": layers.q_t is not None,
        "P_E": layers.p_e is not None, "Q_E": layers.q_e is not None,
    }
    config_status = {
        name: getattr(configs, attr) is not None
        for name, attr in (("G0", "g0"), ("G1_T", "g1_t"), ("G2_T", "g2_t"), ("G3_T", "g3_t"),
                           ("G4_T", "g4_t"), ("G1_E", "g1_e"), ("G2_E", "g2_e"))
    }
    return {
        "tolerance": tolerance,
        "layer_available": layer_status,
        "configuration_available": config_status,
        "unavailable_reasons": {
            name: [f"zero-total layer {layer}" for layer in
                   (["S"] + (["P_" + name[-1]] if name != "G0" else []) +
                    (["Q_" + name[-1]] if name.startswith(("G2", "G3", "G4")) else []))
                   if not layer_status[layer]]
            for name, available in config_status.items() if not available
        },
        "contrasts": contrasts,
        "identity": identity,
        "empty_layers": [name for name, ok in layer_status.items() if not ok],
    }
