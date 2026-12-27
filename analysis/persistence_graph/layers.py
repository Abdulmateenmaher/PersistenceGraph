"""Raw layer construction, normalization and the five approved graph configurations.

Mathematical model (Implementation Plan, Stage 3; proposal Sections 4.4-4.9):
for every unordered pair of distinct classes i < j (ordinal class order),
  c_ij = number of distinct direct call sites in both directions (self-calls excluded)
  p_ij = J(A_i, A_j)   with A the accessed-entity sets
  q_ij = J(W_i, W_j)   with W the written-entity sets
  J(X, Y) = |X inter Y| / |X union Y|, and J = 0 when both sets are empty.
Each raw layer is normalized independently: N(x)_ij = x_ij / T(x) where T(x) is the sum of raw
weights over all unordered pairs. A zero-total layer is unavailable (never divide by zero, never
redistribute weight); configurations needing it are unavailable too.
Configurations: G0=S, G1=0.50S+0.50P, G2=0.50S+0.25P+0.25Q, G3=0.75S+0.125P+0.125Q,
G4=0.25S+0.375P+0.375Q. Primary rule T for G0-G4; Rule E replays G1 and G2 (G0 is shared).
All layers are sparse: only positive edges are stored; every class stays a node.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .inputs import ExtractionInputs

# Sparse edge maps are keyed by (i, j) class-index pairs with i < j.
EdgeMap = dict[tuple[int, int], float]


@dataclass
class LayerSet:
    """Raw and normalized layers for one extraction rule (plus shared structure)."""

    structural_raw: dict[tuple[int, int], int]
    access_raw_t: EdgeMap
    writes_raw_t: EdgeMap
    access_raw_e: EdgeMap
    writes_raw_e: EdgeMap
    s: EdgeMap | None  # normalized structural layer (None when unavailable)
    p_t: EdgeMap | None
    q_t: EdgeMap | None
    p_e: EdgeMap | None
    q_e: EdgeMap | None


@dataclass
class GraphConfigurations:
    """Combined graphs. None means unavailable (a required layer has zero total weight)."""

    g0: EdgeMap | None
    g1_t: EdgeMap | None
    g2_t: EdgeMap | None
    g3_t: EdgeMap | None
    g4_t: EdgeMap | None
    g1_e: EdgeMap | None
    g2_e: EdgeMap | None


def structural_raw_pairs(calls: list[dict], index_of: dict[str, int]) -> tuple[dict[tuple[int, int], int], int, int]:
    """Counts distinct direct call sites per unordered pair (both directions combined).

    Returns (counts, ignored, duplicates): self-calls and calls touching classes outside the
    node set are ignored and counted; repeated SiteId records are duplicates and counted once
    (the first record wins), per the definition c_ij = *distinct* direct call sites.
    """
    counts: dict[tuple[int, int], int] = defaultdict(int)
    seen_sites: set[str] = set()
    ignored = 0
    duplicates = 0
    for call in calls:
        site_id = call["siteid"]
        if site_id in seen_sites:
            duplicates += 1
            continue
        seen_sites.add(site_id)
        caller = call["caller"]
        target = call["target"]
        if caller == target or caller not in index_of or target not in index_of:
            ignored += 1
            continue
        i, j = index_of[caller], index_of[target]
        if i > j:
            i, j = j, i
        counts[(i, j)] += 1
    return dict(counts), ignored, duplicates


def jaccard_pairs(sets_by_index: list[frozenset[str]]) -> EdgeMap:
    """Jaccard similarities for all pairs sharing at least one element, via an inverted index.

    Pairs with an empty intersection have similarity 0, as do pairs whose union is empty
    (both sets empty), so only positive-intersection pairs need an entry.
    """
    inverted: dict[str, list[int]] = defaultdict(list)
    for idx, entity_set in enumerate(sets_by_index):
        for entity in entity_set:
            inverted[entity].append(idx)

    intersections: dict[tuple[int, int], int] = defaultdict(int)
    for members in inverted.values():
        # members is ascending because class indices are visited in order.
        for a_pos in range(len(members)):
            i = members[a_pos]
            for b_pos in range(a_pos + 1, len(members)):
                intersections[(i, members[b_pos])] += 1

    result: EdgeMap = {}
    for (i, j), shared in intersections.items():
        union_size = len(sets_by_index[i]) + len(sets_by_index[j]) - shared
        if union_size > 0:
            result[(i, j)] = shared / union_size
    return result


def normalize(edge_map: EdgeMap) -> EdgeMap | None:
    """Divide every weight by the layer total. Returns None for a zero-total (unavailable) layer."""
    total = sum(edge_map.values())
    if total == 0.0:
        return None
    return {pair: weight / total for pair, weight in edge_map.items() if weight > 0.0}


def combine(terms: list[tuple[EdgeMap, float]]) -> EdgeMap | None:
    """Weighted sum of normalized layers. None if any required layer is unavailable."""
    if any(layer is None for layer, _ in terms):
        return None
    combined: EdgeMap = defaultdict(float)
    for layer, coefficient in terms:
        if layer is None:
            return None
        for pair, weight in layer.items():
            combined[pair] += coefficient * weight
    return {pair: weight for pair, weight in combined.items() if weight > 0.0}


def build_layers(inputs) -> tuple[LayerSet, GraphConfigurations]:
    """Builds raw + normalized layers and configurations from validated inputs."""
    class_ids = inputs.class_ids
    index_of = {class_id: idx for idx, class_id in enumerate(class_ids)}

    structural_raw, ignored, duplicates = structural_raw_pairs(inputs.calls, index_of)
    inputs.ignored_call_sites = ignored
    inputs.duplicate_call_records = duplicates

    def sets_lists(rule: str):
        access_sets = [inputs.accesses_of(rule, class_id) for class_id in class_ids]
        write_sets = [inputs.writers_of(rule, class_id) for class_id in class_ids]
        return access_sets, write_sets

    access_sets_t, write_sets_t = sets_lists("T")
    access_sets_e, write_sets_e = sets_lists("E")

    access_raw_t = jaccard_pairs(access_sets_t)
    writes_raw_t = jaccard_pairs(write_sets_t)
    access_raw_e = jaccard_pairs(access_sets_e)
    writes_raw_e = jaccard_pairs(write_sets_e)

    s_layer = normalize({pair: float(count) for pair, count in structural_raw.items()})
    p_t = normalize(access_raw_t)
    q_t = normalize(writes_raw_t)
    p_e = normalize(access_raw_e)
    q_e = normalize(writes_raw_e)

    layers = LayerSet(
        structural_raw=structural_raw,
        access_raw_t=access_raw_t,
        writes_raw_t=writes_raw_t,
        access_raw_e=access_raw_e,
        writes_raw_e=writes_raw_e,
        s=s_layer,
        p_t=p_t,
        q_t=q_t,
        p_e=p_e,
        q_e=q_e,
    )

    # G0 reuses the normalized structural layer itself (shared by both rules).
    g0 = dict(s_layer) if s_layer is not None else None
    configs = GraphConfigurations(
        g0=g0,
        g1_t=combine([(s_layer, 0.50), (p_t, 0.50)]),
        g2_t=combine([(s_layer, 0.50), (p_t, 0.25), (q_t, 0.25)]),
        g3_t=combine([(s_layer, 0.75), (p_t, 0.125), (q_t, 0.125)]),
        g4_t=combine([(s_layer, 0.25), (p_t, 0.375), (q_t, 0.375)]),
        g1_e=combine([(s_layer, 0.50), (p_e, 0.50)]),
        g2_e=combine([(s_layer, 0.50), (p_e, 0.25), (q_e, 0.25)]),
    )
    return layers, configs


def layer_total(edge_map: EdgeMap | None) -> float:
    if edge_map is None:
        return 0.0
    return float(sum(edge_map.values()))


def raw_total(edge_map: dict) -> float:
    return float(sum(edge_map.values()))
