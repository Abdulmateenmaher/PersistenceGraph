"""Partition (community) diagnostics for Stage 6 evaluation (Proposal 4.9, Table C11).

Approved measures only, with explicit denominators (None = unavailable,
never substituted with 0):

- shape: community count, full size vector (canonical order), size
  distribution, min/median/max, largest size + share of V, singleton count
  and singleton share of communities, collapsed flag (exactly one community);
- structural cost: crossing rate = resolved interclass call sites whose
  endpoints lie in different communities / all resolved interclass call
  sites. Counts are call SITES (raw structural counts c_ij), never graph
  edge counts;
- writer separation: split rate over eligible entities (>= 2 writers), plus
  per-entity rows and connectivity-subset rates (all eligible / connected B /
  spanning C / isolated-writer D);
- reader separation: among entities with both readers and writers, the
  proportion having at least one reader in a community containing none of
  that entity's writers.

Unavailable/failed attempts are preserved by :func:`diagnose_attempts` with
their status and reason; their rates stay None.
"""

from __future__ import annotations

from collections import Counter

from .connectivity import compute_connectivity
from .membership import canonicalize_membership


def _rate(numerator: int, denominator: int) -> float | None:
    return (numerator / denominator) if denominator else None


def _subset_rates(entity_rows: list[dict]) -> dict:
    def summarise(rows: list[dict]) -> dict:
        eligible = len(rows)
        split = sum(1 for r in rows if r["split"])
        return {"eligible": eligible, "split": split, "split_rate": _rate(split, eligible),
                "unavailable_reason": None if eligible else "no eligible entities in subset"}

    eligible_rows = [r for r in entity_rows if r["writer_count"] >= 2]
    return {
        "all_eligible": summarise(eligible_rows),
        "connected_b": summarise([r for r in eligible_rows if r.get("in_group_b")]),
        "spanning_c": summarise([r for r in eligible_rows if r.get("in_group_c")]),
        "isolated_writer_d": summarise([r for r in eligible_rows if r.get("in_group_d")]),
    }


def compute_partition_diagnostics(class_ids: list[str], membership,
                                  structural_counts: dict[tuple[str, str], int] | None = None,
                                  writers_by_entity: dict[str, tuple[str, ...]] | None = None,
                                  readers_by_entity: dict[str, tuple[str, ...]] | None = None,
                                  entity_groups: dict[str, dict] | None = None,
                                  *, g0_edges: dict[tuple[int, int], float] | None = None) -> dict:
    """Diagnostics for one successful partition.

    ``structural_counts`` maps canonical class-id pairs (a < b in class-list
    order) to distinct resolved call-site counts. Graph support alone cannot supply site counts. ``entity_groups`` optionally carries connectivity
    subset flags per entity (from connectivity_report); when absent they are
    recomputed from ``g0_edges`` if given, else left False."""
    index_of = {c: i for i, c in enumerate(class_ids)}
    partition = canonicalize_membership(class_ids, membership)
    stats = partition.stats
    membership_by_class = {row.class_id: row.canonical_community_id for row in partition.rows}

    # --- crossing structural call sites (site counts, not edge counts)
    counts = dict(structural_counts) if structural_counts is not None else {}
    incident = {class_ids[i] for pair in g0_edges or {} for i in pair}
    total_sites = 0
    crossing_sites = 0
    for (a, b), n_sites in counts.items():
        if a not in membership_by_class or b not in membership_by_class:
            raise ValueError(f"structural count references unknown class: {(a, b)}")
        if isinstance(n_sites, bool) or not isinstance(n_sites, int) or n_sites < 0:
            raise ValueError(f"structural count for {(a, b)} must be a non-negative integer")
        if index_of[a] >= index_of[b]:
            raise ValueError("expected distinct, ordered structural endpoints")
        total_sites += n_sites
        if membership_by_class[a] != membership_by_class[b]:
            crossing_sites += n_sites

    # --- connectivity subset flags (only computable from a G0 support)
    groups = entity_groups
    if groups is None and g0_edges is not None:
        writers_by_class: dict[str, frozenset[str]] = {}
        for entity, writers in (writers_by_entity or {}).items():
            for writer in writers:
                writers_by_class[writer] = writers_by_class.get(writer, frozenset()) | {entity}
        _per_class, entities = compute_connectivity(
            class_ids, g0_edges, writers_by_class,
            {e: "" for e in (writers_by_entity or {})})
        groups = {e.entity_id: {"in_group_b": e.in_group_b, "in_group_c": e.in_group_c,
                                "in_group_d": e.in_group_d} for e in entities}

    entity_rows: list[dict] = []
    for entity in sorted(writers_by_entity or {}):
        writers = tuple(sorted(set(writers_by_entity[entity])))
        unknown = [w for w in writers if w not in membership_by_class]
        if unknown:
            raise ValueError(f"entity {entity!r} references unknown writer class(es): {unknown}")
        communities = sorted({membership_by_class[w] for w in writers})
        flags = (groups or {}).get(entity, {})
        if entity_groups is not None and len(writers) >= 2:
            if "writers" in flags and sorted(flags["writers"]) != list(writers):
                raise ValueError("frozen writer membership mismatch")
            if bool(flags.get("in_group_b")) == bool(flags.get("in_group_c")):
                raise ValueError("missing or contradictory frozen connectivity groups")
        entity_rows.append({
            "entity_id": entity, "writers": list(writers), "writer_count": len(writers),
            "communities_spanned": len(communities),
            "split": len(communities) > 1,
            "in_group_b": bool(flags.get("in_group_b", False)),
            "in_group_c": bool(flags.get("in_group_c", False)),
            "in_group_d": bool(flags.get("in_group_d", False)),
        })

    subset_rates = _subset_rates(entity_rows)
    eligible = subset_rates["all_eligible"]

    # --- reader separation (entities with both readers and writers)
    reader_rows: list[dict] = []
    for entity in sorted(readers_by_entity or {}):
        writers = tuple((writers_by_entity or {}).get(entity, ()))
        readers = tuple(readers_by_entity[entity])
        if not writers or not readers:
            continue
        unknown = [c for c in (*writers, *readers) if c not in membership_by_class]
        if unknown:
            raise ValueError(f"entity {entity!r} references unknown class(es): {unknown}")
        writer_communities = {membership_by_class[w] for w in writers}
        separated = any(membership_by_class[r] not in writer_communities for r in readers)
        reader_rows.append({"entity_id": entity, "reader_separated": separated})

    size_distribution = dict(sorted(Counter(stats.size_vector).items()))
    return {
        "vertex_count": stats.vertex_count,
        "community_count": stats.community_count,
        "size_vector": list(stats.size_vector),
        "size_distribution": {str(k): v for k, v in size_distribution.items()},
        "min_community_size": stats.min_size,
        "median_community_size": stats.median_size,
        "max_community_size": stats.max_size,
        "largest_community_size": stats.max_size,
        "largest_share": stats.largest_share,
        "singleton_count": stats.singleton_count,
        "singleton_share_of_communities": _rate(stats.singleton_count, stats.community_count),
        "collapsed": stats.collapsed,
        "g0_isolated_classes": sorted(set(class_ids) - incident) if g0_edges is not None else None,
        "crossing_call_sites": crossing_sites if structural_counts is not None else None,
        "total_call_sites": total_sites if structural_counts is not None else None,
        "crossing_rate": _rate(crossing_sites, total_sites),
        "unavailable_reasons": {metric: reason for metric, missing, reason in (
            ("crossing_rate", not total_sites, "missing call counts" if structural_counts is None else "no resolved interclass sites"),
            ("split_rate", not eligible["eligible"], "no multi-writer entities"),
            ("reader_separation_rate", not reader_rows, "no entities with readers and writers")
        ) if missing},
        "eligible_entities": eligible["eligible"],
        "split_entities": eligible["split"],
        "split_rate": eligible["split_rate"],
        "subset_rates": subset_rates,
        "entities": entity_rows,
        "reader_rows": reader_rows,
        "reader_entities": len(reader_rows),
        "reader_separated_entities": sum(1 for r in reader_rows if r["reader_separated"]),
        "reader_separation_rate": _rate(sum(1 for r in reader_rows if r["reader_separated"]),
                                        len(reader_rows)),
    }


def diagnose_attempts(class_ids: list[str], attempts: list[dict], **kwargs) -> list[dict]:
    """Diagnostics per attempt, preserving unavailable/failed attempts.

    Each attempt: {run_id, status ('success'|'failure'|'unavailable'),
    membership (success only), reason?, metrics?}. Successful attempts get
    full diagnostics; others keep None rates with their reason -- a missing
    partition is never scored as zero splits/crossings."""
    results: list[dict] = []
    for attempt in attempts:
        run_id = attempt.get("run_id", "")
        status = attempt.get("status", "")
        if status != "success":
            results.append({
                "run_id": run_id, "status": status,
                "reason": attempt.get("reason") or attempt.get("failure_reason") or status,
                "diagnostics": None,
            })
            continue
        if attempt.get("membership") is None:
            results.append({"run_id": run_id, "status": "failure",
                            "reason": "successful attempt without a membership vector",
                            "diagnostics": None})
            continue
        results.append({
            "run_id": run_id, "status": "success", "reason": None,
            "diagnostics": compute_partition_diagnostics(
                class_ids, attempt["membership"], **kwargs),
        })
    return results


def split_rate_of(diagnostics: dict | None) -> float | None:
    """Safe accessor used by randomization/statistics (None stays None)."""
    return diagnostics["split_rate"] if diagnostics else None
