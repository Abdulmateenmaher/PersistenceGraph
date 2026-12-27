"""Edge-difference analysis over the union of positive edges (absent edges are zero).

Primary contrasts (Rule T): G1-G0, G2-G1, G2-G0. Identity checked on every run:
G2-G1 = 0.25*(Q-P). Classification uses the primary tolerance 1e-12 and is repeated at
1e-13 and 1e-11. Original unrounded weights are preserved everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass

from .layers import EdgeMap

PRIMARY_TOLERANCE = 1e-12
TOLERANCES = (1e-13, 1e-12, 1e-11)

INCREASED = "increased"
DECREASED = "decreased"
UNCHANGED = "unchanged"


def classify(difference: float, tolerance: float) -> str:
    if difference > tolerance:
        return INCREASED
    if difference < -tolerance:
        return DECREASED
    return UNCHANGED


@dataclass
class ContrastResult:
    name: str  # e.g. "G1-G0"
    available: bool
    pairs_compared: int
    counts_by_tolerance: dict[str, dict[str, int]]  # tolerance repr -> classification counts
    sum_abs: float
    mean_abs: float
    max_abs: float
    differences: dict[tuple[int, int], float]  # signed per-pair differences (union support)


def contrast(name: str, higher: EdgeMap | None, lower: EdgeMap | None) -> ContrastResult:
    """Signed per-edge differences higher-lower over the union of positive edges."""
    if higher is None or lower is None:
        return ContrastResult(
            name=name,
            available=False,
            pairs_compared=0,
            counts_by_tolerance={_tol_key(tol): {"increased": 0, "decreased": 0, "unchanged": 0, "changed": 0} for tol in TOLERANCES},
            sum_abs=0.0,
            mean_abs=0.0,
            max_abs=0.0,
            differences={},
        )

    pairs = sorted(set(higher) | set(lower))
    differences = {pair: higher.get(pair, 0.0) - lower.get(pair, 0.0) for pair in pairs}

    counts: dict[str, dict[str, int]] = {}
    for tol in TOLERANCES:
        tally = {INCREASED: 0, DECREASED: 0, UNCHANGED: 0}
        for diff in differences.values():
            tally[classify(diff, tol)] += 1
        tally["changed"] = tally[INCREASED] + tally[DECREASED]
        counts[_tol_key(tol)] = tally

    sum_abs = sum(abs(d) for d in differences.values())
    return ContrastResult(
        name=name,
        available=True,
        pairs_compared=len(pairs),
        counts_by_tolerance=counts,
        sum_abs=sum_abs,
        mean_abs=(sum_abs / len(pairs)) if pairs else 0.0,
        max_abs=max((abs(d) for d in differences.values()), default=0.0),
        differences=differences,
    )


def _tol_key(tolerance: float) -> str:
    return repr(tolerance)


def identity_max_deviation(g1: EdgeMap | None, g2: EdgeMap | None, p_layer: EdgeMap | None, q_layer: EdgeMap | None) -> float | None:
    """Max |(G2-G1) - 0.25*(Q-P)| over the union of supports; None when any input is unavailable."""
    if g1 is None or g2 is None or p_layer is None or q_layer is None:
        return None
    pairs = set(g1) | set(g2) | set(p_layer) | set(q_layer)
    deviation = 0.0
    for pair in pairs:
        lhs = g2.get(pair, 0.0) - g1.get(pair, 0.0)
        rhs = 0.25 * (q_layer.get(pair, 0.0) - p_layer.get(pair, 0.0))
        deviation = max(deviation, abs(lhs - rhs))
    return deviation
