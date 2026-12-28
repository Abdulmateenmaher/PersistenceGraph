"""Reproducible Leiden partitioning with igraph (Stage 4).

Implements exactly the approved proposal semantics (Proposal Section 4.10): an
undirected graph whose vertices are the eligible classes in ordinal order, weights
from the Stage 3 edge files, then, per seed,

    ig.set_random_number_generator(random.Random(seed))
    partition = graph.community_leiden(
        objective_function="modularity", weights="weight",
        resolution=1.0, beta=0.01, n_iterations=-1,
        initial_membership=list(range(graph.vcount())))

No other objective, algorithm or hyperparameter is substituted anywhere.

Degenerate-case guard (verified against pinned igraph 0.11.9 / C library 0.10.16):
on a graph with no edges, igraph's modularity Leiden with ``n_iterations=-1`` never
terminates, and modularity itself is undefined (NaN). This module therefore returns
the singleton partition directly when the graph has no edges (and the empty
membership for a zero-vertex graph). That is not a different clustering choice: with
no edges no vertex has a neighbouring community it could move to, so the singleton
start required by the protocol is already the stable result, and isolated classes
remain singletons by design (Proposal Section 4.6). Every graph with at least one
positive edge goes through the igraph call above unchanged.

The igraph random-number generator is process-global process state: partitioning
must run sequentially in one process, resetting the generator before each call,
exactly as the protocol prescribes. Do not call this module from concurrent threads.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable

OBJECTIVE_FUNCTION = "modularity"
RESOLUTION = 1.0
BETA = 0.01
N_ITERATIONS = -1
WEIGHT_ATTRIBUTE = "weight"


class LeidenUnavailableError(RuntimeError):
    """Raised when the pinned python-igraph dependency cannot be imported."""


_IGRAPH = None


def _load_igraph():
    global _IGRAPH
    if _IGRAPH is None:
        try:
            import igraph as ig
        except ImportError as exc:
            raise LeidenUnavailableError(
                "python-igraph is required for Stage 4 partitioning. Install the pinned "
                "dependency into the analysis virtual environment (igraph==0.11.9; see "
                "analysis/requirements.txt and docs/reproducibility.md)."
            ) from exc
        _IGRAPH = ig
    return _IGRAPH


def igraph_versions() -> tuple[str, str]:
    """(python-igraph version, underlying igraph C library version)."""
    ig = _load_igraph()
    return str(ig.__version__), str(ig.__igraph_version__)


def _validate_seed(seed) -> int:
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"seed must be an integer, got {seed!r}")
    if seed < 0:
        raise ValueError(f"seed must be non-negative, got {seed}")
    return seed


def build_igraph_graph(class_ids: list[str], edges: Iterable[tuple[str, str, float]]):
    """Builds the undirected igraph graph: ordinal class order, canonical sorted
    endpoints ``i < j``, unrounded positive weights in the ``weight`` attribute.

    ``edges`` holds (class_a, class_b, weight) triples by class identifier; endpoint
    order inside a triple is canonicalised here. Unknown classes, self-loops,
    duplicate pairs (after canonicalisation) and non-finite or non-positive weights
    are rejected, mirroring the Stage 3 file rules.
    """
    ig = _load_igraph()
    if len(set(class_ids)) != len(class_ids):
        raise ValueError("class identifiers must be unique")
    index_of = {class_id: idx for idx, class_id in enumerate(class_ids)}

    indexed: list[tuple[int, int, float]] = []
    seen: set[tuple[int, int]] = set()
    for position, edge in enumerate(edges):
        try:
            class_a, class_b, weight = edge
        except (TypeError, ValueError) as exc:
            raise ValueError(f"edge {position}: expected a (class_a, class_b, weight) triple") from exc
        if class_a == class_b:
            raise ValueError(f"edge {position}: self-loop on '{class_a}' is not a valid graph edge")
        for class_id in (class_a, class_b):
            if class_id not in index_of:
                raise ValueError(f"edge {position}: unknown class identifier '{class_id}'")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            raise ValueError(f"edge {position}: weight must be a number, got {weight!r}")
        weight = float(weight)
        if not math.isfinite(weight):
            raise ValueError(f"edge {position}: weight is not finite ({weight!r})")
        if weight <= 0.0:
            raise ValueError(f"edge {position}: weight must be positive, got {weight}")
        i, j = index_of[class_a], index_of[class_b]
        if i > j:
            i, j = j, i
        if (i, j) in seen:
            raise ValueError(f"edge {position}: duplicate edge for vertex pair ({i}, {j})")
        seen.add((i, j))
        indexed.append((i, j, weight))

    indexed.sort()
    if indexed:
        graph = ig.Graph(n=len(class_ids), edges=[(i, j) for i, j, _ in indexed], directed=False)
        graph.es[WEIGHT_ATTRIBUTE] = [w for _, _, w in indexed]
    else:
        # An edge attribute only materialises once an edge exists; create it explicitly
        # so edgeless graphs carry the same attribute schema as every other run.
        graph = ig.Graph(n=len(class_ids), edges=[], directed=False, edge_attrs={WEIGHT_ATTRIBUTE: []})
    if len(class_ids):
        graph.vs["name"] = list(class_ids)
    return graph


def partition_graph(graph, seed: int) -> list[int]:
    """Runs the approved Leiden call for one seed and returns the raw membership list.

    Vertices keep the order of ``class_ids`` used to build the graph. See the module
    docstring for the edgeless/empty degenerate guard.
    """
    seed = _validate_seed(seed)
    if graph.vcount() == 0:
        return []
    if graph.ecount() == 0:
        return list(range(graph.vcount()))
    ig = _load_igraph()
    ig.set_random_number_generator(random.Random(seed))
    partition = graph.community_leiden(
        objective_function=OBJECTIVE_FUNCTION,
        weights=WEIGHT_ATTRIBUTE,
        resolution=RESOLUTION,
        beta=BETA,
        n_iterations=N_ITERATIONS,
        initial_membership=list(range(graph.vcount())),
    )
    membership = list(partition.membership)
    if len(membership) != graph.vcount():
        raise ValueError(f"Leiden returned {len(membership)} assignments for {graph.vcount()} vertices")
    return membership


def modularity_of(graph, membership) -> float | None:
    """Modularity (resolution 1.0) of a membership, or None where undefined.

    Undefined for a zero-vertex or edgeless graph (igraph returns NaN there) and
    whenever the computed value is not finite.
    """
    if graph.vcount() == 0 or graph.ecount() == 0:
        return None
    value = float(graph.modularity(list(membership), weights=WEIGHT_ATTRIBUTE, resolution=RESOLUTION))
    return value if math.isfinite(value) else None


def partition_edges(class_ids: list[str], edges, seed: int):
    """Convenience wrapper: build the graph, partition it, and score modularity.

    Returns (membership, modularity, graph).
    """
    graph = build_igraph_graph(class_ids, edges)
    membership = partition_graph(graph, seed)
    return membership, modularity_of(graph, membership), graph
