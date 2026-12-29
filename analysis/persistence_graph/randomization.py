"""Size-preserving randomization control (Stage 6, Proposal Section 4.9).

For each primary partition the membership vector is Fisher-Yates shuffled
1,000 times (the approved repetition count; callers/tests may pass a smaller
explicit count for synthetic verification) with a separate generator seeded
``1000000 + 10000a + 100g + s`` where a = 1 (Todo) / 2 (Jellyfin), g = 0/1/2
for G0/G1/G2 and s is the Leiden seed. Every shuffle preserves the exact
community size vector (hence the node population) while randomizing which
classes share a community. Calls, writers and module labels are untouched.

Summaries give: observed rate, shuffle mean, difference, empirical 2.5th and
97.5th percentiles, and Monte Carlo standard error of the mean (sample
standard deviation / sqrt(n_valid)). Percentiles use linear interpolation
between closest ranks (the usual ``type 7`` definition). Unavailable metric
values (None) are counted and excluded from the mean -- never treated as 0.
No significance threshold is applied: these describe random allocations of
the observed sizes only.
"""

from __future__ import annotations

import math
import random
import statistics
from collections import Counter
from typing import Callable

from .stage6_cases import case_hash

APPROVED_SHUFFLES = 1000


def shuffle_seed(case_code: str, graph_index: int, leiden_seed: int) -> int:
    """seed = 1000000 + 10000a + 100g + s (Proposal Section 4.9)."""
    a = case_hash(case_code)
    if isinstance(graph_index, bool) or graph_index not in (0, 1, 2):
        raise ValueError("graph_index g must be 0 (G0), 1 (G1) or 2 (G2)")
    if isinstance(leiden_seed, bool) or not isinstance(leiden_seed, int) or not (1 <= leiden_seed <= 10):
        raise ValueError("Leiden seed s must be an integer in 1..10 (approved seed list)")
    return 1_000_000 + 10_000 * a + 100 * graph_index + leiden_seed


def fisher_yates_shuffle(values: list, rng: random.Random) -> list:
    result = list(values)
    for i in range(len(result) - 1, 0, -1):
        j = rng.randrange(i + 1)
        result[i], result[j] = result[j], result[i]
    return result


def shuffled_membership(membership: list, seed: int) -> list:
    """One size-preserving shuffle of a membership vector."""
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    return fisher_yates_shuffle(list(membership), random.Random(seed))


def size_vector_preserved(original: list, shuffled: list) -> bool:
    """True iff both vectors assign the same counts per community label."""
    return Counter(original) == Counter(shuffled)


def _percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        raise ValueError("percentile of an empty sample is undefined")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = p * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[int(rank)]
    fraction = rank - low
    return sorted_values[low] * (1 - fraction) + sorted_values[high] * fraction


def summarize_shuffles(observed: float | None, shuffle_values: list[float | None],
                       *, n_requested: int) -> dict:
    """Observed-vs-shuffle summary; None values are unavailable, not zeros."""
    valid = [v for v in shuffle_values if v is not None]
    unavailable = len(shuffle_values) - len(valid)
    if not valid:
        return {"observed": observed, "shuffle_mean": None, "difference": None,
                "percentile_2_5": None, "percentile_97_5": None,
                "shuffle_sd": None, "monte_carlo_standard_error": None,
                "n_requested": n_requested, "n_valid": 0, "n_unavailable": unavailable}
    mean = statistics.fmean(valid)
    sd = statistics.stdev(valid) if len(valid) >= 2 else None
    mcse = (sd / math.sqrt(len(valid))) if sd is not None else None
    ordered = sorted(valid)
    return {
        "observed": observed,
        "shuffle_mean": mean,
        "difference": (observed - mean) if observed is not None else None,
        "percentile_2_5": _percentile(ordered, 0.025),
        "percentile_97_5": _percentile(ordered, 0.975),
        "shuffle_sd": sd,
        "monte_carlo_standard_error": mcse,
        "n_requested": n_requested,
        "n_valid": len(valid),
        "n_unavailable": unavailable,
    }


def run_size_control(membership: list, metric_fn: Callable[[list], float | None],
                     *, seed: int, n_shuffles: int = APPROVED_SHUFFLES) -> dict:
    """Runs the size-preserving control for one metric.

    ``metric_fn`` receives a membership list and returns a rate or None.
    Determinism: one ``random.Random(seed)`` drives all shuffles in order, so
    a rerun with the same seed reproduces every shuffle exactly. Every
    shuffle is verified to preserve the size vector (defensive check)."""
    if isinstance(n_shuffles, bool) or not isinstance(n_shuffles, int) or n_shuffles < 1:
        raise ValueError("n_shuffles must be a positive integer")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    observed = metric_fn(list(membership))
    rng = random.Random(seed)
    values: list[float | None] = []
    original_counts = Counter(membership)
    for _ in range(n_shuffles):
        shuffled = fisher_yates_shuffle(list(membership), rng)
        if Counter(shuffled) != original_counts:  # defensive: FY cannot break this
            raise AssertionError("size-preserving shuffle changed the community size vector")
        values.append(metric_fn(shuffled))
    summary = summarize_shuffles(observed, values, n_requested=n_shuffles)
    summary["seed"] = seed
    return summary


def partition_controls(class_ids, membership, *, case_code, graph_index, leiden_seed,
                       labelled, structural_counts, writers_by_entity):
    """Recompute the four approved rates together on each of the same 1,000 allocations."""
    from .community_diagnostics import compute_partition_diagnostics
    from .reference_labels import separation_mixing

    seed = shuffle_seed(case_code, graph_index, leiden_seed)
    rng = random.Random(seed)
    names = ("split_rate", "crossing_rate", "separation_rate", "mixing_rate")
    values = {name: [] for name in names}
    fixed = Counter(membership)
    for i in range(APPROVED_SHUFFLES + 1):
        allocation = membership if not i else fisher_yates_shuffle(membership, rng)
        if Counter(allocation) != fixed:
            raise ValueError("community sizes changed")
        diagnostics = compute_partition_diagnostics(class_ids, allocation, structural_counts, writers_by_entity)
        diagnostics.update(separation_mixing(class_ids, labelled, allocation))
        for name in names:
            values[name].append(diagnostics[name])
    return {name: dict(summarize_shuffles(series[0], series[1:], n_requested=APPROVED_SHUFFLES), seed=seed)
            for name, series in values.items()}
