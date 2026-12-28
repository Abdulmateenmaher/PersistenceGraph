"""Canonical membership and partition-shape summaries (Stage 4).

Leiden returns arbitrary integer community labels: the same grouping found with a
different label numbering is the same partition. Everywhere in Stage 4 a partition is
therefore handled in *canonical* form:

- communities are grouped by their original Leiden label;
- the canonical community identifier of a group is the lowest (ordinal) class
  identifier among its members;
- two partitions of the same ordered class list are equivalent exactly when their
  canonical community identifiers agree class by class (equivalently: one class pair
  is grouped together in one partition if and only if it is in the other).

Co-membership comparisons use contingency counts, never a dense N x N matrix.
"""

from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class MembershipRow:
    class_id: str
    vertex_index: int
    original_membership: int
    canonical_community_id: str
    community_size: int
    singleton_community: bool
    isolated_in_graph: bool


@dataclass(frozen=True)
class CommunityRecord:
    canonical_community_id: str
    original_membership: int
    members: tuple[str, ...]  # ordinal class order
    size: int
    singleton: bool
    isolated_vertex: bool  # singleton community holding an isolated vertex


@dataclass(frozen=True)
class PartitionStats:
    vertex_count: int
    community_count: int
    min_size: int | None
    median_size: float | None  # may end in .5 for an even number of communities
    max_size: int | None
    singleton_count: int
    largest_share: float | None  # largest community / vertex count; None when undefined
    collapsed: bool  # exactly one community (and at least one vertex)
    size_vector: tuple[int, ...]  # community sizes in canonical community order
    sizes_sum: int


@dataclass(frozen=True)
class CanonicalPartition:
    rows: tuple[MembershipRow, ...]  # one per class, in the input class order
    communities: tuple[CommunityRecord, ...]  # sorted by canonical community id
    stats: PartitionStats
    canonical_vector: tuple[str, ...]  # canonical community id per class, input order


def _check_membership(class_ids: list[str], membership) -> list[int]:
    labels = list(membership)
    if len(labels) != len(class_ids):
        raise ValueError(
            f"membership has {len(labels)} assignments for {len(class_ids)} classes; "
            "every class must be assigned exactly once"
        )
    for label in labels:
        if isinstance(label, bool) or not isinstance(label, int):
            raise ValueError(f"community membership labels must be integers, got {label!r}")
    return labels


def canonicalize_membership(
    class_ids: list[str],
    membership,
    isolated_class_ids=frozenset(),
) -> CanonicalPartition:
    """Groups a raw Leiden membership vector into canonical communities and shape statistics."""
    if len(set(class_ids)) != len(class_ids):
        raise ValueError("class identifiers must be unique")
    for class_id in class_ids:
        if not isinstance(class_id, str) or not class_id:
            raise ValueError(f"class identifiers must be non-empty strings, got {class_id!r}")
    isolated = set(isolated_class_ids)
    unknown_isolated = isolated - set(class_ids)
    if unknown_isolated:
        raise ValueError(f"isolated class identifiers not in the class list: {sorted(unknown_isolated)}")
    labels = _check_membership(class_ids, membership)

    groups: dict[int, list[int]] = {}
    for index, label in enumerate(labels):
        groups.setdefault(label, []).append(index)

    communities: list[CommunityRecord] = []
    canonical_of_label: dict[int, str] = {}
    size_of_label: dict[int, int] = {}
    for label, indices in groups.items():
        members = tuple(sorted(class_ids[i] for i in indices))
        canonical_id = members[0]  # lowest stable class identifier in the group
        canonical_of_label[label] = canonical_id
        size_of_label[label] = len(indices)
        communities.append(
            CommunityRecord(
                canonical_community_id=canonical_id,
                original_membership=label,
                members=members,
                size=len(indices),
                singleton=len(indices) == 1,
                isolated_vertex=len(indices) == 1 and members[0] in isolated,
            )
        )
    communities.sort(key=lambda c: c.canonical_community_id)
    community_tuple = tuple(communities)

    rows: list[MembershipRow] = []
    canonical_vector: list[str] = []
    for index, class_id in enumerate(class_ids):
        label = labels[index]
        canonical_id = canonical_of_label[label]
        canonical_vector.append(canonical_id)
        rows.append(
            MembershipRow(
                class_id=class_id,
                vertex_index=index,
                original_membership=label,
                canonical_community_id=canonical_id,
                community_size=size_of_label[label],
                singleton_community=size_of_label[label] == 1,
                isolated_in_graph=class_id in isolated,
            )
        )

    sizes = [c.size for c in community_tuple]
    vertex_count = len(class_ids)
    stats = PartitionStats(
        vertex_count=vertex_count,
        community_count=len(community_tuple),
        min_size=min(sizes) if sizes else None,
        median_size=float(statistics.median(sizes)) if sizes else None,
        max_size=max(sizes) if sizes else None,
        singleton_count=sum(1 for s in sizes if s == 1),
        largest_share=(max(sizes) / vertex_count) if sizes and vertex_count else None,
        collapsed=vertex_count > 0 and len(community_tuple) == 1,
        size_vector=tuple(sizes),
        sizes_sum=sum(sizes),
    )
    if stats.sizes_sum != vertex_count:  # defensive: grouping above makes this unreachable
        raise ValueError(f"community sizes sum to {stats.sizes_sum}, expected {vertex_count} classes")

    return CanonicalPartition(
        rows=tuple(rows),
        communities=community_tuple,
        stats=stats,
        canonical_vector=tuple(canonical_vector),
    )


def canonical_vector(class_ids: list[str], membership) -> tuple[str, ...]:
    """Canonical community identifier per class (label-numbering independent)."""
    return canonicalize_membership(class_ids, membership).canonical_vector


def partitions_equivalent(class_ids: list[str], first, second) -> bool:
    """True when two memberships group the same classes together, ignoring label numbering."""
    return canonical_vector(class_ids, first) == canonical_vector(class_ids, second)


def comembership_differences(first, second) -> tuple[int, int, float | None]:
    """Counts unordered class pairs whose co-membership differs between two partitions.

    Returns (disagreeing_pairs, total_pairs, fraction) with fraction None when there are
    no pairs. Computed from a contingency table in O(N) time and O(groups) memory:
    disagreements = together(first) + together(second) - 2 * together(both).
    """
    a = list(first)
    b = list(second)
    if len(a) != len(b):
        raise ValueError(f"memberships have different lengths ({len(a)} vs {len(b)})")
    for label in a + b:
        if isinstance(label, bool) or not isinstance(label, int):
            raise ValueError(f"community membership labels must be integers, got {label!r}")

    n = len(a)
    total_pairs = n * (n - 1) // 2
    if total_pairs == 0:
        return 0, 0, None

    def together(labels) -> int:
        return sum(count * (count - 1) // 2 for count in Counter(labels).values())

    together_both = sum(count * (count - 1) // 2 for count in Counter(zip(a, b)).values())
    disagreeing = together(a) + together(b) - 2 * together_both
    return disagreeing, total_pairs, disagreeing / total_pairs
