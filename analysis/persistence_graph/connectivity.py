"""Structural connectivity from G0, computed before any clustering (Stage 4 input).

Uses the support of G0 (= the structural layer S): degree, weighted degree (strength),
connected components (deterministic id = lowest class identifier in the component),
component sizes, isolated classes, writer connectivity, and the entity groups:
  A: eligible multi-writer entities (>= 2 writer classes)
  B: A-entities whose writers all belong to the same structural component
  C: A-entities whose writers span different structural components (B and C partition A)
  D: A-entities containing at least one isolated writer (overlapping diagnostic; never added)
"""

from __future__ import annotations

from dataclasses import dataclass

from .layers import EdgeMap


@dataclass
class ClassConnectivity:
    class_id: str
    degree: int
    strength: float
    component_id: str  # lowest class identifier in the component
    component_size: int
    isolated: bool


@dataclass
class EntityConnectivity:
    entity_id: str
    context_id: str
    writers: tuple[str, ...]  # sorted writer class identifiers (Rule T)
    writer_count: int
    in_group_a: bool
    in_group_b: bool
    in_group_c: bool
    in_group_d: bool


class UnionFind:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, x: int) -> int:
        parent = self.parent
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def compute_connectivity(class_ids: list[str], g0: EdgeMap | None, writers_t: dict[str, frozenset[str]], entity_context: dict[str, str]) -> tuple[dict[str, ClassConnectivity], list[EntityConnectivity]]:
    """Returns per-class connectivity plus per-entity group assignments (Rule T writers)."""
    neighbors: dict[int, set[int]] = {idx: set() for idx in range(len(class_ids))}
    strength: dict[int, float] = {idx: 0.0 for idx in range(len(class_ids))}
    union_find = UnionFind(len(class_ids))

    if g0:
        for (i, j), weight in g0.items():
            neighbors[i].add(j)
            neighbors[j].add(i)
            strength[i] += weight
            strength[j] += weight
            union_find.union(i, j)

    members_by_root: dict[int, list[int]] = {}
    for idx in range(len(class_ids)):
        members_by_root.setdefault(union_find.find(idx), []).append(idx)

    component_label: dict[int, str] = {}
    component_size: dict[int, int] = {}
    for root, members in members_by_root.items():
        component_label[root] = min(class_ids[m] for m in members)
        component_size[root] = len(members)

    per_class: dict[str, ClassConnectivity] = {}
    for idx, class_id in enumerate(class_ids):
        root = union_find.find(idx)
        per_class[class_id] = ClassConnectivity(
            class_id=class_id,
            degree=len(neighbors[idx]),
            strength=strength[idx],
            component_id=component_label[root],
            component_size=component_size[root],
            isolated=len(neighbors[idx]) == 0,
        )

    # Invert writers: entity -> writer classes.
    writers_by_entity: dict[str, list[str]] = {}
    for class_id, entities in writers_t.items():
        for entity in entities:
            writers_by_entity.setdefault(entity, []).append(class_id)

    entities: list[EntityConnectivity] = []
    for entity_id in sorted(writers_by_entity.keys()):
        writers = tuple(sorted(writers_by_entity[entity_id]))
        in_a = len(writers) >= 2
        components = {per_class[w].component_id for w in writers}
        in_b = in_a and len(components) == 1
        in_c = in_a and len(components) > 1
        in_d = in_a and any(per_class[w].isolated for w in writers)
        entities.append(
            EntityConnectivity(
                entity_id=entity_id,
                context_id=entity_context.get(entity_id, ""),
                writers=writers,
                writer_count=len(writers),
                in_group_a=in_a,
                in_group_b=in_b,
                in_group_c=in_c,
                in_group_d=in_d,
            )
        )

    return per_class, entities
